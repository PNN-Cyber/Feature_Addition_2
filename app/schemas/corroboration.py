from typing import Optional

from pydantic import BaseModel, Field


class CorroborationFlagRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    corpus_username: str = Field(default="", json_schema_extra={"example": "alice123"})
    user_name: str = Field(default="", json_schema_extra={"example": "Alice"})
    check_type: str = Field(..., json_schema_extra={"example": "unfiled_blocker"})
    flagged_date: str = Field(..., json_schema_extra={"example": "2026-07-01"})
    related_parameter_key: Optional[str] = Field(default=None, json_schema_extra={"example": "shows_initiative"})
    description: str = Field(
        ...,
        json_schema_extra={
            "example": (
                'Recurring blocker "db access" mentioned in standups on 3 separate days '
                "between 2026-06-20 and 2026-07-01, with no matching GitLab issue filed."
            )
        },
    )
    resolved: bool = Field(default=False, json_schema_extra={"example": False})
    resolution_note: Optional[str] = Field(
        default=None, json_schema_extra={"example": "Discussed in 1:1, filed as #204."}
    )
    created_at: str = Field(..., json_schema_extra={"example": "2026-07-01T12:00:00+00:00"})


class CorroborationFlagListResponse(BaseModel):
    flags: list[CorroborationFlagRecord] = Field(default_factory=list)


class DismissCorroborationFlagPayload(BaseModel):
    resolution_note: Optional[str] = Field(
        default=None,
        description="Optional note explaining why the flag was dismissed.",
        json_schema_extra={"example": "False positive — intern filed #204 the same day."},
    )


class RunUnfiledBlockerCheckResponse(BaseModel):
    flags: list[CorroborationFlagRecord] = Field(default_factory=list)
