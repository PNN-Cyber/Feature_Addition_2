from fastapi import APIRouter

router = APIRouter(prefix="/pipeline-health", tags=["Pipeline Health"])


@router.get("/")
def get_pipeline_health():
    return {
        "summary": {
            "ci_configured_percent": 0,
            "average_pipeline_score": 0,
            "failing_or_missing_ci": [],
        },
        "interns": [],
    }
