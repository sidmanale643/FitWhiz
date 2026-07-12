"""Profile setup and calculated nutrition targets."""

from fastapi import APIRouter, HTTPException, Request

from fitwhiz.api.chat import LOCAL_USER_ID
from fitwhiz.models.api import ProfileSetupRequest, ProfileTargetsResponse
from fitwhiz.services.profile_targets import ProfileTargetService

router = APIRouter(prefix="/v1/profile", tags=["profile"])


@router.get("", response_model=ProfileTargetsResponse)
def get_profile(request: Request) -> ProfileTargetsResponse:
    result = ProfileTargetService(request.app.state.database).get(LOCAL_USER_ID)
    if result is None:
        raise HTTPException(404, "Profile not found")
    return result


@router.put("", response_model=ProfileTargetsResponse)
def save_profile(payload: ProfileSetupRequest, request: Request) -> ProfileTargetsResponse:
    result = ProfileTargetService(request.app.state.database).save(LOCAL_USER_ID, payload)
    request.app.state.memory_ledger.sync_structured(LOCAL_USER_ID)
    return result
