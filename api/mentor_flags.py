# api/mentor_flags.py

from datetime import datetime
from models.corroboration_flags import CorroborationFlag


def dismiss_flag(db_session, flag_id: int, mentor_id: int, resolution_note: str = None):
    """
    Mentor dismisses a corroboration flag with an optional note.
    This works for ALL check_types including activity_without_standup.
    """
    
    flag = db_session.query(CorroborationFlag).filter_by(id=flag_id).first()
    
    if not flag:
        raise ValueError(f"Flag {flag_id} not found")
    
    # ✅ Dismiss the flag
    flag.resolved = True
    flag.resolved_by = mentor_id
    flag.resolved_at = datetime.utcnow()
    flag.resolution_note = resolution_note or "Dismissed by mentor"
    
    db_session.commit()
    
    return {
        "success": True,
        "flag_id": flag.id,
        "check_type": flag.check_type,
        "resolved_at": flag.resolved_at.isoformat()
    }