"""Asynchronous local Supermemory client with a durable SQLite outbox."""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from time import monotonic
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx

from fitwhiz.db.database import Database
from fitwhiz.memory.models import MemoryContext

logger = logging.getLogger(__name__)

ENTITY_CONTEXT = (
    "Personal fitness coaching history. Focus on explicit food and workout preferences, dislikes, habits, goals, "
    "practical constraints, recurring friction, commitments, attempted strategies, and reported outcomes. "
    "Do not infer allergies, injuries, diagnoses, or medical restrictions."
)
DELIVERY_CONCURRENCY = 4


class SupermemoryService:
    def __init__(
        self,
        database: Database,
        *,
        base_url: str,
        api_key: str | None,
        timeout_seconds: float = 2.0,
        search_threshold: float = 0.6,
        max_results: int = 6,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.database = database
        self.base_url = base_url.rstrip("/")
        self.search_threshold = search_threshold
        self.max_results = max_results
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.client = client or httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds), headers=headers)
        self._owns_client = client is None
        self._worker: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._wake = asyncio.Event()

    @staticmethod
    def container_tag(user_id: UUID) -> str:
        return f"fitwhiz-user:{user_id}"

    @staticmethod
    def session_custom_id(session_id: UUID) -> str:
        return f"fitwhiz-session:{session_id}"

    async def recall(self, user_id: UUID, query: str) -> MemoryContext:
        started_at = monotonic()
        try:
            payload: dict[str, object] = {
                "containerTag": self.container_tag(user_id),
                "q": query,
                "threshold": self.search_threshold,
                "include": ["static", "dynamic", "buckets"],
                "buckets": ["preferences"],
            }
            response = await self.client.post(
                f"{self.base_url}/v4/profile",
                json=payload,
            )
            if response.status_code in {400, 404}:
                payload["include"] = ["static", "dynamic"]
                payload.pop("buckets", None)
                response = await self.client.post(f"{self.base_url}/v4/profile", json=payload)
            response.raise_for_status()
            data = response.json()
            context = self._context(data)
            logger.info(
                "memory_recall_completed result_count=%d duration_ms=%d",
                len(context.relevant_memories),
                int((monotonic() - started_at) * 1000),
            )
            return context
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            logger.warning(
                "memory_recall_unavailable duration_ms=%d",
                int((monotonic() - started_at) * 1000),
                exc_info=True,
            )
            return MemoryContext()

    def enqueue_exchange(
        self,
        user_id: UUID,
        session_id: UUID,
        user_message: str,
        assistant_message: str,
        client_message_id: str,
        *,
        channel: str = "chat",
    ) -> None:
        self.enqueue_document(
            user_id=user_id,
            session_id=session_id,
            custom_id=self.session_custom_id(session_id),
            content=f"user: {user_message}\nassistant: {assistant_message}",
            metadata={
                "source": "fitwhiz",
                "memoryType": "conversation",
                "channel": channel,
                "sessionId": str(session_id),
            },
            idempotency_key=client_message_id,
            entity_context=ENTITY_CONTEXT,
        )

    def enqueue_document(
        self,
        *,
        user_id: UUID,
        session_id: UUID | None,
        custom_id: str,
        content: str,
        metadata: dict[str, str | int | float | bool],
        idempotency_key: str | None = None,
        entity_context: str | None = None,
    ) -> None:
        payload: dict[str, object] = {
            "content": content,
            "containerTag": self.container_tag(user_id),
            "customId": custom_id,
            "metadata": metadata,
        }
        if entity_context:
            payload["entityContext"] = entity_context
        self._enqueue(
            operation="add",
            user_id=user_id,
            session_id=session_id,
            custom_id=custom_id,
            idempotency_key=idempotency_key,
            payload=payload,
        )

    def enqueue_session_deletion(self, user_id: UUID, session_id: UUID) -> None:
        custom_id = self.session_custom_id(session_id)
        now = self._now()
        with self.database.transaction() as conn:
            conn.execute(
                "UPDATE memory_outbox SET status='completed',completed_at=?,last_error='session_deleted' "
                "WHERE operation='add' AND custom_id=? AND status IN ('pending','processing','failed')",
                (now, custom_id),
            )
        self._enqueue(
            operation="delete",
            user_id=user_id,
            session_id=session_id,
            custom_id=custom_id,
            idempotency_key=f"delete:{session_id}",
            payload={},
        )

    def enqueue_user_deletion(self, user_id: UUID) -> None:
        container_tag = self.container_tag(user_id)
        now = self._now()
        with self.database.transaction() as conn:
            conn.execute(
                "UPDATE memory_outbox SET status='completed',completed_at=?,last_error='user_deleted' "
                "WHERE user_id=? AND operation='add' AND status IN ('pending','processing','failed')",
                (now, str(user_id)),
            )
            conn.execute("DELETE FROM coaching_strategies WHERE user_id=?", (str(user_id),))
        self._enqueue(
            operation="delete",
            user_id=user_id,
            session_id=None,
            custom_id=f"fitwhiz-container:{user_id}",
            idempotency_key=f"delete-user:{user_id}",
            payload={"containerTags": [container_tag]},
        )

    def enqueue_document_deletion(self, user_id: UUID, custom_id: str) -> None:
        self._enqueue(
            operation="delete", user_id=user_id, session_id=None, custom_id=custom_id,
            idempotency_key=f"delete-document:{custom_id}:{uuid4()}", payload={},
        )

    def enqueue_container_reset(self, user_id: UUID) -> None:
        """Reset the recall index without deleting local coaching records."""
        self._enqueue(
            operation="delete", user_id=user_id, session_id=None,
            custom_id=f"fitwhiz-container-reset:{user_id}",
            idempotency_key=f"reset-container:{user_id}",
            payload={"containerTags": [self.container_tag(user_id)]},
        )

    async def start(self) -> None:
        with self.database.transaction() as conn:
            conn.execute("UPDATE memory_outbox SET status='pending' WHERE status='processing'")
        if self._worker is None:
            self._stop.clear()
            self._wake.set()
            self._worker = asyncio.create_task(self._run(), name="fitwhiz-memory-outbox")

    async def close(self) -> None:
        self._stop.set()
        if self._worker is not None:
            self._worker.cancel()
            try:
                await self._worker
            except asyncio.CancelledError:
                pass
            self._worker = None
        if self._owns_client:
            await self.client.aclose()

    async def drain_once(self) -> int:
        now = self._now()
        with self.database.transaction() as conn:
            rows = conn.execute(
                "SELECT * FROM memory_outbox WHERE status='pending' AND next_attempt_at<=? "
                "ORDER BY created_at LIMIT 20",
                (now,),
            ).fetchall()
            ids = [row["id"] for row in rows]
            if ids:
                placeholders = ",".join("?" for _ in ids)
                conn.execute(f"UPDATE memory_outbox SET status='processing' WHERE id IN ({placeholders})", ids)
        # The document endpoint performs the expensive extraction and embedding
        # work. Sending it one document at a time made an ingestion backlog take
        # one full request latency per exchange. Keep a bounded number in flight
        # so the local service and upstream embedding provider are not flooded.
        await self._deliver_batch([dict(row) for row in rows])
        return len(rows)

    async def _run(self) -> None:
        while not self._stop.is_set():
            processed = await self.drain_once()
            if processed == 0:
                self._wake.clear()
                try:
                    await asyncio.wait_for(self._wake.wait(), timeout=1.0)
                except TimeoutError:
                    pass

    async def _deliver_batch(self, rows: list[dict[str, object]]) -> None:
        """Deliver adds concurrently, preserving deletion ordering barriers."""
        active: set[asyncio.Task[None]] = set()

        async def wait_for_active() -> None:
            if active:
                await asyncio.gather(*active)
                active.clear()

        for row in rows:
            # A deletion must wait for earlier additions to finish. This preserves
            # the outbox's original ordering for session and user erasure.
            if row["operation"] == "delete":
                await wait_for_active()
                await self._deliver(row)
                continue

            active.add(asyncio.create_task(self._deliver(row)))
            if len(active) >= DELIVERY_CONCURRENCY:
                _, active = await asyncio.wait(active, return_when=asyncio.FIRST_COMPLETED)

        await wait_for_active()

    async def _deliver(self, row: dict[str, object]) -> None:
        try:
            if row["operation"] == "add":
                response = await self.client.post(
                    f"{self.base_url}/v3/documents",
                    json=json.loads(str(row["payload_json"])),
                )
            else:
                payload = json.loads(str(row["payload_json"]))
                if isinstance(payload, dict) and payload.get("containerTags"):
                    response = await self.client.request(
                        "DELETE",
                        f"{self.base_url}/v3/documents/bulk",
                        json=payload,
                    )
                else:
                    response = await self.client.delete(
                        f"{self.base_url}/v3/documents/{quote(str(row['custom_id']), safe='')}"
                    )
            if row["operation"] == "delete" and response.status_code == 404:
                pass
            else:
                response.raise_for_status()
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            attempts = int(row["attempts"]) + 1
            failed = attempts >= 10
            delay = min(300, 5 * (2 ** min(attempts - 1, 6)))
            with self.database.transaction() as conn:
                conn.execute(
                    "UPDATE memory_outbox SET status=?,attempts=?,next_attempt_at=?,last_error=? WHERE id=?",
                    (
                        "failed" if failed else "pending",
                        attempts,
                        (datetime.now(UTC) + timedelta(seconds=delay)).isoformat(),
                        type(exc).__name__,
                        row["id"],
                    ),
                )
            logger.warning("memory_outbox_delivery_failed operation=%s attempts=%d", row["operation"], attempts)
            return
        with self.database.transaction() as conn:
            conn.execute(
                "UPDATE memory_outbox SET status='completed',completed_at=?,last_error=NULL WHERE id=?",
                (self._now(), row["id"]),
            )

    def _enqueue(
        self,
        *,
        operation: str,
        user_id: UUID,
        session_id: UUID | None,
        custom_id: str,
        idempotency_key: str | None,
        payload: dict[str, object],
    ) -> None:
        now = self._now()
        with self.database.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO memory_outbox("
                "id,operation,user_id,session_id,container_tag,custom_id,idempotency_key,payload_json,status,next_attempt_at,created_at"
                ") VALUES (?,?,?,?,?,?,?,?,'pending',?,?)",
                (
                    str(uuid4()),
                    operation,
                    str(user_id),
                    str(session_id) if session_id else None,
                    self.container_tag(user_id),
                    custom_id,
                    idempotency_key,
                    json.dumps(payload),
                    now,
                    now,
                ),
            )
        self._wake.set()

    def _context(self, data: dict[str, object]) -> MemoryContext:
        profile = data.get("profile") if isinstance(data.get("profile"), dict) else {}
        assert isinstance(profile, dict)
        buckets = profile.get("buckets") if isinstance(profile.get("buckets"), dict) else {}
        assert isinstance(buckets, dict)
        search_results = data.get("searchResults") if isinstance(data.get("searchResults"), dict) else {}
        assert isinstance(search_results, dict)
        raw_results = search_results.get("results") if isinstance(search_results.get("results"), list) else []
        relevant: list[str] = []
        for item in raw_results[: self.max_results]:
            if not isinstance(item, dict):
                continue
            text = item.get("memory") or item.get("content") or item.get("text")
            if isinstance(text, str) and text.strip():
                relevant.append(text.strip())
        return MemoryContext(
            static_facts=self._strings(profile.get("static")),
            dynamic_context=self._strings(profile.get("dynamic")),
            preferences=self._strings(buckets.get("preferences")),
            relevant_memories=relevant,
        )

    @staticmethod
    def _strings(value: object) -> list[str]:
        return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()
