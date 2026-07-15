from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import DeadlineRewardListResponse, DeadlineRewardPayload, DeadlineRewardRecord
from internship_activity_tracker.application import deadline_reward_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Deadline Rewards"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Insufficient access for this reward."}}
_404 = {404: {"description": "Intern not found."}}


@router.post(
    "",
    response_model=DeadlineRewardRecord,
    status_code=201,
    summary="Grant Deadline Improvement Reward",
    description=(
        "Mentors and admins can recognize an intern who corrected a repeated deadline-miss pattern. "
        "A reward is unique per intern, deadline type, and correction period."
    ),
    responses={**_401, **_403, **_404, 409: {"description": "Duplicate reward for this period."}},
)
def grant_reward(
    payload: DeadlineRewardPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = deadline_reward_service.grant_reward(
        db,
        current_user,
        intern_id=payload.intern_id,
        deadline_type=payload.deadline_type,
        reward_period_start=payload.reward_period_start,
        reward_period_end=payload.reward_period_end,
        evidence_note=payload.evidence_note,
        reward_label=payload.reward_label,
    )
    return DeadlineRewardRecord(**result)


@router.get(
    "",
    response_model=DeadlineRewardListResponse,
    summary="List Deadline Improvement Rewards",
    description=(
        "Interns see their own rewards. Mentors see rewards for their assigned batches. "
        "Admins can filter across all batches and interns."
    ),
    responses={**_401, **_403},
)
def list_rewards(
    intern_id: int | None = Query(default=None),
    batch_id: int | None = Query(default=None),
    deadline_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rewards = deadline_reward_service.list_rewards(
        db,
        current_user,
        intern_id=intern_id,
        batch_id=batch_id,
        deadline_type=deadline_type,
    )
    return DeadlineRewardListResponse(rewards=[DeadlineRewardRecord(**reward) for reward in rewards])
