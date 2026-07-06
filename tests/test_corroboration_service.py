from datetime import date

from internship_activity_tracker.application.corroboration_service import (
    DEFAULT_BLOCKER_MIN_OCCURRENCES,
    extract_blocker_mentions,
    find_unfiled_blockers,
)


def _standup(day: str, title: str = "", description: str = "") -> dict:
    return {
        "uploaded_at": f"{day}T08:15:00+05:30",
        "title": title,
        "description": description,
    }


def _issue(title: str = "", description: str = "", created_at: str = "2026-06-15T00:00:00Z") -> dict:
    return {"title": title, "description": description, "created_at": created_at}


def test_extract_blocker_mentions_matches_known_indicator_phrases() -> None:
    mentions = extract_blocker_mentions("Still blocked on database access from infra team, no progress today.")
    # Signature drops stopwords ("from") for matching purposes; display text keeps the raw phrase.
    assert mentions == [("database access infra team", "database access from infra team")]


def test_extract_blocker_mentions_deduplicates_same_signature_within_entry() -> None:
    text = "Blocked on VPN access. Still blocked on VPN access, waiting for IT."
    mentions = extract_blocker_mentions(text)
    signatures = [m[0] for m in mentions]
    assert signatures.count("vpn access") == 1


def test_extract_blocker_mentions_returns_empty_for_plain_status_update() -> None:
    assert extract_blocker_mentions("Finished the login page and wrote unit tests today.") == []


def test_find_unfiled_blockers_flags_recurring_phrase_with_no_matching_issue() -> None:
    standup_entries = [
        _standup("2026-06-20", title="Blocked on VPN access again"),
        _standup("2026-06-22", title="Still blocked on VPN access"),
        _standup("2026-06-24", title="Blocked on VPN access, still no update"),
    ]

    flags = find_unfiled_blockers(standup_entries, issues=[], as_of=date(2026, 6, 24))

    assert len(flags) == 1
    assert flags[0]["flagged_date"] == date(2026, 6, 24)
    assert "vpn access" in flags[0]["description"].lower()
    assert "3 separate days" in flags[0]["description"]


def test_find_unfiled_blockers_ignores_phrase_below_min_occurrence_threshold() -> None:
    standup_entries = [
        _standup("2026-06-20", title="Blocked on VPN access"),
        _standup("2026-06-22", title="Blocked on VPN access again"),
    ]
    assert DEFAULT_BLOCKER_MIN_OCCURRENCES >= 3

    flags = find_unfiled_blockers(standup_entries, issues=[], as_of=date(2026, 6, 24))

    assert flags == []


def test_find_unfiled_blockers_suppresses_flag_when_matching_issue_exists() -> None:
    standup_entries = [
        _standup("2026-06-20", title="Blocked on VPN access"),
        _standup("2026-06-22", title="Blocked on VPN access again"),
        _standup("2026-06-24", title="Still blocked on VPN access"),
    ]
    issues = [_issue(title="Requesting VPN access for remote debugging")]

    flags = find_unfiled_blockers(standup_entries, issues, as_of=date(2026, 6, 24))

    assert flags == []


def test_find_unfiled_blockers_ignores_mentions_outside_window() -> None:
    old_entry = _standup("2026-05-01", title="Blocked on VPN access")
    recent_entries = [
        _standup("2026-06-20", title="Blocked on VPN access"),
        _standup("2026-06-22", title="Blocked on VPN access again"),
    ]

    flags = find_unfiled_blockers([old_entry, *recent_entries], issues=[], as_of=date(2026, 6, 24), window_days=14)

    # Only 2 occurrences fall inside the 14-day window — below the default threshold.
    assert flags == []


def test_find_unfiled_blockers_treats_distinct_obstacles_separately() -> None:
    standup_entries = [
        _standup("2026-06-20", title="Blocked on VPN access"),
        _standup("2026-06-21", title="Blocked on VPN access"),
        _standup("2026-06-22", title="Blocked on VPN access"),
        _standup("2026-06-20", description="Waiting on design approval from mentor"),
        _standup("2026-06-21", description="Still waiting on design approval"),
    ]

    flags = find_unfiled_blockers(standup_entries, issues=[], as_of=date(2026, 6, 22))

    assert len(flags) == 1
    assert "vpn access" in flags[0]["description"].lower()
