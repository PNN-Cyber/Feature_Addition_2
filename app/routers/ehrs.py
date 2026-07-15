from __future__ import annotations

import os

import requests
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_ehrs_token

# pyrefly: ignore [missing-import]
from app.schemas.ehrs import EHRSLoginPayload, EHRSLoginResponse, VolunteerParticipationResponse

# pyrefly: ignore [missing-import]
from app.session_store import ensure_session
from internship_activity_tracker.application import ehrs_service
from internship_activity_tracker.infrastructure.ehrs.client import EHRSClient
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["EHRS"])

_401 = {401: {"description": "Corpus login required."}}


def _ehrs_client(token: str) -> EHRSClient:
    client = EHRSClient()
    client.token = token
    return client


@router.post(
    "/login",
    response_model=EHRSLoginResponse,
    summary="EHRS Login",
    description=(
        "Authenticate with your ehrs.swecha.org (medical camp platform) phone number and password. "
        "Returns a JWT access token and stores it in the server-side session. Requires Corpus login first."
    ),
    responses={**_401, 401: {"description": "Invalid EHRS credentials."}},
)
def ehrs_login(
    body: EHRSLoginPayload,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
):
    client = EHRSClient()
    try:
        token = client.login(body.phone_number, body.password)
    except requests.HTTPError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid EHRS credentials.") from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    browser_session = ensure_session(request, response)
    browser_session.ehrs_token = token
    if os.getenv("DEBUG", "false").lower() in ("true", "1"):
        response.headers["X-EHRS-Token"] = token
    return EHRSLoginResponse(token=token)


@router.get(
    "/volunteer-participation",
    response_model=VolunteerParticipationResponse,
    summary="Get My EHRS Volunteer Participation",
    description=(
        "Returns the authenticated volunteer's camp signups, attendance status, role logs, "
        "login/logout times, and active badges."
    ),
    responses={
        **_401,
        401: {"description": "EHRS login required."},
    },
)
def get_volunteer_participation(
    ehrs_token: str = Depends(get_ehrs_token),
    current_user: User = Depends(get_current_user),
):
    client = _ehrs_client(ehrs_token)
    try:
        return VolunteerParticipationResponse(**ehrs_service.get_volunteer_participation(client))
    except requests.HTTPError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="EHRS request failed.") from exc
