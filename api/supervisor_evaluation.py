# api/supervisor_evaluation.py

from models.corroboration_flags import CorroborationFlag, CorroborationCheckType
from sqlalchemy import and_


def get_evaluation_with_flags(db_session, intern_id: int, period_start: date, period_end: date):
    """
    Fetch rubric parameters with attached corroboration flags.
    Call this when loading the supervisor evaluation page (#66).
    """
    
    # Base rubric structure
    rubric = {
        "is_punctual": {
            "score": None,
            "max_score": 5,
            "flags": []
        },
        "communicates_well": {
            "score": None,
            "max_score": 5,
            "flags": []
        },
        # ... other parameters
    }
    
    # Fetch ACTIVE (unresolved) flags for this intern in the period
    active_flags = db_session.query(CorroborationFlag).filter(
        and_(
            CorroborationFlag.intern_id == intern_id,
            CorroborationFlag.check_date >= period_start,
            CorroborationFlag.check_date <= period_end,
            CorroborationFlag.resolved == False  # Only unresolved flags
        )
    ).all()
    
    # ✅ Attach flags to relevant rubric parameters
    for flag in active_flags:
        if flag.check_type == CorroborationCheckType.activity_without_standup.value:
            
            # Primary parameter: communicates_well
            # (They did work but failed to communicate via standup)
            rubric["communicates_well"]["flags"].append({
                "flag_id": flag.id,
                "check_type": flag.check_type,
                "date": flag.check_date.isoformat(),
                "details": flag.details,
                "dismissible": True,  # Frontend: show "Dismiss" button
                "message": flag.details.get("message", "GitLab activity without standup")
            })
            
            # Optional: Also attach to is_punctual if your rubric considers
            # missing standups as a punctuality issue
            # rubric["is_punctual"]["flags"].append({...})
    
    return rubric