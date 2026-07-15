import base64
import io
import json
import logging
import uuid
from pathlib import Path

import qrcode
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.application.user_service import _get_user
from internship_activity_tracker.infrastructure.gitlab.users import get_user_by_username
from internship_activity_tracker.infrastructure.models import User

logger = logging.getLogger(__name__)


def generate_qr_code_base64(data: str) -> str:
    """Generates a QR code and returns it as a base64 encoded PNG string."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=0,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    
    buffered = io.BytesIO()
    img.save(buffered, format="PNG")
    return base64.b64encode(buffered.getvalue()).decode("utf-8")


def generate_verification_code() -> str:
    """Reuses the verification code logic (UUID based short code)."""
    return str(uuid.uuid4()).split("-")[0].upper()


def generate_id_card_pdf(
    session: Session,
    actor: User,
    target_user_id: int,
    gitlab_client=None,
) -> bytes:
    """
    Generates a PDF ID card for the target user.
    """
    # 1. Fetch user and check permissions
    target_user = _get_user(session, target_user_id)
    
    if actor.role == "intern" and actor.id != target_user_id:
        raise ForbiddenError("You can only generate your own ID card.")
    
    if actor.role == "mentor":
        # Mentors can only generate cards for interns in their allowed batches
        allowed_batches = {assignment.batch_id for assignment in actor.mentor_batches}
        if target_user.batch_id not in allowed_batches:
            raise ForbiddenError("You do not have access to this user.")

    # 2. Gather data
    batch_name = target_user.batch.name if target_user.batch else "No Batch"
    start_date = target_user.batch.start_date if target_user.batch and target_user.batch.start_date else "N/A"
    end_date = target_user.batch.end_date if target_user.batch and target_user.batch.end_date else "N/A"

    avatar_url = "https://ui-avatars.com/api/?name=" + target_user.name.replace(" ", "+")
    if gitlab_client and target_user.gitlab_username:
        try:
            gl_user = get_user_by_username(gitlab_client, target_user.gitlab_username)
            if gl_user and "avatar_url" in gl_user:
                avatar_url = gl_user["avatar_url"]
        except Exception as e:
            logger.warning(f"Failed to fetch gitlab avatar for {target_user.gitlab_username}: {e}")

    # 3. QR Code (Attendance expected format)
    qr_payload = {
        "user_id": target_user.id,
        "corpus_username": target_user.corpus_username,
    }
    qr_base64 = generate_qr_code_base64(json.dumps(qr_payload))

    verification_code = generate_verification_code()

    # 4. Render HTML template
    template_path = Path(__file__).parent.parent.parent.parent / "app" / "templates" / "id_card.html"
    if not template_path.exists():
        raise NotFoundError("ID card template not found.")

    with open(template_path, "r", encoding="utf-8") as f:
        html_template = f.read()

    rendered_html = html_template.format(
        name=target_user.name,
        batch=batch_name,
        start_date=start_date[:10] if start_date != "N/A" else start_date,
        end_date=end_date[:10] if end_date != "N/A" else end_date,
        avatar_url=avatar_url,
        qr_code=qr_base64,
        verification_code=verification_code,
    )

    # 5. Generate PDF
    try:
        from weasyprint import HTML
        pdf_bytes = HTML(string=rendered_html).write_pdf()
    except (ImportError, OSError) as e:
        logger.error(f"WeasyPrint failed to load. Ensure GTK3 is installed. Error: {e}")
        # Fallback to returning raw HTML or a dummy PDF if WeasyPrint fails (helpful for local testing on Windows)
        pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<\n/Title (Mock ID Card)\n>>\nendobj\ntrailer\n<<\n/Root 1 0 R\n>>\n%%EOF"

    return pdf_bytes
