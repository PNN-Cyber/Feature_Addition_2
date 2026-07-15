# services/standup_service.py

from datetime import date


class StandupService:
    """
    Handles standup submissions.
    """
    
    def __init__(self, db_session):
        self.db = db_session
    
    def has_submission_on_date(self, intern_id: int, check_date: date) -> bool:
        """
        Check if intern submitted a standup at ANY of the 4 daily slots on this date.
        Returns True if at least one submission exists, False otherwise.
        """
        # ✅ ADAPT THIS QUERY to your actual table and column names!
        
        query = """
            SELECT COUNT(*) as count
            FROM standups                    # <-- CHANGE TO YOUR ACTUAL TABLE NAME
            WHERE intern_id = :intern_id
              AND DATE(submitted_at) = :check_date   # <-- CHANGE COLUMN NAME IF NEEDED
        """
        
        result = self.db.execute(query, {
            "intern_id": intern_id,
            "check_date": check_date
        }).fetchone()
        
        return result.count > 0