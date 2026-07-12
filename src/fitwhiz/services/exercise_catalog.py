"""Read-only exercise catalog search enriched with the local user's workout history."""

from __future__ import annotations

import json
import sqlite3
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import quote
from uuid import UUID

from fitwhiz.db.database import Database


PROJECT_ROOT = Path(__file__).resolve().parents[3]


def normalize(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return " ".join("".join(character if character.isalnum() else " " for character in folded.lower()).split())


class ExerciseCatalogStore:
    def __init__(
        self,
        database_path: str | Path,
        media_path: str | Path,
        *,
        cdn_url: str | None = None,
        supabase_cdn_url: str | None = None,
    ) -> None:
        database_candidate = Path(database_path)
        media_candidate = Path(media_path)
        self.database_path = (database_candidate if database_candidate.is_absolute() else PROJECT_ROOT / database_candidate).resolve()
        self.media_path = (media_candidate if media_candidate.is_absolute() else PROJECT_ROOT / media_candidate).resolve()
        self.cdn_url = cdn_url.rstrip("/") if cdn_url else None
        self.supabase_cdn_url = supabase_cdn_url.rstrip("/") if supabase_cdn_url else None

    def _connect(self) -> sqlite3.Connection:
        if not self.database_path.is_file():
            raise FileNotFoundError(f"Exercise database not found: {self.database_path}")
        connection = sqlite3.connect(f"file:{self.database_path}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        return connection

    def _media_url(self, relative_path: str) -> str | None:
        if self.supabase_cdn_url:
            return f"{self.supabase_cdn_url}/{relative_path}"
        if self.cdn_url:
            return f"{self.cdn_url}/{relative_path}"
        target = (self.media_path / relative_path).resolve()
        if not target.is_relative_to(self.media_path) or not target.is_file():
            return None
        return "/exercise-media/" + "/".join(quote(part) for part in Path(relative_path).parts)

    @staticmethod
    def _match_score(item: sqlite3.Row, clean_query: str) -> float:
        name = item["normalized_name"]
        searchable = normalize(" ".join([item["name"], item["body_part"], item["equipment"], item["target"], item["muscle_group"], " ".join(json.loads(item["secondary_muscles_json"]))]))
        query_tokens = clean_query.split()
        name_tokens = name.split()
        if name == clean_query:
            return 1000
        if name.startswith(clean_query):
            return 800
        if query_tokens and all(any(token.startswith(query_token) for token in name_tokens) for query_token in query_tokens):
            return 650
        if clean_query in name:
            return 500
        if clean_query in searchable:
            return 300
        searchable_tokens = searchable.split()
        fuzzy_tokens = [
            max(SequenceMatcher(None, query_token, candidate).ratio() for candidate in searchable_tokens)
            for query_token in query_tokens
        ]
        if fuzzy_tokens and all(score >= 0.72 for score in fuzzy_tokens):
            return sum(fuzzy_tokens) / len(fuzzy_tokens) * 280 - len(name_tokens) * 2
        fuzzy_name = SequenceMatcher(None, clean_query, name).ratio()
        return fuzzy_name * 280 if fuzzy_name >= 0.72 else 0

    @staticmethod
    def _history(database: Database, user_id: UUID) -> tuple[dict[str, dict[str, object]], dict[str, dict[str, object]]]:
        by_id: dict[str, dict[str, object]] = {}
        by_name: dict[str, dict[str, object]] = {}
        with database.transaction() as connection:
            rows = connection.execute(
                """
                SELECT we.catalog_exercise_id,we.exercise_name,COUNT(*) AS usage_count,MAX(w.started_at) AS last_used_at
                FROM workout_exercises we JOIN workouts w ON w.id=we.workout_id
                WHERE we.user_id=? GROUP BY we.catalog_exercise_id,we.exercise_name
                """,
                (str(user_id),),
            ).fetchall()
            latest = connection.execute(
                """
                SELECT we.catalog_exercise_id,we.exercise_name,we.sets,we.reps,we.weight_kg,we.duration_seconds,w.started_at
                FROM workout_exercises we JOIN workouts w ON w.id=we.workout_id
                WHERE we.user_id=? ORDER BY w.started_at DESC,we.id DESC
                """,
                (str(user_id),),
            ).fetchall()
        for row in rows:
            entry = {"name": row["exercise_name"], "usage_count": row["usage_count"], "last_used_at": row["last_used_at"]}
            if row["catalog_exercise_id"]:
                by_id[row["catalog_exercise_id"]] = entry
            by_name[normalize(row["exercise_name"])] = entry
        for row in latest:
            performance = {key: row[key] for key in ("sets", "reps", "weight_kg", "duration_seconds")}
            targets = [by_name.get(normalize(row["exercise_name"]))]
            if row["catalog_exercise_id"]:
                targets.append(by_id.get(row["catalog_exercise_id"]))
            for target in targets:
                if target is not None and "last_performance" not in target:
                    target["last_performance"] = performance
        return by_id, by_name

    def search(self, query: str, limit: int, database: Database, user_id: UUID) -> list[dict[str, object]]:
        clean_query = normalize(query)
        if not clean_query:
            return []
        history_by_id, history_by_name = self._history(database, user_id)
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM exercises").fetchall()
        results: list[dict[str, object]] = []
        catalog_names: set[str] = set()
        for row in rows:
            score = self._match_score(row, clean_query)
            if not score:
                continue
            catalog_names.add(row["normalized_name"])
            history = history_by_id.get(row["id"]) or history_by_name.get(row["normalized_name"], {})
            score += min(int(history.get("usage_count", 0)), 20) * 90
            if history.get("last_used_at"):
                score += 420
            results.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "body_part": row["body_part"],
                    "equipment": row["equipment"],
                    "target": row["target"],
                    "thumbnail_url": self._media_url(row["image_path"]),
                    "usage_count": int(history.get("usage_count", 0)),
                    "last_used_at": history.get("last_used_at"),
                    "last_performance": history.get("last_performance"),
                    "source": "catalog",
                    "_score": score,
                }
            )
        for name, history in history_by_name.items():
            if name in catalog_names or clean_query not in name:
                continue
            results.append(
                {
                    "id": None,
                    "name": history.get("name", name.title()),
                    "body_part": None,
                    "equipment": None,
                    "target": None,
                    "thumbnail_url": None,
                    "usage_count": int(history.get("usage_count", 0)),
                    "last_used_at": history.get("last_used_at"),
                    "last_performance": history.get("last_performance"),
                    "source": "history",
                    "_score": 900 + min(int(history.get("usage_count", 0)), 20) * 90,
                }
            )
        results.sort(key=lambda item: (-float(item["_score"]), str(item["name"]), str(item["id"])))
        for item in results:
            item.pop("_score", None)
        return results[:limit]

    def get(self, exercise_id: str) -> dict[str, object]:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM exercises WHERE id=?", (exercise_id,)).fetchone()
        if row is None:
            raise LookupError(f"Unknown catalog exercise: {exercise_id}")
        return {
            "id": row["id"],
            "name": row["name"],
            "body_part": row["body_part"],
            "equipment": row["equipment"],
            "target": row["target"],
            "muscle_group": row["muscle_group"],
            "secondary_muscles": json.loads(row["secondary_muscles_json"]),
            "instructions": row["instructions_en"],
            "instruction_steps": json.loads(row["instruction_steps_en_json"]),
            "thumbnail_url": self._media_url(row["image_path"]),
            "gif_url": self._media_url(row["gif_path"]),
            "attribution": row["attribution"],
        }
