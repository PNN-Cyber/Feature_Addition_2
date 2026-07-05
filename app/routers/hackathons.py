from __future__ import annotations

from fastapi import APIRouter

# pyrefly: ignore [missing-import]
from app.schemas.hackathon import EvaluationScores, HackathonSummary, Submission, SubmissionsListResponse

router = APIRouter(tags=["Hackathons"])

# TODO: This currently returns hardcoded placeholder data.
# Once a Hackathon/Submission data model exists (see infrastructure/models.py),
# replace these with real DB-backed lookups the same way leaderboard_service does.

_DEMO_HACKATHON = HackathonSummary(
    id="demo",
    name="Summer 2026 Hackathon",
    start_date="2026-07-01",
    end_date="2026-07-03",
    status="completed",
)

_DEMO_SUBMISSIONS = [
    Submission(
        id="1",
        team_name="Team Falcon",
        title="Smart Attendance Tracker",
        link="https://code.swecha.org/example/attendance-tracker",
        submitted_at="2026-07-03T14:00:00Z",
        scores=EvaluationScores(innovation=8, impact=9, feasibility=7, presentation=8),
        total=32,
    ),
    Submission(
        id="2",
        team_name="Team Nimbus",
        title="Corpus Data Explorer",
        link="https://code.swecha.org/example/corpus-explorer",
        submitted_at="2026-07-03T15:30:00Z",
        scores=EvaluationScores(innovation=7, impact=6, feasibility=9, presentation=7),
        total=29,
    ),
]


@router.get(
    "/{hackathon_id}",
    response_model=HackathonSummary,
    summary="Get Hackathon Summary",
    description="Returns summary details for a single hackathon (name, dates, status).",
)
def get_hackathon(hackathon_id: str) -> HackathonSummary:
    return _DEMO_HACKATHON


@router.get(
    "/{hackathon_id}/submissions",
    response_model=SubmissionsListResponse,
    summary="List Hackathon Submissions",
    description="Returns all submissions for a hackathon, including per-criterion evaluation scores and totals.",
)
def list_submissions(hackathon_id: str) -> SubmissionsListResponse:
    return SubmissionsListResponse(submissions=_DEMO_SUBMISSIONS)
