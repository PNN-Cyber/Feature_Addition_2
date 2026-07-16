"""Lazy sync of Corpus institution metadata into the local institutions cache."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.models import Institution

logger = logging.getLogger(__name__)


def sync_institution(session: Session, institution_id: str, *, corpus_token: str | None = None) -> Institution | None:
    """Fetch-and-cache an institution's details from Corpus on first sight.

    No-op if the institution is already cached locally, or if no Corpus token
    is available to call Corpus with. Best-effort: any failure talking to
    Corpus is logged and swallowed so it never blocks login.
    """
    existing = session.get(Institution, institution_id)
    if existing is not None:
        return existing

    if not corpus_token:
        return None

    try:
        client = CorpusClient()
        client.token = corpus_token
        data = client.get_institution(institution_id)
    except Exception:
        logger.warning("Failed to sync institution %s from Corpus", institution_id, exc_info=True)
        return None

    if not data:
        return None

    institution = Institution(
        id=institution_id,
        university_name=str(data.get("university_name") or "").strip(),
        college_name=str(data.get("college_name") or "").strip(),
        academic_stream=data.get("academic_stream") or None,
        district=data.get("district") or None,
        address=data.get("address") or None,
        code=data.get("code") if isinstance(data.get("code"), int) else None,
        college_type=data.get("college_type") or None,
        management_type=data.get("management_type") or None,
        medium=data.get("medium") or None,
        synced_at=datetime.now(timezone.utc),
    )
    session.add(institution)
    session.flush()
    return institution
