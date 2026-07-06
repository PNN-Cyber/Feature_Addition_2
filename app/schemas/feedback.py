"""
Pydantic schemas for the Post-Internship Feedback Form (Format 7) API.

Request models:  FeedbackRatingItem, FeedbackSubmitPayload
Response models: FeedbackRatingRecord, FeedbackResponse, FeedbackStatusResponse
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from internship_activity_tracker.application.feedback_constants import (
    CAREER_RELEVANCE_VALUES,
    FEEDBACK_STATEMENT_KEYS,
    LIKERT_RATING_VALUES,
    OVERALL_RATING_VALUES,
)

# ── Type aliases for Literal enums ─────────────────────────────────────────────

CareerRelevanceLiteral = Literal["large_degree", "slight_degree", "not_at_all"]
OverallRatingLiteral = Literal["satisfactory", "good", "excellent"]
LikertRatingLiteral = Literal["strongly_agree", "agree", "no_opinion", "disagree", "strongly_disagree"]


# ── Request schemas ────────────────────────────────────────────────────────────


class FeedbackRatingItem(BaseModel):
    """A single Likert-scale rating for one Format 7 statement."""

    statement_key: str = Field(
        ...,
        description=(
            f"One of the {len(FEEDBACK_STATEMENT_KEYS)} stable statement keys: "
            f"{FEEDBACK_STATEMENT_KEYS}"
        ),
        json_schema_extra={"example": "career_field"},
    )
    rating: LikertRatingLiteral = Field(
        ...,
        description=f"Likert rating. One of: {sorted(LIKERT_RATING_VALUES)}",
        json_schema_extra={"example": "agree"},
    )


class FeedbackSubmitPayload(BaseModel):
    """
    Request body for submitting the post-internship feedback form (Format 7).

    All 14 Likert-scale statement ratings are required.
    ``career_relevance`` and ``overall_rating`` are required categorical fields.
    The free-text reflection fields are optional.
    """

    career_relevance: CareerRelevanceLiteral = Field(
        ...,
        description=f"Degree to which the internship was career-relevant. One of: {sorted(CAREER_RELEVANCE_VALUES)}",
        json_schema_extra={"example": "large_degree"},
    )
    overall_rating: OverallRatingLiteral = Field(
        ...,
        description=f"Overall internship rating. One of: {sorted(OVERALL_RATING_VALUES)}",
        json_schema_extra={"example": "good"},
    )
    work_description: Optional[str] = Field(
        default=None,
        description="A brief description of the work the intern performed.",
        json_schema_extra={"example": "I worked on the backend API for the activity tracker."},
    )
    most_significant_accomplishment: Optional[str] = Field(
        default=None,
        description="The most significant accomplishment during the internship.",
        json_schema_extra={"example": "Implemented the full feedback module end-to-end."},
    )
    dislikes: Optional[str] = Field(
        default=None,
        description="Aspects of the internship the intern did not like.",
        json_schema_extra={"example": "The onboarding documentation was sparse."},
    )
    suggestions: Optional[str] = Field(
        default=None,
        description="Suggestions for improving the internship program.",
        json_schema_extra={"example": "Add weekly 1-on-1 sessions with mentors."},
    )
    ratings: list[FeedbackRatingItem] = Field(
        ...,
        description=(
            f"Exactly {len(FEEDBACK_STATEMENT_KEYS)} Likert-scale ratings, "
            "one per Format 7 statement. Each statement_key must appear exactly once."
        ),
        json_schema_extra={
            "example": [
                {"statement_key": "career_field", "rating": "agree"},
                {"statement_key": "classroom_theory", "rating": "strongly_agree"},
            ]
        },
    )

    @model_validator(mode="after")
    def validate_ratings_count(self) -> "FeedbackSubmitPayload":
        """Surface a human-readable error when rating count is obviously wrong."""
        if len(self.ratings) != len(FEEDBACK_STATEMENT_KEYS):
            raise ValueError(
                f"Expected exactly {len(FEEDBACK_STATEMENT_KEYS)} ratings "
                f"(one per Format 7 statement), got {len(self.ratings)}."
            )
        return self


# ── Response schemas ───────────────────────────────────────────────────────────


class FeedbackRatingRecord(BaseModel):
    """A single rating as returned in feedback responses."""

    statement_key: str = Field(..., json_schema_extra={"example": "career_field"})
    rating: str = Field(..., json_schema_extra={"example": "agree"})


class FeedbackResponse(BaseModel):
    """Full feedback record returned by GET endpoints."""

    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    career_relevance: str = Field(default="", json_schema_extra={"example": "large_degree"})
    overall_rating: str = Field(default="", json_schema_extra={"example": "good"})
    work_description: str = Field(default="", json_schema_extra={"example": "Worked on backend APIs."})
    most_significant_accomplishment: str = Field(
        default="", json_schema_extra={"example": "Implemented feedback module."}
    )
    dislikes: str = Field(default="", json_schema_extra={"example": "Sparse documentation."})
    suggestions: str = Field(default="", json_schema_extra={"example": "Add weekly 1-on-1s."})
    submitted_at: str = Field(..., json_schema_extra={"example": "2026-07-06T10:30:00+00:00"})
    ratings: list[FeedbackRatingRecord] = Field(default_factory=list)


class FeedbackStatusResponse(BaseModel):
    """Lightweight status used in dashboard cards."""

    submitted: bool = Field(..., json_schema_extra={"example": True})
    submitted_at: Optional[str] = Field(
        default=None, json_schema_extra={"example": "2026-07-06T10:30:00+00:00"}
    )
