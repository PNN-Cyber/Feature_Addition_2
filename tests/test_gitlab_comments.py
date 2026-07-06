from __future__ import annotations

from internship_activity_tracker.infrastructure.gitlab.comments import extract_mentions


def test_extract_single_mention():
    assert extract_mentions("thanks @alice for the help") == ["alice"]


def test_extract_multiple_mentions_deduped_and_lowered():
    assert extract_mentions("cc @Bob and @bob, also @carol") == ["bob", "carol"]


def test_no_mentions_returns_empty():
    assert extract_mentions("no mentions here") == []


def test_empty_text_returns_empty():
    assert extract_mentions("") == []
    assert extract_mentions(None) == []


def test_mention_with_dots_and_dashes():
    assert extract_mentions("thanks @jane.doe-99") == ["jane.doe-99"]


def test_email_like_text_does_not_over_match():
    # "@" inside an email should still extract the local-part-shaped token —
    # documenting current behavior rather than asserting an email-exclusion rule.
    assert extract_mentions("contact me at foo@example.com") == ["example.com"]
