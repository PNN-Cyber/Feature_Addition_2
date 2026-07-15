from __future__ import annotations

# Trigger pipeline with active Docker daemon
import io
import logging
from typing import Union

import segno
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

# pyrefly: ignore [missing-import]
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError

# pyrefly: ignore [missing-import]
from internship_activity_tracker.infrastructure.models import User

logger = logging.getLogger(__name__)


def get_intern_qr_payload(user: User) -> str:
    """Retrieve the canonical stable identifier for the intern.

    We select `corpus_username` as the stable canonical identifier because:
    1. It is unique to the user's Corpus account.
    2. It is stable/immutable throughout the account's lifetime (unlike DB primary key `User.id`
       which can change if the database is reset or migrated, invalidating printed ID cards).
    3. It survives database seeds and CSV bulk imports (which key users by `corpus_username`).
    4. It is identification, not authentication: it is a public identifier like a gitlab_username
       and does not expose secrets, credentials, or transient session tokens.
    """
    if not user.corpus_username:
        raise ValueError("User does not have a valid corpus_username.")
    return user.corpus_username


def generate_intern_qr_code(user_or_identifier: Union[User, str]) -> bytes:
    """Generate a deterministic QR code in SVG format for the given user or identifier.

    The returned bytes contain the SVG XML content suitable for direct web response
    using 'image/svg+xml' media type or rendering in an HTML page.

    Configuration guarantees:
    - Error correction is fixed to 'M' (Medium, 15% error recovery) for robust scanning.
    - Border (quiet zone) is fixed to 4 modules.
    - Scale is fixed to 4 for clean, high-resolution rendering.
    - No timestamps, session tokens, random seeds, or temporary URLs are embedded.
    """
    if isinstance(user_or_identifier, User):
        payload = get_intern_qr_payload(user_or_identifier)
    else:
        if not user_or_identifier or not isinstance(user_or_identifier, str):
            raise ValueError("Invalid identifier provided.")
        payload = user_or_identifier

    # Generate the QR code using segno
    qr = segno.make(payload, error="M")

    # Serialize to SVG bytes in memory
    buffer = io.BytesIO()
    qr.save(buffer, kind="svg", scale=4, border=4)
    return buffer.getvalue()


def get_user_qr_code(session: Session, actor: User, user_id: int) -> bytes:
    """Retrieve the QR code bytes of an intern by their user ID, checking permissions.

    Access Scoping Rules:
    - ADMIN: Can retrieve QR codes for any user.
    - MENTOR: Can retrieve QR codes only for interns within their assigned batches.
    - INTERN: Can retrieve their own QR code only.
    - OTHERS: Standard 403 Forbidden.
    """
    # Fetch target user from DB
    user = session.scalar(select(User).options(selectinload(User.batch)).where(User.id == user_id))
    if user is None:
        raise NotFoundError("User not found.")

    # Check permission
    if actor.role == "admin":
        pass
    elif actor.role == "mentor":
        allowed_batch_ids = {assignment.batch_id for assignment in actor.mentor_batches}
        if user.batch_id not in allowed_batch_ids:
            raise ForbiddenError("You do not have access to this user's QR code.")
    elif actor.role == "intern":
        if user.id != actor.id:
            raise ForbiddenError("You do not have access to this user's QR code.")
    else:
        raise ForbiddenError("Unauthorized role access.")

    return generate_intern_qr_code(user)
