from unittest.mock import MagicMock
from sqlalchemy.orm import Session

from typing import Any, cast

from internship_activity_tracker.application.standup_service import (
    _align_selected_date_analytics_total,
    _build_full_submission_index,
    _build_slot_results,
    _count_completed_slots,
    _load_cached_user_audios,
    _serialize_intern_analytics_row,
)
from internship_activity_tracker.infrastructure.models import User


def _audio(audio_id: str, uploaded_at: str) -> dict[str, Any]:
    return {
        "id": audio_id,
        "uploaded_at": uploaded_at,
        "category": "Stand-Up",
        "tag": "Internship",
        "labels": ["Stand-Up", "Internship"],
        "audio_url": f"https://example.com/{audio_id}.mp3",
    }


def test_selected_date_analytics_total_matches_daily_slot_count() -> None:
    user = User(name="Test User", corpus_username="test_user", role="intern")
    audios_by_intern_by_date = {
        "test_user": {
            "2026-06-26": [
                _audio("a1", "2026-06-26T08:30:00+05:30"),
                _audio("a2", "2026-06-26T12:15:00+05:30"),
            ]
        }
    }

    row, daily_totals = _serialize_intern_analytics_row(
        user,
        ["2026-06-26"],
        audios_by_intern_by_date,
    )

    _, aligned_totals = _align_selected_date_analytics_total(
        user,
        "2026-06-26",
        row,
        daily_totals,
        audios_by_intern_by_date,
        {"test_user": {"fetch_status": "ok", "fetch_error": None}},
    )

    assert aligned_totals["2026-06-26"] == 2


def test_selected_date_analytics_total_is_corrected_when_mismatched() -> None:
    user = User(name="Test User", corpus_username="test_user", role="intern")
    audios_by_intern_by_date = {
        "test_user": {
            "2026-06-26": [
                _audio("a1", "2026-06-26T08:30:00+05:30"),
            ]
        }
    }
    row = {
        "intern_id": "test_user",
        "intern_name": "Test User",
        "batch_id": None,
        "batch_name": "",
        "good_count": 0,
        "delayed_count": 0,
        "missing_count": 4,
        "upload_count": 0,
        "score": 0,
        "daily_totals": {"2026-06-26": 0},
    }
    daily_totals = {"2026-06-26": 0}

    _, aligned_totals = _align_selected_date_analytics_total(
        user,
        "2026-06-26",
        row,
        daily_totals,
        audios_by_intern_by_date,
        {"test_user": {"fetch_status": "ok", "fetch_error": None}},
    )

    assert aligned_totals["2026-06-26"] == 1


def test_slot_results_use_new_visible_windows() -> None:
    slot_statuses = _build_slot_results([], "2026-06-26")

    assert [slot["window_label"] for slot in slot_statuses] == [
        "08:00-08:30",
        "12:00-12:30",
        "14:00-14:30",
        "16:30-17:00",
    ]


def test_slot_results_ignore_uploads_before_acceptance_window() -> None:
    slot_statuses = _build_slot_results(
        [_audio("a1", "2026-06-26T07:59:59+05:30")],
        "2026-06-26",
    )

    assert _count_completed_slots(slot_statuses) == 0
    assert all(slot["status"] == "MISSING" for slot in slot_statuses)


def test_slot_results_treat_exact_slot_end_as_good() -> None:
    slot_statuses = _build_slot_results(
        [_audio("a1", "2026-06-26T08:30:00+05:30")],
        "2026-06-26",
    )

    assert slot_statuses[0]["status"] == "GOOD"
    assert _count_completed_slots(slot_statuses) == 1


def test_slot_results_assign_late_upload_to_previous_unfilled_slot() -> None:
    slot_statuses = _build_slot_results(
        [_audio("a1", "2026-06-26T11:00:00+05:30")],
        "2026-06-26",
    )

    assert slot_statuses[0]["status"] == "DELAYED"
    assert _count_completed_slots(slot_statuses) == 1


def test_slot_results_allow_delayed_s4_until_1730_inclusive() -> None:
    slot_statuses = _build_slot_results(
        [_audio("a1", "2026-06-26T17:30:00+05:30")],
        "2026-06-26",
    )

    assert slot_statuses[3]["status"] == "DELAYED"
    assert _count_completed_slots(slot_statuses) == 1


