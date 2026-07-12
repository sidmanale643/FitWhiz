"""Transparent, user-controlled memory claims stored in SQLite."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fitwhiz.db.database import Database
from fitwhiz.memory.models import MemoryContext


CATEGORIES = (
    "goals",
    "food_preferences",
    "workout_preferences",
    "constraints",
    "recurring_difficulties",
    "successful_strategies",
    "current_experiments",
    "uncertain",
)

CATEGORY_LABELS = {
    "goals": "Goals",
    "food_preferences": "Food preferences",
    "workout_preferences": "Workout preferences",
    "constraints": "Constraints",
    "recurring_difficulties": "Recurring difficulties",
    "successful_strategies": "Successful strategies",
    "current_experiments": "Current experiments",
    "uncertain": "Things FitWhiz is uncertain about",
}

RATIONALES = {
    "goals": "This helps FitWhiz keep advice aligned with what you want to achieve.",
    "food_preferences": "This helps FitWhiz suggest food you are more likely to enjoy and use.",
    "workout_preferences": "This helps FitWhiz shape training around how you prefer to exercise.",
    "constraints": "This helps FitWhiz avoid plans that do not fit your circumstances.",
    "recurring_difficulties": "This helps FitWhiz notice friction that may need a different approach.",
    "successful_strategies": "This helps FitWhiz reuse approaches that have evidence of helping you.",
    "current_experiments": "This helps FitWhiz follow up on an approach you are currently testing.",
    "uncertain": "FitWhiz keeps this visible so it can ask before relying on it.",
}


class MemoryLedger:
    def __init__(self, database: Database, index: object | None = None) -> None:
        self.database = database
        self.index = index

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    @staticmethod
    def _hash(value: str) -> str:
        return hashlib.sha256(value.strip().casefold().encode()).hexdigest()

    def sync_structured(self, user_id: UUID) -> None:
        """Project memory-relevant profile fields and coaching strategies."""
        with self.database.transaction() as conn:
            user = conn.execute("SELECT profile_json FROM users WHERE id=?", (str(user_id),)).fetchone()
            strategies = conn.execute(
                "SELECT * FROM coaching_strategies WHERE user_id=? ORDER BY created_at", (str(user_id),)
            ).fetchall()
        profile = json.loads(user["profile_json"]) if user and user["profile_json"] != "{}" else {}
        mappings: list[tuple[str, str, str]] = []
        if profile.get("main_goal"):
            mappings.append(("profile:main_goal", "goals", f"Main goal: {profile['main_goal']}"))
        if profile.get("goal_weight_kg"):
            mappings.append(("profile:goal_weight_kg", "goals", f"Goal weight: {profile['goal_weight_kg']:g} kg"))
        for field, category, prefix in (
            ("dietary_preferences", "food_preferences", "Food preference"),
            ("equipment", "workout_preferences", "Available equipment"),
            ("allergies", "constraints", "Food constraint"),
            ("injuries", "constraints", "Movement constraint"),
        ):
            for value in profile.get(field, []):
                mappings.append((f"profile:{field}:{self._hash(str(value))}", category, f"{prefix}: {value}"))
        for key, category, statement in mappings:
            self._upsert(
                user_id, category, statement, "high", "Saved directly in your FitWhiz profile.",
                "profile", key, None, None, "profile", key,
            )
        current_profile_keys = {key for key, _, _ in mappings}
        with self.database.transaction() as conn:
            old_profile_rows = conn.execute(
                "SELECT id,structured_key FROM memory_claims WHERE user_id=? AND status='active' AND structured_key LIKE 'profile:%'",
                (str(user_id),),
            ).fetchall()
            for old in old_profile_rows:
                if old["structured_key"] not in current_profile_keys:
                    conn.execute(
                        "UPDATE memory_claims SET status='retired',retired_at=?,updated_at=?,version=version+1 WHERE id=?",
                        (self._now(), self._now(), old["id"]),
                    )
        for row in strategies:
            if row["status"] == "pending":
                category = "current_experiments"
                statement = f"Trying: {row['strategy']}"
                reason = "You explicitly agreed to test this coaching strategy."
            elif row["status"] == "supported":
                category = "successful_strategies"
                statement = f"Strategy supported by your logs: {row['strategy']}"
                reason = "FitWhiz compared the experiment with your recorded workout logs."
            else:
                category = "uncertain"
                statement = f"The result is still unclear for: {row['strategy']}"
                reason = "The recorded experiment did not provide enough evidence for a firm conclusion."
            self._upsert(
                user_id, category, statement, "high" if row["status"] == "supported" else "medium",
                reason, "strategy", row["id"], row["session_id"], None, "chat", f"strategy:{row['id']}",
            )

    def capture_exchange(self, user_id: UUID, session_id: UUID, user_message: str, channel: str = "chat") -> int:
        """Extract conservative, explicit claims from a user message without trusting assistant prose."""
        with self.database.transaction() as conn:
            message = conn.execute(
                "SELECT id,created_at FROM messages WHERE user_id=? AND session_id=? AND role='user' "
                "ORDER BY created_at DESC,id DESC LIMIT 1", (str(user_id), str(session_id)),
            ).fetchone()
        if not message:
            return 0
        job_id = str(uuid4())
        now = self._now()
        with self.database.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO memory_extraction_jobs(id,user_id,session_id,message_id,status,created_at) "
                "VALUES (?,?,?,?, 'processing',?)", (job_id, str(user_id), str(session_id), message["id"], now),
            )
            existing = conn.execute(
                "SELECT status FROM memory_extraction_jobs WHERE user_id=? AND message_id=?", (str(user_id), message["id"]),
            ).fetchone()
        if existing and existing["status"] == "completed":
            return 0
        count = 0
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", user_message.strip()):
            statement = " ".join(sentence.split()).strip(" -")
            if len(statement) < 8 or len(statement) > 500:
                continue
            category = self._classify(statement)
            if not category:
                continue
            uncertain = bool(re.search(r"\b(maybe|might|not sure|unsure|possibly|I think)\b", statement, re.I))
            confidence = "low" if uncertain else "medium"
            if uncertain:
                category = "uncertain"
            self._upsert(
                user_id, category, statement, confidence,
                "This was an explicit statement in one conversation." if not uncertain else "The wording was tentative or ambiguous.",
                "conversation", message["id"], str(session_id), message["id"], channel, None,
                source_at=message["created_at"],
            )
            count += 1
        with self.database.transaction() as conn:
            conn.execute(
                "UPDATE memory_extraction_jobs SET status='completed',completed_at=? WHERE user_id=? AND message_id=?",
                (self._now(), str(user_id), message["id"]),
            )
        return count

    def backfill(self, user_id: UUID) -> int:
        """Idempotently rebuild claims from locally retained user messages."""
        with self.database.transaction() as conn:
            rows = conn.execute(
                "SELECT m.id,m.session_id,m.content,m.created_at FROM messages m "
                "LEFT JOIN memory_extraction_jobs j ON j.user_id=m.user_id AND j.message_id=m.id "
                "WHERE m.user_id=? AND m.role='user' AND j.id IS NULL ORDER BY m.created_at,m.id",
                (str(user_id),),
            ).fetchall()
        captured = 0
        for row in rows:
            now = self._now()
            with self.database.transaction() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO memory_extraction_jobs(id,user_id,session_id,message_id,status,created_at) VALUES (?,?,?,?, 'processing',?)",
                    (str(uuid4()), str(user_id), row["session_id"], row["id"], now),
                )
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", row["content"].strip()):
                statement = " ".join(sentence.split()).strip(" -")
                category = self._classify(statement) if 8 <= len(statement) <= 500 else None
                if not category:
                    continue
                uncertain = bool(re.search(r"\b(maybe|might|not sure|unsure|possibly|I think)\b", statement, re.I))
                self._upsert(
                    user_id, "uncertain" if uncertain else category, statement, "low" if uncertain else "medium",
                    "The wording was tentative or ambiguous." if uncertain else "This was an explicit statement in one conversation.",
                    "conversation", row["id"], row["session_id"], row["id"], "chat", None,
                    source_at=row["created_at"],
                )
                captured += 1
            with self.database.transaction() as conn:
                conn.execute(
                    "UPDATE memory_extraction_jobs SET status='completed',completed_at=? WHERE user_id=? AND message_id=?",
                    (self._now(), str(user_id), row["id"]),
                )
        return captured

    @staticmethod
    def _classify(text: str) -> str | None:
        lower = text.casefold()
        rules = (
            ("recurring_difficulties", r"\b(struggle|hard time|keep missing|cannot stick|can't stick|difficult|problem with)\b"),
            ("successful_strategies", r"\b(worked for me|helps me|helped me|successful|keeps me consistent)\b"),
            ("constraints", r"\b(allerg|injur|cannot|can't|only have|limited to|avoid due|restriction)\b"),
            ("food_preferences", r"\b(vegetarian|vegan|halal|foods?|meals?|eat|taste|spicy|sweet|breakfast|lunch|dinner)\b.*\b(prefer|like|love|hate|dislike|avoid|don't eat|do not eat)\b|\b(prefer|like|love|hate|dislike)\b.*\b(foods?|meals?|eat|spicy|sweet)\b"),
            ("workout_preferences", r"\b(prefer|like|love|hate|dislike|enjoy)\b.*\b(workouts?|training|exercises?|gym|running?|cardio|strength|yoga)\b|\b(workouts?|training|exercises?)\b.*\b(prefer|like|enjoy)\b"),
            ("goals", r"\b(my goal|I want to|I'm trying to|I am trying to|aim to|working toward|working towards)\b"),
        )
        for category, pattern in rules:
            if re.search(pattern, lower, re.I):
                return category
        return None

    def _upsert(
        self, user_id: UUID, category: str, statement: str, confidence: str, confidence_reason: str,
        source_type: str, source_id: str, session_id: str | None, message_id: str | None,
        channel: str | None, structured_key: str | None, source_at: str | None = None,
    ) -> str:
        normalized = self._hash(statement)
        source_hash = self._hash(source_id)
        indexed_confidence = confidence
        with self.database.transaction() as conn:
            blocked = conn.execute(
                "SELECT 1 FROM memory_forget_tombstones WHERE user_id=? AND source_type=? AND source_id_hash=? AND content_hash=?",
                (str(user_id), source_type, source_hash, normalized),
            ).fetchone()
            if blocked:
                return ""
            row = conn.execute(
                "SELECT * FROM memory_claims WHERE user_id=? AND status='active' AND normalized_hash=? "
                "ORDER BY updated_at DESC LIMIT 1", (str(user_id), normalized),
            ).fetchone()
            if structured_key and not row:
                row = conn.execute(
                    "SELECT id,confidence,status,normalized_hash FROM memory_claims WHERE user_id=? AND structured_key=?", (str(user_id), structured_key),
                ).fetchone()
            claim_id = row["id"] if row else str(uuid4())
            now = self._now()
            if row:
                if row["status"] == "retired" and row["normalized_hash"] == normalized:
                    return claim_id
                if structured_key and row["status"] == "active" and row["normalized_hash"] == normalized and row["category"] == category:
                    return claim_id
                next_confidence = "high" if confidence == "high" or row["confidence"] == "high" else confidence
                conn.execute(
                    "UPDATE memory_claims SET category=?,statement=?,normalized_hash=?,status='active',rationale=?,confidence=?,confidence_reason=?,updated_at=?,version=version+1,retired_at=NULL WHERE id=?",
                    (category, statement, normalized, RATIONALES[category], next_confidence, confidence_reason, now, claim_id),
                )
            else:
                conn.execute(
                    "INSERT INTO memory_claims(id,user_id,category,statement,normalized_hash,rationale,confidence,confidence_reason,structured_key,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (claim_id, str(user_id), category, statement, normalized, RATIONALES[category], confidence, confidence_reason, structured_key, now, now),
                )
            conn.execute(
                "INSERT OR IGNORE INTO memory_claim_sources(id,claim_id,source_type,source_id,session_id,message_id,channel,excerpt,source_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (str(uuid4()), claim_id, source_type, source_id, session_id, message_id, channel, statement[:220], source_at or now),
            )
            source_count = conn.execute("SELECT COUNT(*) count FROM memory_claim_sources WHERE claim_id=?", (claim_id,)).fetchone()["count"]
            if source_count >= 2:
                indexed_confidence = "high"
                conn.execute(
                    "UPDATE memory_claims SET confidence='high',confidence_reason='Supported by more than one source.',updated_at=?,version=version+1 WHERE id=? AND confidence!='high'",
                    (now, claim_id),
                )
        self._index_claim(user_id, claim_id, statement, category, indexed_confidence)
        return claim_id

    def _index_claim(self, user_id: UUID, claim_id: str, statement: str, category: str, confidence: str) -> None:
        if not self.index:
            return
        try:
            self.index.enqueue_document(
                user_id=user_id, session_id=None, custom_id=f"fitwhiz-memory:{claim_id}", content=statement,
                metadata={"source": "fitwhiz-memory-map", "memoryType": "claim", "category": category, "confidence": confidence},
            )
        except Exception:
            # Indexing is optional; the local ledger remains authoritative.
            return

    def ensure_index(self, user_id: UUID) -> None:
        if not self.index or not hasattr(self.index, "enqueue_container_reset"):
            return
        with self.database.transaction() as conn:
            ready = conn.execute("SELECT 1 FROM memory_index_state WHERE user_id=?", (str(user_id),)).fetchone()
            if ready:
                return
            rows = conn.execute(
                "SELECT id,statement,category,confidence FROM memory_claims WHERE user_id=? AND status='active' AND statement IS NOT NULL",
                (str(user_id),),
            ).fetchall()
            conn.execute(
                "INSERT INTO memory_index_state(user_id,status,updated_at) VALUES (?,'ready',?)", (str(user_id), self._now()),
            )
        self.index.enqueue_container_reset(user_id)
        for row in rows:
            self._index_claim(user_id, row["id"], row["statement"], row["category"], row["confidence"])

    def list(self, user_id: UUID, include_retired: bool = True) -> dict[str, object]:
        self.sync_structured(user_id)
        self.backfill(user_id)
        self.ensure_index(user_id)
        statuses = ("active", "retired") if include_retired else ("active",)
        placeholders = ",".join("?" for _ in statuses)
        with self.database.transaction() as conn:
            rows = conn.execute(
                f"SELECT * FROM memory_claims WHERE user_id=? AND status IN ({placeholders}) ORDER BY updated_at DESC",
                (str(user_id), *statuses),
            ).fetchall()
            sources = conn.execute(
                f"SELECT s.* FROM memory_claim_sources s JOIN memory_claims c ON c.id=s.claim_id WHERE c.user_id=? AND c.status IN ({placeholders}) ORDER BY s.source_at DESC",
                (str(user_id), *statuses),
            ).fetchall()
            pending = conn.execute(
                "SELECT COUNT(*) count FROM memory_extraction_jobs WHERE user_id=? AND status IN ('pending','processing')", (str(user_id),),
            ).fetchone()["count"]
        by_claim: dict[str, list[dict[str, object]]] = {}
        for source in sources:
            by_claim.setdefault(source["claim_id"], []).append(dict(source))
        sections = []
        counts = {"total": 0, "high": 0, "medium": 0, "low": 0}
        for category in CATEGORIES:
            items = []
            for row in rows:
                if row["category"] != category:
                    continue
                item = dict(row)
                item["sources"] = by_claim.get(row["id"], [])
                item["edit_kind"] = "profile" if row["structured_key"] and row["structured_key"].startswith("profile:") else "text"
                items.append(item)
                if row["status"] == "active":
                    counts["total"] += 1
                    counts[row["confidence"]] += 1
            sections.append({"category": category, "label": CATEGORY_LABELS[category], "items": items})
        return {"sections": sections, "counts": counts, "backfill": {"status": "ready", "pending": pending}}

    def recall(self, user_id: UUID) -> MemoryContext:
        self.sync_structured(user_id)
        self.backfill(user_id)
        self.ensure_index(user_id)
        with self.database.transaction() as conn:
            rows = conn.execute(
                "SELECT category,statement FROM memory_claims WHERE user_id=? AND status='active' AND statement IS NOT NULL ORDER BY confidence='high' DESC,updated_at DESC LIMIT 40",
                (str(user_id),),
            ).fetchall()
        return MemoryContext(
            preferences=[row["statement"] for row in rows if row["category"] in {"food_preferences", "workout_preferences"}],
            relevant_memories=[row["statement"] for row in rows if row["category"] not in {"food_preferences", "workout_preferences"}],
        )

    def edit(self, user_id: UUID, claim_id: UUID, statement: str, category: str, version: int) -> dict[str, object]:
        if category not in CATEGORIES:
            raise ValueError("Unknown memory category")
        statement = " ".join(statement.split())
        if not statement or len(statement) > 500:
            raise ValueError("Memory text must be between 1 and 500 characters")
        with self.database.transaction() as conn:
            row = conn.execute("SELECT * FROM memory_claims WHERE id=? AND user_id=?", (str(claim_id), str(user_id))).fetchone()
            if not row:
                raise LookupError("Memory not found")
            if row["version"] != version:
                raise RuntimeError("This memory changed after you opened it")
            conn.execute(
                "UPDATE memory_claims SET statement=?,category=?,normalized_hash=?,rationale=?,confidence='high',confidence_reason='You reviewed and edited this memory.',status='active',updated_at=?,version=version+1,retired_at=NULL WHERE id=?",
                (statement, category, self._hash(statement), RATIONALES[category], self._now(), str(claim_id)),
            )
            conn.execute(
                "INSERT OR IGNORE INTO memory_claim_sources(id,claim_id,source_type,source_id,channel,excerpt,source_at) VALUES (?,?,?,?,?,?,?)",
                (str(uuid4()), str(claim_id), "user_edit", f"edit:{claim_id}:{version}", "memory_map", statement[:220], self._now()),
            )
        self._index_claim(user_id, str(claim_id), statement, category, "high")
        return self.get(user_id, claim_id)

    def get(self, user_id: UUID, claim_id: UUID) -> dict[str, object]:
        with self.database.transaction() as conn:
            row = conn.execute("SELECT * FROM memory_claims WHERE id=? AND user_id=?", (str(claim_id), str(user_id))).fetchone()
            if not row:
                raise LookupError("Memory not found")
            sources = conn.execute("SELECT * FROM memory_claim_sources WHERE claim_id=? ORDER BY source_at DESC", (str(claim_id),)).fetchall()
        result = dict(row)
        result["sources"] = [dict(source) for source in sources]
        return result

    def retire(self, user_id: UUID, claim_id: UUID, version: int) -> dict[str, object]:
        with self.database.transaction() as conn:
            row = conn.execute("SELECT version,structured_key FROM memory_claims WHERE id=? AND user_id=?", (str(claim_id), str(user_id))).fetchone()
            if not row:
                raise LookupError("Memory not found")
            if row["version"] != version:
                raise RuntimeError("This memory changed after you opened it")
            conn.execute(
                "UPDATE memory_claims SET status='retired',retired_at=?,updated_at=?,version=version+1 WHERE id=?",
                (self._now(), self._now(), str(claim_id)),
            )
        if row["structured_key"] and row["structured_key"].startswith("profile:"):
            self._clear_profile_source(user_id, row["structured_key"])
        if self.index:
            self.index.enqueue_document_deletion(user_id, f"fitwhiz-memory:{claim_id}")
        return self.get(user_id, claim_id)

    def forget(self, user_id: UUID, claim_id: UUID, version: int) -> None:
        with self.database.transaction() as conn:
            row = conn.execute("SELECT * FROM memory_claims WHERE id=? AND user_id=?", (str(claim_id), str(user_id))).fetchone()
            if not row:
                raise LookupError("Memory not found")
            if row["version"] != version:
                raise RuntimeError("This memory changed after you opened it")
            sources = conn.execute("SELECT source_type,source_id FROM memory_claim_sources WHERE claim_id=?", (str(claim_id),)).fetchall()
            for source in sources:
                conn.execute(
                    "INSERT OR IGNORE INTO memory_forget_tombstones(id,user_id,source_type,source_id_hash,content_hash,created_at) VALUES (?,?,?,?,?,?)",
                    (str(uuid4()), str(user_id), source["source_type"], self._hash(source["source_id"]), row["normalized_hash"], self._now()),
                )
            conn.execute("DELETE FROM memory_claim_sources WHERE claim_id=?", (str(claim_id),))
            conn.execute(
                "UPDATE memory_claims SET statement=NULL,status='forgotten',structured_key=NULL,forgotten_at=?,updated_at=?,version=version+1 WHERE id=?",
                (self._now(), self._now(), str(claim_id)),
            )
        if row["structured_key"] and row["structured_key"].startswith("profile:"):
            self._clear_profile_source(user_id, row["structured_key"])
        if self.index:
            self.index.enqueue_document_deletion(user_id, f"fitwhiz-memory:{claim_id}")

    def _clear_profile_source(self, user_id: UUID, structured_key: str) -> None:
        parts = structured_key.split(":", 2)
        if len(parts) < 2:
            return
        field = parts[1]
        with self.database.transaction() as conn:
            row = conn.execute("SELECT profile_json FROM users WHERE id=?", (str(user_id),)).fetchone()
            if not row or row["profile_json"] == "{}":
                return
            profile = json.loads(row["profile_json"])
            if len(parts) == 3 and isinstance(profile.get(field), list):
                profile[field] = [value for value in profile[field] if self._hash(str(value)) != parts[2]]
            elif field in {"main_goal", "goal_weight_kg"}:
                profile[field] = None
            conn.execute("UPDATE users SET profile_json=? WHERE id=?", (json.dumps(profile), str(user_id)))

    def delete_session_sources(self, user_id: UUID, session_id: UUID) -> None:
        removed: list[str] = []
        with self.database.transaction() as conn:
            claim_ids = [row["claim_id"] for row in conn.execute(
                "SELECT DISTINCT s.claim_id FROM memory_claim_sources s JOIN memory_claims c ON c.id=s.claim_id WHERE c.user_id=? AND s.session_id=?",
                (str(user_id), str(session_id)),
            )]
            conn.execute("DELETE FROM memory_claim_sources WHERE session_id=?", (str(session_id),))
            for claim_id in claim_ids:
                remaining = conn.execute("SELECT 1 FROM memory_claim_sources WHERE claim_id=? LIMIT 1", (claim_id,)).fetchone()
                if not remaining:
                    conn.execute("DELETE FROM memory_claims WHERE id=?", (claim_id,))
                    removed.append(claim_id)
        if self.index:
            for claim_id in removed:
                self.index.enqueue_document_deletion(user_id, f"fitwhiz-memory:{claim_id}")
