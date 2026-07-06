"""
Format 7 Post-Internship Feedback — statement keys and allowed enum values.

Keys are stable identifiers used in the database and API.
Display text is rendered on the frontend.
"""

from __future__ import annotations

# ── Likert statement keys and their display text ──────────────────────────────

FEEDBACK_STATEMENTS: dict[str, str] = {
    "career_field": "This internship confirmed my career field selection.",
    "classroom_theory": "This internship helped connect classroom theory to real-world applications.",
    "decision_making": "This internship improved my decision-making skills.",
    "work_world": "This internship gave me a better understanding of the work world.",
    "communication": "This internship improved my communication skills.",
    "leadership": "This internship provided me with leadership opportunities.",
    "confidence": "This internship increased my confidence in my professional abilities.",
    "interpersonal": "This internship improved my interpersonal skills.",
    "responsibility": "This internship gave me a greater sense of responsibility.",
    "self_discovery": "This internship helped me in self-discovery.",
    "new_interests": "This internship helped me discover new areas of interest.",
    "career_goals": "This internship helped clarify my career goals.",
    "future_contacts": "This internship provided valuable contacts for future opportunities.",
    "ethical_implications": "This internship helped me understand ethical implications in my field.",
}

# Ordered list of statement keys — order must be stable for UI consistency
FEEDBACK_STATEMENT_KEYS: list[str] = list(FEEDBACK_STATEMENTS.keys())

# ── Allowed enum values ────────────────────────────────────────────────────────

CAREER_RELEVANCE_VALUES: frozenset[str] = frozenset({"large_degree", "slight_degree", "not_at_all"})

OVERALL_RATING_VALUES: frozenset[str] = frozenset({"satisfactory", "good", "excellent"})

LIKERT_RATING_VALUES: frozenset[str] = frozenset(
    {"strongly_agree", "agree", "no_opinion", "disagree", "strongly_disagree"}
)
