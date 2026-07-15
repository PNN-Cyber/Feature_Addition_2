from typing import Any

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


class CodeBreadthResponse(BaseModel):
    user_id: int
    distinct_projects_contributed_to: int
    projects: list[dict[str, Any]] = Field(default_factory=list)


class CorpusBreadthResponse(BaseModel):
    user_id: int
    distinct_corpus_content_categories: int
    categories: list[str] = Field(default_factory=list)


class LearningBreadthResponse(BaseModel):
    user_id: int
    distinct_courses_beyond_required: int
    courses: list[dict[str, Any]] = Field(default_factory=list)


class CombinedBreadthResponse(BaseModel):
    user_id: int
    code_breadth: int
    corpus_breadth: int
    learning_breadth: int
    org_activity_breadth: int
    contribution_breadth_score: int
