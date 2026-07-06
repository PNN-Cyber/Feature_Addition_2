from typing import Optional

from pydantic import BaseModel, Field


class CertificationPayload(BaseModel):
    name: str = Field(..., description="Certification title.", json_schema_extra={"example": "AWS Solutions Architect"})
    issuing_organization: str = Field(
        ...,
        description="Organization that issued the certification.",
        json_schema_extra={"example": "Amazon Web Services"},
    )
    issue_date: Optional[str] = Field(
        default=None,
        description="Date the certification was issued (YYYY-MM-DD).",
        json_schema_extra={"example": "2025-06-01"},
    )
    expiration_date: Optional[str] = Field(
        default=None,
        description="Date the certification expires (YYYY-MM-DD).",
        json_schema_extra={"example": "2028-06-01"},
    )
    credential_id: Optional[str] = Field(
        default=None, description="External credential identifier.", json_schema_extra={"example": "AWS-CERT-12345"}
    )
    credential_url: Optional[str] = Field(
        default=None,
        description="URL to verify the credential (must be a valid HTTP or HTTPS URL).",
        json_schema_extra={"example": "https://credential.example.com/verify/123"},
    )


class CertificationUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, json_schema_extra={"example": "AWS Solutions Architect - Associate"})
    issuing_organization: Optional[str] = Field(default=None, json_schema_extra={"example": "Amazon Web Services"})
    issue_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-06-01"})
    expiration_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2028-06-01"})
    credential_id: Optional[str] = Field(default=None, json_schema_extra={"example": "AWS-CERT-12345"})
    credential_url: Optional[str] = Field(
        default=None, json_schema_extra={"example": "https://credential.example.com/verify/123"}
    )


class CertificationRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 42})
    name: str = Field(..., json_schema_extra={"example": "AWS Solutions Architect"})
    issuing_organization: str = Field(..., json_schema_extra={"example": "Amazon Web Services"})
    issue_date: str = Field(default="", json_schema_extra={"example": "2025-06-01"})
    expiration_date: str = Field(default="", json_schema_extra={"example": "2028-06-01"})
    credential_id: str = Field(default="", json_schema_extra={"example": "AWS-CERT-12345"})
    credential_url: str = Field(default="", json_schema_extra={"example": "https://credential.example.com/verify/123"})


class CertificationListResponse(BaseModel):
    certifications: list[CertificationRecord] = Field(default_factory=list)
