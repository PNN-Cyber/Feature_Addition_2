from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field

# ── Education ─────────────────────────────────────────────────────────────────


class EducationPayload(BaseModel):
    institution_name: str = Field(
        ..., description="Name of the institution.", json_schema_extra={"example": "ICFAI University"}
    )
    degree: Optional[str] = Field(default=None, json_schema_extra={"example": "B.Tech"})
    field_of_study: Optional[str] = Field(default=None, json_schema_extra={"example": "Computer Science"})
    start_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2021-06-01"})
    end_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2025-05-30"})
    grade: Optional[str] = Field(default=None, json_schema_extra={"example": "8.5 CGPA"})
    description: Optional[str] = Field(
        default=None, json_schema_extra={"example": "Relevant coursework in data structures and algorithms."}
    )


class EducationUpdatePayload(BaseModel):
    institution_name: Optional[str] = Field(default=None, json_schema_extra={"example": "ICFAI University"})
    degree: Optional[str] = Field(default=None, json_schema_extra={"example": "B.Tech"})
    field_of_study: Optional[str] = Field(default=None, json_schema_extra={"example": "Computer Science"})
    start_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2021-06-01"})
    end_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2025-05-30"})
    grade: Optional[str] = Field(default=None, json_schema_extra={"example": "8.5 CGPA"})
    description: Optional[str] = Field(
        default=None, json_schema_extra={"example": "Relevant coursework in data structures and algorithms."}
    )


class EducationRecord(BaseModel):
    id: int
    user_id: int
    institution_name: str
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    grade: Optional[str] = None
    description: Optional[str] = None


# ── Experience ────────────────────────────────────────────────────────────────


class ExperiencePayload(BaseModel):
    title: str = Field(..., description="Job title.", json_schema_extra={"example": "Software Engineer Intern"})
    organization: str = Field(..., description="Employer name.", json_schema_extra={"example": "Tech Corp"})
    employment_type: Optional[str] = Field(default=None, json_schema_extra={"example": "internship"})
    location: Optional[str] = Field(default=None, json_schema_extra={"example": "Hyderabad"})
    start_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2025-01-15"})
    end_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2025-06-15"})
    description: Optional[str] = Field(default=None, json_schema_extra={"example": "Worked on full-stack development."})


class ExperienceUpdatePayload(BaseModel):
    title: Optional[str] = Field(default=None, json_schema_extra={"example": "Software Engineer Intern"})
    organization: Optional[str] = Field(default=None, json_schema_extra={"example": "Tech Corp"})
    employment_type: Optional[str] = Field(default=None, json_schema_extra={"example": "internship"})
    location: Optional[str] = Field(default=None, json_schema_extra={"example": "Hyderabad"})
    start_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2025-01-15"})
    end_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2025-06-15"})
    description: Optional[str] = Field(default=None, json_schema_extra={"example": "Worked on full-stack development."})


class ExperienceRecord(BaseModel):
    id: int
    user_id: int
    title: str
    organization: str
    employment_type: Optional[str] = None
    location: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    description: Optional[str] = None


# ── Certification ─────────────────────────────────────────────────────────────


class CertificationPayload(BaseModel):
    name: str = Field(..., description="Certification name.", json_schema_extra={"example": "AWS Solutions Architect"})
    issuing_organization: str = Field(
        ..., description="Issuing body.", json_schema_extra={"example": "Amazon Web Services"}
    )
    issue_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2024-03-01"})
    expiration_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2027-03-01"})
    credential_id: Optional[str] = Field(default=None, json_schema_extra={"example": "AWS-12345"})
    credential_url: Optional[str] = Field(
        default=None, json_schema_extra={"example": "https://aws.amazon.com/verify/12345"}
    )


class CertificationUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, json_schema_extra={"example": "AWS Solutions Architect"})
    issuing_organization: Optional[str] = Field(default=None, json_schema_extra={"example": "Amazon Web Services"})
    issue_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2024-03-01"})
    expiration_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2027-03-01"})
    credential_id: Optional[str] = Field(default=None, json_schema_extra={"example": "AWS-12345"})
    credential_url: Optional[str] = Field(
        default=None, json_schema_extra={"example": "https://aws.amazon.com/verify/12345"}
    )


class CertificationRecord(BaseModel):
    id: int
    user_id: int
    name: str
    issuing_organization: str
    issue_date: Optional[date] = None
    expiration_date: Optional[date] = None
    credential_id: Optional[str] = None
    credential_url: Optional[str] = None


