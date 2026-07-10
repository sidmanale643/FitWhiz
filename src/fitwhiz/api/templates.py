"""API for reusable custom workout and meal-plan templates."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response

from fitwhiz.api.chat import LOCAL_USER_ID
from fitwhiz.models.api import (
    CustomMealPlanTemplateRequest,
    CustomWorkoutTemplateRequest,
    TemplateCollectionResponse,
    TemplateResponse,
)
from fitwhiz.services.templates import TemplateService

router = APIRouter(prefix="/v1/templates", tags=["templates"])


@router.get("", response_model=TemplateCollectionResponse)
def list_templates(request: Request) -> TemplateCollectionResponse:
    return TemplateCollectionResponse(**TemplateService(request.app.state.database).list(LOCAL_USER_ID))


@router.post("/workouts", response_model=TemplateResponse, status_code=201)
def create_workout_template(
    payload: CustomWorkoutTemplateRequest, request: Request
) -> TemplateResponse:
    try:
        result = TemplateService(request.app.state.database, request.app.state.exercise_catalog).create(LOCAL_USER_ID, "workout", payload)
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (LookupError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return TemplateResponse(**result)


@router.post("/meal-plans", response_model=TemplateResponse, status_code=201)
def create_meal_plan_template(
    payload: CustomMealPlanTemplateRequest, request: Request
) -> TemplateResponse:
    return TemplateResponse(
        **TemplateService(request.app.state.database).create(LOCAL_USER_ID, "meal_plan", payload)
    )


@router.delete("/{template_id}", status_code=204)
def delete_template(template_id: UUID, request: Request) -> Response:
    try:
        TemplateService(request.app.state.database).delete(LOCAL_USER_ID, template_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return Response(status_code=204)
