from typing import Any, Dict

from internship_activity_tracker.application.schemas import SupervisorEvaluationResponse


def calculate_composite_grade(
    base_evaluation: SupervisorEvaluationResponse, include_trends: bool = False
) -> Dict[str, Any]:
    """
    Calculates a composite grade suggestion based on point-in-time signals.
    Optionally incorporates trend signals (#59) if include_trends is True.
    """
    # Simple average of point-in-time scores
    scores = [
        base_evaluation.performs_dependably.point_in_time_score,
        base_evaluation.learns_quickly.point_in_time_score,
        base_evaluation.demonstrates_organizational_skills.point_in_time_score,
        base_evaluation.is_self_reliant.point_in_time_score,
        base_evaluation.uses_time_effectively.point_in_time_score,
    ]
    base_score = sum(scores) / len(scores)

    suggested_grade = "Pass" if base_score >= 7.0 else "Needs Improvement"

    if include_trends:
        # Example logic: bump grade if mostly improving
        trends = [
            base_evaluation.performs_dependably.trend,
            base_evaluation.learns_quickly.trend,
            base_evaluation.demonstrates_organizational_skills.trend,
            base_evaluation.is_self_reliant.trend,
            base_evaluation.uses_time_effectively.trend,
        ]

        improving_count = sum(1 for t in trends if t and t.direction == "improving")
        declining_count = sum(1 for t in trends if t and t.direction == "declining")

        if improving_count > 2 and suggested_grade == "Needs Improvement":
            suggested_grade = "Pass (Trend Override)"
        elif declining_count > 2 and suggested_grade == "Pass":
            suggested_grade = "Needs Improvement (Trend Warning)"

    return {"base_score": base_score, "suggested_grade": suggested_grade, "trends_included": include_trends}
