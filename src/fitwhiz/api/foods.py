"""Search endpoint for meal logging suggestions."""

from fastapi import APIRouter, HTTPException, Query, Request

from fitwhiz.api.chat import LOCAL_USER_ID
from fitwhiz.models.api import FoodSearchResponse


router = APIRouter(prefix="/v1/foods", tags=["foods"])


@router.get("", response_model=FoodSearchResponse)
def search_foods(
    request: Request,
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(default=8, ge=1, le=8),
) -> FoodSearchResponse:
    if len(q.strip()) < 2:
        raise HTTPException(status_code=422, detail="Food search requires at least two non-space characters")
    try:
        results = request.app.state.food_catalog.search(q, limit, request.app.state.database, LOCAL_USER_ID)
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return FoodSearchResponse(query=q.strip(), count=len(results), foods=results)
