import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Asia/Kolkata")


def parse_gitlab_datetime(timestamp: str):
    if not timestamp:
        return None

    try:
        normalized = timestamp.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        return dt.astimezone(LOCAL_TZ)

    except Exception:
        return None


def split_projects(projects: list, user_info: dict) -> tuple[list, list]:
    """Split projects into personal and contributed."""
    user_id = user_info.get("id", 0)
    personal = []
    contributed = []

    for p in projects or []:
        if p.get("owner", {}).get("id") == user_id:
            personal.append(p)
        else:
            contributed.append(p)

    return personal, contributed


_MORN_START_ENV = os.getenv("MORNING_START", "09:00")
_MORN_END_ENV = os.getenv("MORNING_END", "12:30")
_AFT_START_ENV = os.getenv("AFTERNOON_START", "14:00")
_AFT_END_ENV = os.getenv("AFTERNOON_END", "17:00")

try:
    _MORN_START = datetime.strptime(_MORN_START_ENV, "%H:%M").time()
    _MORN_END = datetime.strptime(_MORN_END_ENV, "%H:%M").time()
    _AFT_START = datetime.strptime(_AFT_START_ENV, "%H:%M").time()
    _AFT_END = datetime.strptime(_AFT_END_ENV, "%H:%M").time()
except Exception:
    _MORN_START = datetime.strptime("09:00", "%H:%M").time()
    _MORN_END = datetime.strptime("12:30", "%H:%M").time()
    _AFT_START = datetime.strptime("14:00", "%H:%M").time()
    _AFT_END = datetime.strptime("17:00", "%H:%M").time()

def classify_time_slot(timestamp: str):
    """
    Classify a timestamp string into Morning, Afternoon, or Other based on configurable windows.
    """
    dt = parse_gitlab_datetime(timestamp)
    if not dt:
        return None

    t = dt.time()
    
    if _MORN_START <= t <= _MORN_END:
        return "Morning"
        
    if _AFT_START <= t <= _AFT_END:
        return "Afternoon"
        
    return "Other"


def format_date_time(timestamp: str):
    """
    Return formatted (date, time) in IST.
    """
    dt = parse_gitlab_datetime(timestamp)
    if not dt:
        return "-", "-"

    return dt.date().isoformat(), dt.strftime("%I:%M %p")


# ---------------- DATA PROCESSING ----------------


def process_commits(commits: list):
    """
    Process commit list into structured rows.
    """
    processed = []

    for commit in commits or []:
        created_at = commit.get("created_at") or commit.get("committed_date")

        slot = classify_time_slot(created_at)
        if slot is None:
            continue

        date_str, time_str = format_date_time(created_at)

        message = commit.get("title") or commit.get("message") or ""
        message = message.split("\n")[0]

        processed.append(
            {
                "project_type": commit.get("project_scope", "-"),
                "project": commit.get("project_name", "-"),
                "message": message,
                "date": date_str,
                "time": time_str,
                "slot": slot,
            }
        )

    return processed


def process_groups(groups: list):
    """
    Process group list into structured rows.
    """
    rows = []

    for group in groups or []:
        rows.append(
            {
                "name": group.get("name", "-"),
                "path": group.get("full_path") or group.get("path", "-"),
                "visibility": group.get("visibility", "-"),
                "web_url": group.get("web_url", "-"),
            }
        )

    return rows
