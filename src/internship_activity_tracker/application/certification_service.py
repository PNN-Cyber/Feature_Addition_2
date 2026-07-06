from __future__ import annotations

from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import certification_to_dict
from internship_activity_tracker.infrastructure.models import Certification, User


def _validate_credential_url(value: str | None) -> str | None:
    if value is not None and value.strip():
        parsed = urlparse(value.strip())
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ConflictError("credential_url must be a valid HTTP or HTTPS URL.")
        return value.strip()
    return None


def _get_certification(session: Session, cert_id: int) -> Certification:
    cert = session.get(Certification, cert_id)
    if cert is None:
        raise NotFoundError("Certification not found.")
    return cert


def list_certifications(session: Session, actor: User, user_id: int) -> list[dict]:
    if actor.role not in ("admin", "mentor") and actor.id != user_id:
        raise ForbiddenError("You do not have access to this user's certifications.")
    if actor.role == "mentor":
        target_user = session.get(User, user_id)
        if target_user is None:
            raise NotFoundError("User not found.")
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        if target_user.batch_id not in allowed:
            raise ForbiddenError("You do not have access to this user.")
    certs = session.scalars(
        select(Certification)
        .where(Certification.user_id == user_id)
        .order_by(Certification.issue_date.desc())
    ).all()
    return [certification_to_dict(c) for c in certs]


def create_certification(session: Session, actor: User, user_id: int, payload: dict) -> dict:
    if actor.id != user_id:
        raise ForbiddenError("You can only add certifications to your own profile.")
    cert = Certification(
        user_id=user_id,
        name=payload["name"],
        issuing_organization=payload["issuing_organization"],
        issue_date=payload.get("issue_date") or None,
        expiration_date=payload.get("expiration_date") or None,
        credential_id=payload.get("credential_id") or None,
        credential_url=_validate_credential_url(payload.get("credential_url")),
    )
    session.add(cert)
    session.flush()
    return certification_to_dict(cert)


def update_certification(session: Session, actor: User, cert_id: int, payload: dict) -> dict:
    cert = _get_certification(session, cert_id)
    if actor.id != cert.user_id:
        raise ForbiddenError("You can only update your own certifications.")
    if "name" in payload:
        cert.name = payload["name"]
    if "issuing_organization" in payload:
        cert.issuing_organization = payload["issuing_organization"]
    if "issue_date" in payload:
        cert.issue_date = payload.get("issue_date") or None
    if "expiration_date" in payload:
        cert.expiration_date = payload.get("expiration_date") or None
    if "credential_id" in payload:
        cert.credential_id = payload.get("credential_id") or None
    if "credential_url" in payload:
        cert.credential_url = _validate_credential_url(payload.get("credential_url"))
    session.flush()
    return certification_to_dict(cert)


def delete_certification(session: Session, actor: User, cert_id: int) -> None:
    cert = _get_certification(session, cert_id)
    if actor.id != cert.user_id:
        raise ForbiddenError("You can only delete your own certifications.")
    session.delete(cert)
