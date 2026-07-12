"""Transparent Memory Map endpoints."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response

from fitwhiz.api.chat import LOCAL_USER_ID
from fitwhiz.models.api import MemoryEditRequest, MemoryVersionRequest

router = APIRouter(prefix="/v1/memories", tags=["memories"])


def _translate(exc: Exception) -> HTTPException:
    if isinstance(exc, LookupError):
        return HTTPException(404, str(exc))
    if isinstance(exc, RuntimeError):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


@router.get("")
def list_memories(request: Request, include_retired: bool = Query(default=True)) -> dict[str, object]:
    return request.app.state.memory_ledger.list(LOCAL_USER_ID, include_retired)


@router.patch("/{memory_id}")
def edit_memory(memory_id: UUID, payload: MemoryEditRequest, request: Request) -> dict[str, object]:
    try:
        return request.app.state.memory_ledger.edit(
            LOCAL_USER_ID, memory_id, payload.statement, payload.category, payload.version
        )
    except (LookupError, RuntimeError, ValueError) as exc:
        raise _translate(exc) from exc


@router.post("/{memory_id}/retire")
def retire_memory(memory_id: UUID, payload: MemoryVersionRequest, request: Request) -> dict[str, object]:
    try:
        return request.app.state.memory_ledger.retire(LOCAL_USER_ID, memory_id, payload.version)
    except (LookupError, RuntimeError, ValueError) as exc:
        raise _translate(exc) from exc


@router.delete("/{memory_id}", status_code=204)
def forget_memory(memory_id: UUID, payload: MemoryVersionRequest, request: Request) -> Response:
    try:
        request.app.state.memory_ledger.forget(LOCAL_USER_ID, memory_id, payload.version)
    except (LookupError, RuntimeError, ValueError) as exc:
        raise _translate(exc) from exc
    return Response(status_code=204)
