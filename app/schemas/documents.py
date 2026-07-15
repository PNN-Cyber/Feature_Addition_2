from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class SynopsisAgreementGenerateRequest(BaseModel):
    user_id: int = Field(..., description="The ID of the intern user.")
    programme_type: Optional[str] = Field(None, description="The type of the internship program.")
    internship_objectives: Optional[List[str]] = Field(None, description="Specific objectives for the internship.")
    faculty_id: Optional[int] = Field(None, description="The ID of the assigned faculty.")


class CompletionCertificateGenerateRequest(BaseModel):
    user_id: int = Field(..., description="The ID of the intern user.")


class BatchRosterGenerateRequest(BaseModel):
    batch_id: int = Field(..., description="The ID of the batch.")


class DocumentGenerateResponse(BaseModel):
    verification_code: str = Field(..., description="The unique verification code of the generated document.")
    document_type: str = Field(..., description="The type of the generated document.")
    corpus_file_id: Optional[str] = Field(None, description="The record ID returned by the Corpus API.")
    generated_at: str = Field(..., description="ISO 8601 timestamp when the document was generated.")
