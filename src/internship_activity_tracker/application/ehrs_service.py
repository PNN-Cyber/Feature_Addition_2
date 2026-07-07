from __future__ import annotations

from typing import Any

from internship_activity_tracker.infrastructure.ehrs.client import EHRSClient


def get_volunteer_participation(client: EHRSClient) -> dict[str, Any]:
    """Fetch volunteer profile, badges, and camp participation history from EHRS.

    Ensures only volunteer metadata, badges, and camp logs are fetched, avoiding
    any clinical or patient data.
    """
    profile = client.get_volunteer_profile()
    camps = client.get_volunteer_camps()

    badges = profile.get("badges", [])
    parsed_badges = []
    for badge in badges:
        if isinstance(badge, dict):
            parsed_badges.append(
                {
                    "name": badge.get("name") or "",
                    "description": badge.get("description") or "",
                    "issued_at": badge.get("issued_at") or "",
                }
            )

    parsed_camps = []
    for camp in camps:
        if isinstance(camp, dict):
            parsed_camps.append(
                {
                    "camp_id": camp.get("camp_id") or 0,
                    "camp_name": camp.get("camp_name") or "",
                    "camp_date": camp.get("camp_date") or "",
                    "camp_location": camp.get("camp_location") or "",
                    "role": camp.get("role") or "",
                    "login_time": camp.get("login_time") or None,
                    "logout_time": camp.get("logout_time") or None,
                    "attendance_status": camp.get("attendance_status") or "",
                    "signup_status": camp.get("signup_status") or "",
                }
            )

    return {
        "volunteer_name": profile.get("name") or "",
        "volunteer_email": profile.get("email") or "",
        "volunteer_phone": profile.get("phone_number") or "",
        "badges": parsed_badges,
        "camps": parsed_camps,
    }
