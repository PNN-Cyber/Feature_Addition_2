from __future__ import annotations

import logging

import requests
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_corpus_token, get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.documents import (
    BatchRosterGenerateRequest,
    CompletionCertificateGenerateRequest,
    DocumentGenerateResponse,
    SynopsisAgreementGenerateRequest,
)
from internship_activity_tracker.application import document_service
from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.models import GeneratedDocument, User

router = APIRouter(tags=["Documents"])
logger = logging.getLogger(__name__)


def check_document_access(session: Session, user: User, target_user_id: int) -> None:
    """Helper to check if the current user has permission to generate/access document for target user."""
    if user.role in ("admin", "incharge"):
        return
    if user.id == target_user_id:
        return
    if user.role == "mentor":
        target_user = session.get(User, target_user_id)
        if target_user and target_user.batch_id:
            if can_access_batch(session, user, target_user.batch_id):
                return
    if user.role == "faculty":
        target_user = session.get(User, target_user_id)
        if target_user and target_user.batch_id and user.batch_id == target_user.batch_id:
            return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access documents for this user.",
    )


@router.post(
    "/synopsis-agreement/generate",
    response_model=DocumentGenerateResponse,
    summary="Generate Synopsis/Agreement",
    description="Generate the kickoff Synopsis/Agreement document for an intern.",
)
def generate_synopsis(
    payload: SynopsisAgreementGenerateRequest,
    db: Session = Depends(get_db),
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    check_document_access(db, current_user, payload.user_id)

    try:
        code = document_service.generate_synopsis_agreement(
            db,
            corpus_token,
            payload.user_id,
            programme_type=payload.programme_type,
            objectives=payload.internship_objectives,
            faculty_id=payload.faculty_id,
        )
        db.commit()

        # Query the newly created document details to return in response
        doc = db.scalar(select(GeneratedDocument).where(GeneratedDocument.verification_code == code))
        if not doc:
            raise HTTPException(status_code=500, detail="Generated document metadata not found after creation.")

        return DocumentGenerateResponse(
            verification_code=doc.verification_code,
            document_type=doc.document_type,
            corpus_file_id=doc.corpus_file_id,
            generated_at=doc.generated_at.isoformat(),
        )
    except AppError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to generate synopsis agreement")
        raise HTTPException(status_code=500, detail="An internal error occurred.") from exc


@router.post(
    "/completion-certificate/generate",
    response_model=DocumentGenerateResponse,
    summary="Generate Completion Certificate",
    description="Generate the Completion Certificate once all weekly and overall approvals are met.",
)
def generate_certificate(
    payload: CompletionCertificateGenerateRequest,
    db: Session = Depends(get_db),
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    check_document_access(db, current_user, payload.user_id)

    try:
        code = document_service.generate_completion_certificate(db, corpus_token, payload.user_id)
        db.commit()

        doc = db.scalar(select(GeneratedDocument).where(GeneratedDocument.verification_code == code))
        if not doc:
            raise HTTPException(status_code=500, detail="Generated certificate metadata not found after creation.")

        return DocumentGenerateResponse(
            verification_code=doc.verification_code,
            document_type=doc.document_type,
            corpus_file_id=doc.corpus_file_id,
            generated_at=doc.generated_at.isoformat(),
        )
    except AppError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to generate completion certificate")
        raise HTTPException(status_code=500, detail="An internal error occurred.") from exc


@router.post(
    "/batch-roster/generate",
    response_model=DocumentGenerateResponse,
    summary="Generate Batch Completion Roster",
    description="Generate the completion roster listing all overall-approved interns in the batch.",
)
def generate_roster(
    payload: BatchRosterGenerateRequest,
    db: Session = Depends(get_db),
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in ("admin", "mentor", "incharge"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admin, mentor, or incharge roles can generate batch rosters.",
        )

    if current_user.role == "mentor" and not can_access_batch(db, current_user, payload.batch_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this batch.",
        )

    try:
        code = document_service.generate_batch_roster(db, corpus_token, payload.batch_id)
        db.commit()

        doc = db.scalar(select(GeneratedDocument).where(GeneratedDocument.verification_code == code))
        if not doc:
            raise HTTPException(status_code=500, detail="Generated roster metadata not found after creation.")

        return DocumentGenerateResponse(
            verification_code=doc.verification_code,
            document_type=doc.document_type,
            corpus_file_id=doc.corpus_file_id,
            generated_at=doc.generated_at.isoformat(),
        )
    except AppError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to generate batch roster")
        raise HTTPException(status_code=500, detail="An internal error occurred.") from exc


@router.get(
    "/download/{verification_code}",
    summary="Download Document PDF",
    description="Downloads the generated document PDF using the verification code.",
)
def download_document(
    verification_code: str,
    db: Session = Depends(get_db),
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    doc = db.scalar(select(GeneratedDocument).where(GeneratedDocument.verification_code == verification_code))
    if not doc:
        raise HTTPException(status_code=404, detail="Document metadata not found.")

    # Check download permissions
    is_authorized = False
    if current_user.role in ("admin", "incharge"):
        is_authorized = True
    elif current_user.role == "intern":
        if doc.user_id == current_user.id:
            is_authorized = True
    elif current_user.role == "mentor":
        if doc.batch_id and can_access_batch(db, current_user, doc.batch_id):
            is_authorized = True
    elif current_user.role == "faculty":
        if doc.batch_id and current_user.batch_id == doc.batch_id:
            is_authorized = True

    if not is_authorized:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to download this document.",
        )

    if not doc.corpus_file_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Corpus record ID not associated with this document.",
        )

    # Resolve Corpus record download URL
    client = CorpusClient()
    client.token = corpus_token

    try:
        url = client.fetch_record_url(doc.corpus_file_id)
        if not url:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Record URL could not be resolved from Corpus API.",
            )

        response = requests.get(url, timeout=15)
        response.raise_for_status()

        return Response(
            content=response.content,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={doc.document_type}_{verification_code}.pdf"},
        )
    except requests.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to retrieve PDF from Corpus: {exc}",
        ) from exc
    except Exception as exc:
        logger.exception("An error occurred while downloading the document")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An internal error occurred.",
        ) from exc
