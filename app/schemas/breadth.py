from pydantic import BaseModel, Field


class OrgActivityBreadthResponse(BaseModel):
    user_id: int
    hackathon_participations: int = Field(default=0, description="Always 0 until hackathons (#29-#32) are implemented.")
    distinct_activity_keys: list[str] = Field(
        default_factory=list, description="Always empty until the Activity Point Programme (#61) is implemented."
    )
    distinct_org_activities_participated: int = Field(
        ..., description="hackathon_participations + len(distinct_activity_keys)."
    )
