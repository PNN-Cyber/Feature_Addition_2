from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class SkillBase(BaseModel):
    name: str = Field(..., max_length=100)
    proficiency: Optional[str] = Field(None, max_length=20)


class SkillCreate(SkillBase):
    pass


class SkillResponse(SkillBase):
    id: int
    user_id: int

    model_config = ConfigDict(from_attributes=True)
