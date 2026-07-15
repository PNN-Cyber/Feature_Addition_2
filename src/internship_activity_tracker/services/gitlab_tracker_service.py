# services/gitlab_tracker_service.py

from datetime import date
from typing import List, Dict, Any


class GitLabTrackerService:
    """
    Queries existing GitLab tracker data.
    Assumes you already have GitLab activity stored in your database from #87.
    """
    
    def __init__(self, db_session):
        self.db = db_session
    
    def get_activity_by_date(self, user_id: int, check_date: date) -> List[Dict[str, Any]]:
        """
        Get ALL GitLab activity for a user on a specific date.
        Returns list of activities (commits, MRs, issues).
        If no activity, returns empty list.
        """
        # ✅ ADAPT THIS QUERY to your actual table names!
        # Example using SQLAlchemy - change to match your schema
        
        query = """
            SELECT 
                id,
                activity_type,      -- e.g., 'commit', 'merge_request', 'issue'
                project_name,
                description,
                created_at
            FROM gitlab_activities    -- <-- CHANGE TO YOUR ACTUAL TABLE NAME
            WHERE user_id = :user_id
              AND DATE(created_at) = :check_date
        """
        
        result = self.db.execute(query, {
            "user_id": user_id,
            "check_date": check_date
        }).fetchall()
        
        # Convert to list of dicts
        activities = []
        for row in result:
            activities.append({
                "id": row.id,
                "type": row.activity_type,
                "project": row.project_name,
                "description": row.description,
                "created_at": row.created_at
            })
        
        return activities