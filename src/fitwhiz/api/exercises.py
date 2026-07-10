"""Search and detail endpoints for the pinned exercise catalog."""

from fastapi import APIRouter, HTTPException, Query, Request

from fitwhiz.api.chat import LOCAL_USER_ID
from fitwhiz.models.api import ExerciseDetailResponse, ExerciseSearchResponse


router = APIRouter(prefix="/v1/exercises", tags=["exercises"])


@router.get("", response_model=ExerciseSearchResponse)
def search_exercises(
    request: Request,
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(default=8, ge=1, le=8),
) -> ExerciseSearchResponse:
    if len(q.strip()) < 2:
        raise HTTPException(status_code=422, detail="Exercise search requires at least two non-space characters")
    try:
        results = request.app.state.exercise_catalog.search(q, limit, request.app.state.database, LOCAL_USER_ID)
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return ExerciseSearchResponse(query=q.strip(), count=len(results), exercises=results)


@router.get("/{exercise_id}", response_model=ExerciseDetailResponse)
def exercise_detail(exercise_id: str, request: Request) -> ExerciseDetailResponse:
    if not exercise_id.isdigit() or len(exercise_id) > 20:
        raise HTTPException(status_code=404, detail="Exercise not found")
    try:
        return ExerciseDetailResponse(**request.app.state.exercise_catalog.get(exercise_id))
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
