from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_db  # pyrefly: ignore [missing-import]
from internship_activity_tracker.application.schemas import EvaluationSignal, SupervisorEvaluationResponse, TrendSignal
from internship_activity_tracker.application.trend_service import get_metric_trend

router = APIRouter(prefix="/api/v1/supervisor", tags=["Supervisor Evaluation"])


def _build_evaluation_signal(session, user_id: int, metric_key: str, default_score: float) -> EvaluationSignal:
    trend_data = get_metric_trend(session, user_id, metric_key)
    trend_signal = None
    if trend_data and trend_data.get("direction"):
        trend_signal = TrendSignal(**trend_data)

    return EvaluationSignal(point_in_time_score=default_score, trend=trend_signal)


@router.get("/evaluation/{user_id}", response_model=SupervisorEvaluationResponse)
def get_supervisor_evaluation(user_id: int, session: Session = Depends(get_db)):
    """
    Placeholder endpoint for supervisor evaluation with integrated trends.
    """
    # Placeholder mapping
    return SupervisorEvaluationResponse(
        performs_dependably=_build_evaluation_signal(session, user_id, "performs_dependably", 8.5),
        learns_quickly=_build_evaluation_signal(session, user_id, "learns_quickly", 9.0),
        demonstrates_organizational_skills=_build_evaluation_signal(
            session, user_id, "demonstrates_organizational_skills", 7.5
        ),
        is_self_reliant=_build_evaluation_signal(session, user_id, "is_self_reliant", 8.0),
        uses_time_effectively=_build_evaluation_signal(session, user_id, "uses_time_effectively", 8.2),
    )
