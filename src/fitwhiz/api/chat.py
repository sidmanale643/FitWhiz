"""Channel-neutral HTTP chat and local session endpoints."""

import logging
from uuid import UUID, uuid5, NAMESPACE_URL

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from fitwhiz.models.api import (
    ChatRequest,
    ChatResponse,
    ChatSessionCollectionResponse,
    ChatSessionDetailResponse,
)

router = APIRouter(prefix="/v1", tags=["chat"])
LOCAL_USER_ID = uuid5(NAMESPACE_URL, "fitwhiz:local-user")
logger = logging.getLogger(__name__)


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    result = await request.app.state.agent.respond(
        LOCAL_USER_ID,
        payload.message,
        payload.session_id,
        payload.client_message_id,
    )
    logger.info("chat_request_completed session_id=%s tool_calls=%d", result.session_id, len(result.tool_calls))
    return ChatResponse(
        session_id=result.session_id,
        message=result.message,
        question=result.question,
        tool_calls=result.tool_calls,
        data_changed=result.data_changed,
    )


@router.post("/chat/stream")
async def chat_stream(payload: ChatRequest, request: Request) -> StreamingResponse:
    async def event_generator():
        async for event in request.app.state.agent.respond_stream(
            LOCAL_USER_ID,
            payload.message,
            payload.session_id,
            payload.client_message_id,
        ):
            yield event

    return StreamingResponse(event_generator(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"})


@router.get("/sessions", response_model=ChatSessionCollectionResponse)
def list_sessions(request: Request) -> ChatSessionCollectionResponse:
    with request.app.state.database.transaction() as conn:
        rows = conn.execute(
            """
            SELECT
                sessions.id,
                sessions.created_at,
                MAX(messages.created_at) AS updated_at,
                COUNT(messages.id) AS message_count,
                COALESCE((
                    SELECT SUBSTR(first_message.content, 1, 80)
                    FROM messages AS first_message
                    WHERE first_message.session_id = sessions.id
                      AND first_message.user_id = sessions.user_id
                      AND first_message.role = 'user'
                    ORDER BY first_message.created_at, first_message.id
                    LIMIT 1
                ), 'New conversation') AS title,
                COALESCE((
                    SELECT SUBSTR(last_message.content, 1, 140)
                    FROM messages AS last_message
                    WHERE last_message.session_id = sessions.id
                      AND last_message.user_id = sessions.user_id
                    ORDER BY last_message.created_at DESC, last_message.id DESC
                    LIMIT 1
                ), '') AS preview
            FROM sessions
            JOIN messages
              ON messages.session_id = sessions.id
             AND messages.user_id = sessions.user_id
            WHERE sessions.user_id = ?
            GROUP BY sessions.id, sessions.created_at
            ORDER BY updated_at DESC, sessions.created_at DESC
            LIMIT 100
            """,
            (str(LOCAL_USER_ID),),
        ).fetchall()
    return ChatSessionCollectionResponse(sessions=[dict(row) for row in rows])


@router.get("/sessions/{session_id}", response_model=ChatSessionDetailResponse)
def inspect_session(session_id: UUID, request: Request) -> ChatSessionDetailResponse:
    with request.app.state.database.transaction() as conn:
        session = conn.execute(
            "SELECT id FROM sessions WHERE user_id=? AND id=?",
            (str(LOCAL_USER_ID), str(session_id)),
        ).fetchone()
        rows = conn.execute(
            "SELECT role,content,created_at FROM messages WHERE user_id=? AND session_id=? ORDER BY created_at,id",
            (str(LOCAL_USER_ID), str(session_id)),
        ).fetchall()
    if not session:
        raise HTTPException(404, "Session not found")
    return ChatSessionDetailResponse(id=session_id, messages=[dict(row) for row in rows])


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: UUID, request: Request) -> None:
    request.app.state.memory.enqueue_session_deletion(LOCAL_USER_ID, session_id)
    request.app.state.memory_ledger.delete_session_sources(LOCAL_USER_ID, session_id)
    with request.app.state.database.transaction() as conn:
        conn.execute("DELETE FROM messages WHERE user_id=? AND session_id=?",(str(LOCAL_USER_ID),str(session_id)))
        conn.execute("DELETE FROM tool_traces WHERE user_id=? AND session_id=?",(str(LOCAL_USER_ID),str(session_id)))
        conn.execute("DELETE FROM pending_actions WHERE user_id=? AND session_id=?",(str(LOCAL_USER_ID),str(session_id)))
        conn.execute("UPDATE meal_entries SET session_id=NULL WHERE user_id=? AND session_id=?",(str(LOCAL_USER_ID),str(session_id)))
        conn.execute("UPDATE workouts SET session_id=NULL WHERE user_id=? AND session_id=?",(str(LOCAL_USER_ID),str(session_id)))
        conn.execute("DELETE FROM sessions WHERE user_id=? AND id=?",(str(LOCAL_USER_ID),str(session_id)))
    logger.info("chat_session_deleted session_id=%s", session_id)
