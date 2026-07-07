# services/corroboration_service.py

from datetime import date
from typing import Optional, List
from models.corroboration_flags import CorroborationFlag, CorroborationCheckType
from services.gitlab_tracker_service import GitLabTrackerService
from services.standup_service import StandupService


class CorroborationService:
    """
    Runs all corroboration checks between GitLab activity and standup submissions.
    """
    
    def __init__(self, db_session):
        self.db = db_session
        self.gitlab = GitLabTrackerService(db_session)
        self.standup = StandupService(db_session)
    
    # ============================================================
    # ✅ NEW METHOD - This is the feature you're building!
    # ============================================================
    def check_activity_without_standup(
        self, 
        intern_id: int, 
        check_date: date
    ) -> Optional[CorroborationFlag]:
        """
        CHECK: GitLab activity exists on this date, but NO standup was submitted.
        
        This is the INVERSE of "standup submitted but no GitLab activity".
        
        Steps:
        1. Query GitLab for activity on check_date
        2. If NO activity → return None (check doesn't apply)
        3. If activity exists → check standup submissions
        4. If standup submitted → return None (all good)
        5. If NO standup → CREATE FLAG (communication gap)
        """
        
        # Step 1: Get GitLab activity for this date
        gitlab_activity = self.gitlab.get_activity_by_date(
            user_id=intern_id,
            check_date=check_date
        )
        
        # Step 2: No GitLab activity? This check doesn't apply.
        if not gitlab_activity:
            return None
        
        # Step 3: Check if standup was submitted at ANY of 4 slots
        standup_exists = self.standup.has_submission_on_date(
            intern_id=intern_id,
            date=check_date
        )
        
        # Step 4: Standup found? Great, no flag needed.
        if standup_exists:
            return None
        
        # Step 5: 🚩 FLAG CONDITION MET!
        # GitLab activity present + NO standup = communication gap
        flag = CorroborationFlag(
            intern_id=intern_id,
            check_type=CorroborationCheckType.activity_without_standup.value,
            check_date=check_date,
            # Relevant rubric parameter: they did work but didn't communicate it
            related_parameter_key="communicates_well",
            details={
                "gitlab_activity_count": len(gitlab_activity),
                "activity_types": list(set([a["type"] for a in gitlab_activity])),
                "standup_slots_checked": 4,
                "standup_submitted": False,
                "message": (
                    f"Found {len(gitlab_activity)} GitLab activities "
                    f"({', '.join(set([a['type'] for a in gitlab_activity]))}) "
                    f"but no standup submitted at any of the 4 daily slots."
                )
            },
            resolved=False,
            resolution_note=None
        )
        
        return flag
    
    # ============================================================
    # Run ALL checks (call this from your scheduler/job)
    # ============================================================
    def run_daily_checks(self, intern_id: int, check_date: date) -> List[CorroborationFlag]:
        """
        Run all corroboration checks for an intern on a specific date.
        Returns list of flags that were created.
        """
        new_flags = []
        
        # ✅ Run the NEW check
        flag = self.check_activity_without_standup(intern_id, check_date)
        if flag:
            new_flags.append(flag)
            self.db.add(flag)  # Save to database
        
        # Add other existing checks here (from #87)
        # flag2 = self.check_no_gitlab_activity(intern_id, check_date)
        # if flag2: new_flags.append(flag2)
        
        self.db.commit()
        return new_flags