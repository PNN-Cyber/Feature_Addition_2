from pydantic import BaseModel, Field


class SkillCreatePayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    proficiency: str | None = Field(default=None, max_length=20)


class SkillRecord(BaseModel):
    id: int
    user_id: int
    name: str
    proficiency: str | None = None

    model_config = {"from_attributes": True}
