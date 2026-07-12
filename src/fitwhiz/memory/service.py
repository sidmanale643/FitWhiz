"""Memory service boundary used by the FitWhiz agent."""

from typing import Protocol
from uuid import UUID

from fitwhiz.memory.models import MemoryContext


class MemoryService(Protocol):
    async def recall(self, user_id: UUID, query: str) -> MemoryContext: ...

    def enqueue_exchange(
        self,
        user_id: UUID,
        session_id: UUID,
        user_message: str,
        assistant_message: str,
        client_message_id: str,
        *,
        channel: str = "chat",
    ) -> None: ...

    def enqueue_document(
        self,
        *,
        user_id: UUID,
        session_id: UUID | None,
        custom_id: str,
        content: str,
        metadata: dict[str, str | int | float | bool],
    ) -> None: ...

    def enqueue_session_deletion(self, user_id: UUID, session_id: UUID) -> None: ...

    def enqueue_user_deletion(self, user_id: UUID) -> None: ...

    def enqueue_document_deletion(self, user_id: UUID, custom_id: str) -> None: ...

    def enqueue_container_reset(self, user_id: UUID) -> None: ...

    async def start(self) -> None: ...

    async def close(self) -> None: ...


class NullMemoryService:
    async def recall(self, user_id: UUID, query: str) -> MemoryContext:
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
        return None

    def enqueue_document(
        self,
        *,
        user_id: UUID,
        session_id: UUID | None,
        custom_id: str,
        content: str,
        metadata: dict[str, str | int | float | bool],
    ) -> None:
        return None

    def enqueue_session_deletion(self, user_id: UUID, session_id: UUID) -> None:
        return None

    def enqueue_user_deletion(self, user_id: UUID) -> None:
        return None

    def enqueue_document_deletion(self, user_id: UUID, custom_id: str) -> None:
        return None

    def enqueue_container_reset(self, user_id: UUID) -> None:
        return None

    async def start(self) -> None:
        return None

    async def close(self) -> None:
        return None