# ── ProfileProject ────────────────────────────────────────────────────────────


class ProfileProjectPayload(BaseModel):
    title: str = Field(..., description="Project title.", json_schema_extra={"example": "Internship Tracker"})
    description: Optional[str] = Field(
        default=None, json_schema_extra={"example": "A full-stack internship tracking app."}
    )
    tech_stack: Optional[list[str]] = Field(default=None, json_schema_extra={"example": ["Python", "FastAPI", "React"]})
    project_url: Optional[str] = Field(default=None, json_schema_extra={"example": "https://example.com/project"})
    repo_url: Optional[str] = Field(
        default=None, json_schema_extra={"example": "https://code.swecha.org/namespace/repo"}
    )
    gitlab_project_path: Optional[str] = Field(default=None, json_schema_extra={"example": "namespace/repo"})
    start_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2025-01-01"})
    end_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2025-03-01"})


class ProfileProjectUpdatePayload(BaseModel):
    title: Optional[str] = Field(default=None, json_schema_extra={"example": "Internship Tracker"})
    description: Optional[str] = Field(
        default=None, json_schema_extra={"example": "A full-stack internship tracking app."}
    )
    tech_stack: Optional[list[str]] = Field(default=None, json_schema_extra={"example": ["Python", "FastAPI", "React"]})
    project_url: Optional[str] = Field(default=None, json_schema_extra={"example": "https://example.com/project"})
    repo_url: Optional[str] = Field(
        default=None, json_schema_extra={"example": "https://code.swecha.org/namespace/repo"}
    )
    gitlab_project_path: Optional[str] = Field(default=None, json_schema_extra={"example": "namespace/repo"})
    start_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2025-01-01"})
    end_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2025-03-01"})


class ProfileProjectRecord(BaseModel):
    id: int
    user_id: int
    title: str
    description: Optional[str] = None
    tech_stack: Optional[list[str]] = None
    project_url: Optional[str] = None
    repo_url: Optional[str] = None
    gitlab_project_path: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


# ── Volunteering ──────────────────────────────────────────────────────────────


class VolunteeringPayload(BaseModel):
    organization: str = Field(..., description="Organization name.", json_schema_extra={"example": "NGO Foundation"})
    role: Optional[str] = Field(default=None, json_schema_extra={"example": "Volunteer Teacher"})
    cause: Optional[str] = Field(default=None, json_schema_extra={"example": "Education"})
    start_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2024-06-01"})
    end_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2024-12-01"})
    description: Optional[str] = Field(
        default=None, json_schema_extra={"example": "Taught math to underprivileged students."}
    )


class VolunteeringUpdatePayload(BaseModel):
    organization: Optional[str] = Field(default=None, json_schema_extra={"example": "NGO Foundation"})
    role: Optional[str] = Field(default=None, json_schema_extra={"example": "Volunteer Teacher"})
    cause: Optional[str] = Field(default=None, json_schema_extra={"example": "Education"})
    start_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2024-06-01"})
    end_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2024-12-01"})
    description: Optional[str] = Field(
        default=None, json_schema_extra={"example": "Taught math to underprivileged students."}
    )


class VolunteeringRecord(BaseModel):
    id: int
    user_id: int
    organization: str
    role: Optional[str] = None
    cause: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    description: Optional[str] = None


# ── Skill ─────────────────────────────────────────────────────────────────────


class SkillPayload(BaseModel):
    name: str = Field(..., description="Skill name.", json_schema_extra={"example": "Python"})
    proficiency: Optional[str] = Field(
        default=None, description="beginner/intermediate/advanced", json_schema_extra={"example": "advanced"}
    )


class SkillUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, json_schema_extra={"example": "Python"})
    proficiency: Optional[str] = Field(
        default=None, description="beginner/intermediate/advanced", json_schema_extra={"example": "advanced"}
    )


class SkillRecord(BaseModel):
    id: int
    user_id: int
    name: str
    proficiency: Optional[str] = None


# ── Full Profile ──────────────────────────────────────────────────────────────


class FullProfileRecord(BaseModel):
    education: list[EducationRecord] = Field(default_factory=list)
    experience: list[ExperienceRecord] = Field(default_factory=list)
    certifications: list[CertificationRecord] = Field(default_factory=list)
    projects: list[ProfileProjectRecord] = Field(default_factory=list)
    volunteering: list[VolunteeringRecord] = Field(default_factory=list)
    skills: list[SkillRecord] = Field(default_factory=list)
