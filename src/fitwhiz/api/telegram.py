"""Telegram Bot API webhook and authenticated Mini App endpoints."""

from pathlib import Path

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse

from fitwhiz.models.api import ExerciseSearchResponse

router = APIRouter(prefix="/telegram", tags=["telegram"])
MINI_APP_DIR = Path(__file__).resolve().parents[1] / "frontend" / "telegram_exercises"


@router.post("/webhook", status_code=200)
async def telegram_webhook(
    payload: dict[str, object],
    request: Request,
    telegram_secret: str | None = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
) -> dict[str, bool]:
    service = request.app.state.telegram
    try:
        valid = service.verify_secret(telegram_secret)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Telegram is not configured") from exc
    if not valid:
        raise HTTPException(status_code=401, detail="Invalid Telegram webhook secret")
    await service.handle_update(payload)
    return {"ok": True}


@router.get("/miniapp/exercises", include_in_schema=False)
def exercise_mini_app() -> FileResponse:
    return FileResponse(MINI_APP_DIR / "index.html")


@router.get("/miniapp/exercises/search", response_model=ExerciseSearchResponse)
def search_mini_app_exercises(
    request: Request,
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(default=8, ge=1, le=8),
    init_data: str | None = Header(default=None, alias="X-Telegram-Init-Data"),
) -> ExerciseSearchResponse:
    if len(q.strip()) < 2:
        raise HTTPException(status_code=422, detail="Exercise search requires at least two non-space characters")
    if not init_data:
        raise HTTPException(status_code=401, detail="Telegram Mini App credentials are required")
    try:
        user_id = request.app.state.telegram.mini_app_user(init_data)
        candidates = request.app.state.exercise_catalog.search(q, limit, request.app.state.database, user_id)
        exercises = []
        for item in candidates:
            if not item.get("id") or not item.get("thumbnail_url"):
                continue
            if request.app.state.exercise_catalog.get(str(item["id"])).get("gif_url"):
                exercises.append(item)
    except PermissionError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return ExerciseSearchResponse(query=q.strip(), count=len(exercises), exercises=exercises)
