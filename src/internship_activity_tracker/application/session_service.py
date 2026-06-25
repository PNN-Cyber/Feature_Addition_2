from __future__ import annotations

from internship_activity_tracker.application.serializers import user_to_dict


def _is_profile_complete(user: dict) -> bool:
    required = ["gitlab_username", "global_username", "global_email", "date_of_joining"]
    return all(bool((user.get(field) or "").strip()) for field in required)


def get_session_state(current_user, *, gitlab_connected: bool) -> dict:
    user = user_to_dict(current_user)
    return {
        "authenticated": True,
        "gitlab_connected": gitlab_connected,
        "needs_profile_setup": not _is_profile_complete(user),
        "needs_batch_selection": user.get("batch_id") is None,
        "user": user,
    }
