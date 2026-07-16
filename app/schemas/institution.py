from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from internship_activity_tracker.infrastructure.institution_enums import (
    CollegeType,
    District,
    ManagementType,
    Medium,
    Mode,
)


class CourseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    course_name: str | None = None
    option_a_bucket: str | None = None
    option_b_bucket: str | None = None
    option_c_bucket: str | None = None
    option_d_bucket: str | None = None
    cbcs: bool | None = None
    revised_intake: int | None = None
    mode: Mode | None = None


class CourseCreate(BaseModel):
    course_name: str | None = None
    option_a_bucket: str | None = None
    option_b_bucket: str | None = None
    option_c_bucket: str | None = None
    option_d_bucket: str | None = None
    cbcs: bool | None = None
    revised_intake: int | None = None
    mode: Mode | None = None


class InstitutionRowRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    college_name: str
    university_name: str
    academic_stream: str | None = None
    medium: Medium | None = None
    district: District | None = None
    college_type: CollegeType | None = None
    courses: list[CourseRead] = Field(default_factory=list)


class InstitutionRead(InstitutionRowRead):
    address: str | None = None
    code: int | None = None
    management_type: ManagementType | None = None


class InstitutionCreate(BaseModel):
    university_name: str
    college_name: str
    academic_stream: str | None = None
    district: District | None = None
    address: str | None = None
    code: int | None = None
    college_type: CollegeType | None = None
    management_type: ManagementType | None = None
    medium: Medium | None = None
    course_name: str | None = None
    option_a_bucket: str | None = None
    option_b_bucket: str | None = None
    option_c_bucket: str | None = None
    option_d_bucket: str | None = None
    mode: Mode | None = None
    cbcs: bool | None = None
    revised_intake: int | None = None
    courses: list[CourseCreate] = Field(default_factory=list)


class InstitutionEnums(BaseModel):
    districts: list[str]
    college_types: list[str]
    management_types: list[str]
    mediums: list[str]
    modes: list[str]
    academic_streams: list[str]