def test_slot_results_ignore_uploads_after_acceptance_window() -> None:
    slot_statuses = _build_slot_results(
        [_audio("a1", "2026-06-26T17:30:01+05:30")],
        "2026-06-26",
    )

    assert _count_completed_slots(slot_statuses) == 0
    assert all(slot["status"] == "MISSING" for slot in slot_statuses)


def _tagged_audio(
    audio_id: str,
    uploaded_at: str,
    tagged_usernames: list[str],
) -> dict[str, Any]:
    return {
        "id": audio_id,
        "uploaded_at": uploaded_at,
        "category": "Stand-Up",
        "tag": "Internship",
        "labels": ["Stand-Up", "Internship"],
        "audio_url": f"https://example.com/{audio_id}.mp3",
        "tagged_usernames": tagged_usernames,
    }


def test_build_full_submission_index_deduplicates_tagged_records() -> None:
    """When the same record appears under multiple uploaders (corpus API change),
    each user should be counted only once per record."""

    alice = User(corpus_username="alice", name="Alice", role="intern")
    bob = User(corpus_username="bob", name="Bob", role="intern")

    cached_audios_by_user = {
        "alice": [
            _tagged_audio("rec-1", "2026-06-26T10:00:00+05:30", ["bob"]),
        ],
        "bob": [
            _tagged_audio("rec-1", "2026-06-26T10:00:00+05:30", ["bob"]),
        ],
    }

    counts, _ = _build_full_submission_index(
        cast("list[User]", [alice, bob]),
        cached_audios_by_user,
        standup_aliases={"standup"},
        internship_aliases={"internship"},
    )

    assert counts["alice"]["2026-06-26"] == 1
    assert counts["bob"]["2026-06-26"] == 1


def test_build_full_submission_index_multiple_distinct_records() -> None:
    """Distinct records on the same date still count normally for all users."""

    alice = User(corpus_username="alice", name="Alice", role="intern")
    bob = User(corpus_username="bob", name="Bob", role="intern")

    cached_audios_by_user = {
        "alice": [
            _tagged_audio("rec-1", "2026-06-26T10:00:00+05:30", ["bob"]),
            _tagged_audio("rec-2", "2026-06-26T14:00:00+05:30", ["bob"]),
        ],
        "bob": [
            _tagged_audio("rec-1", "2026-06-26T10:00:00+05:30", ["bob"]),
        ],
    }

    counts, _ = _build_full_submission_index(
        cast("list[User]", [alice, bob]),
        cached_audios_by_user,
        standup_aliases={"standup"},
        internship_aliases={"internship"},
    )

    assert counts["alice"]["2026-06-26"] == 2
    assert counts["bob"]["2026-06-26"] == 2


def test_load_cached_user_audios_force_refresh_replaces_stale_cache(monkeypatch) -> None:
    actor = User(id=1, name="Alice", corpus_username="alice", role="intern")
    stale = _audio("old", "2026-06-26T08:10:00+05:30")
    fresh = _audio("new", "2026-06-26T12:10:00+05:30")
    snapshot = {
        "scope_signature": "1|intern|||alice",
        "audios_by_user": {"alice": [stale]},
        "audio_fetch_meta_by_user": {},
    }

    def fake_fetch(corpus_token: str, corpus_username: str, *, bypass_cache: bool = False):
        assert corpus_token == "token"
        assert corpus_username == "alice"
        assert bypass_cache is True
        return [fresh], None

    monkeypatch.setattr(
        "internship_activity_tracker.application.standup_service._fetch_normalized_user_audios_result",
        fake_fetch,
    )

    session = MagicMock(spec=Session)

    audios_by_user, _, stats = _load_cached_user_audios(
        session,
        actor,
        "token",
        [actor],
        scope_users=[actor],
        snapshot=snapshot,
        force_refresh=True,
    )

    assert audios_by_user["alice"] == [fresh]
    assert snapshot["audios_by_user"]["alice"] == [fresh]
    assert stats["fetched_count"] == 1
    assert stats["reused_count"] == 0
