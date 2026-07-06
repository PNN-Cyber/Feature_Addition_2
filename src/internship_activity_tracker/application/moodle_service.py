from __future__ import annotations

import os

from internship_activity_tracker.application.exceptions import NotFoundError
from internship_activity_tracker.infrastructure.moodle.client import MoodleClient


def _training_course_ids() -> set[int]:
    raw = os.getenv("MOODLE_TRAINING_COURSE_IDS", "")
    return {int(part.strip()) for part in raw.split(",") if part.strip().isdigit()}


def _completion_percentage(completion_status: dict) -> float:
    completions = ((completion_status or {}).get("completionstatus") or {}).get("completions") or []
    if not completions:
        return 0.0
    completed = sum(1 for item in completions if item.get("complete"))
    return round(completed / len(completions) * 100, 1)


def get_training_progress(moodle_client: MoodleClient, email: str) -> dict:
    """Per training course: completion %, per-activity completion, and grades.

    Scopes "training phase" to whatever the intern's enrollment/completion/grades
    look like in MOODLE_TRAINING_COURSE_IDS — no separate phase model.
    """
    user = moodle_client.get_user_by_email(email)
    if user is None:
        raise NotFoundError(f"No Moodle account found for email '{email}'.")
    userid = user["id"]

    training_ids = _training_course_ids()
    enrolled_by_id = {
        course["id"]: course for course in moodle_client.get_enrolled_courses(userid) if "id" in course
    }

    courses = []
    for course_id in sorted(training_ids & enrolled_by_id.keys()):
        completion_status = moodle_client.get_course_completion_status(course_id, userid)
        activities = moodle_client.get_activities_completion_status(course_id, userid).get("statuses") or []
        grades = moodle_client.get_grade_items(course_id, userid)

        courses.append(
            {
                "course_id": course_id,
                "course_name": enrolled_by_id[course_id].get("fullname", ""),
                "completion_percentage": _completion_percentage(completion_status),
                "activities": activities,
                "grades": grades,
            }
        )

    return {"moodle_userid": userid, "courses": courses}
