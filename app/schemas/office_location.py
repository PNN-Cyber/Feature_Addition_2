from typing import Optional

from pydantic import BaseModel, Field


class OfficeLocationPayload(BaseModel):
    name: str = Field(
        ...,
        max_length=150,
        description="Name of the office/work location.",
        json_schema_extra={"example": "Swecha HQ - Hyderabad"},
    )
    address: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Detailed address.",
        json_schema_extra={"example": "Gachibowli, Hyderabad"},
    )
    city: Optional[str] = Field(
        default=None,
        max_length=100,
        json_schema_extra={"example": "Hyderabad"},
    )
    state: Optional[str] = Field(
        default=None,
        max_length=100,
        json_schema_extra={"example": "Telangana"},
    )
    is_remote: bool = Field(
        default=False,
        description="Whether this represents a Work From Home / Remote location.",
        json_schema_extra={"example": False},
    )


class OfficeLocationUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, max_length=150, json_schema_extra={"example": "Swecha HQ - Hyderabad"})
    address: Optional[str] = Field(default=None, max_length=500, json_schema_extra={"example": "New Address"})
    city: Optional[str] = Field(default=None, max_length=100, json_schema_extra={"example": "Hyderabad"})
    state: Optional[str] = Field(default=None, max_length=100, json_schema_extra={"example": "Telangana"})
    is_remote: Optional[bool] = Field(default=None, json_schema_extra={"example": False})
    active: Optional[bool] = Field(default=None, json_schema_extra={"example": True})


class OfficeLocationRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    name: str = Field(..., json_schema_extra={"example": "Swecha HQ - Hyderabad"})
    address: str = Field(default="", json_schema_extra={"example": "Gachibowli, Hyderabad"})
    city: str = Field(default="", json_schema_extra={"example": "Hyderabad"})
    state: str = Field(default="", json_schema_extra={"example": "Telangana"})
    is_remote: bool = Field(default=False, json_schema_extra={"example": False})
    active: bool = Field(default=True, json_schema_extra={"example": True})


class OfficeLocationListResponse(BaseModel):
    locations: list[OfficeLocationRecord]
