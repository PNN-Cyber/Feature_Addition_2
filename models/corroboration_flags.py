# models/corroboration_flags.py

from enum import Enum
from datetime import datetime, date
from typing import Optional, Dict, Any
from sqlalchemy import Column, Integer, String, Date, DateTime, Boolean, JSON, Text
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()


class CorroborationCheckType(str, Enum):
    """All possible types of corroboration checks."""
    no_gitlab_activity = "no_gitlab_activity"           # From #87
    standup_without_gitlab = "standup_without_gitlab"   # From #87
    # ✅ NEW - Add this line
    activity_without_standup = "activity_without_standup"


class CorroborationFlag(Base):
    """
    Database table for corroboration flags.
    One row = one flag raised for one intern on one date.
    """
    __tablename__ = "corroboration_flags"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    intern_id = Column(Integer, nullable=False, index=True)
    
    # ✅ The check type - now includes "activity_without_standup"
    check_type = Column(String(50), nullable=False)
    
    check_date = Column(Date, nullable=False)
    
    # Which rubric parameter this flag relates to
    related_parameter_key = Column(String(50), nullable=False)
    
    # Details about what triggered the flag (JSON)
    details = Column(JSON, default=dict)
    
    # Dismissal fields (from #87)
    resolved = Column(Boolean, default=False)
    resolution_note = Column(Text, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    resolved_by = Column(Integer, nullable=True)  # mentor user ID
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f"<Flag {self.check_type} for intern {self.intern_id} on {self.check_date}>"