from fastapi import APIRouter, Depends, HTTPException
from io import BytesIO
from sqlalchemy.orm import Session
import qrcode

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, require_mentor_or_admin

# pyrefly: ignore [missing-import]
from internship_activity_tracker.application import user_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["QR Code"])


def _generate_qr_code(data: str) -> BytesIO:
    """Generate a QR code image as PNG bytes."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


def _get_qr_code_endpoint(user: User) -> str:
    """Return the stable identifier to encode in the QR code.
    
    We use user.id because:
    - It is stable for the lifetime of the account
    - It is unique across all users
    - It is used as the canonical identifier in attendance scanning
    """
    return f"intern:{user.id}"


@router.get(
    "/me/qr",
    summary="Get My QR Code",
    description=(
        "Returns a PNG image of the QR code encoding the current user's stable identifier. "
        "This QR code is used for ID cards and attendance scanning."
    ),
    response_description="PNG image of the QR code.",
    responses={
        401: {"description": "Corpus login required."},
    },
)
def get_my_qr_code(current_user: User = Depends(get_current_user)):
    """Generate QR code for the current user."""
    data = _get_qr_code_endpoint(current_user)
    buffer = _generate_qr_code(data)
    from fastapi.responses import Response
    return Response(content=buffer.read(), media_type="image/png")


@router.get(
    "/users/{user_id}/qr",
    summary="Get QR Code for a User",
    description=(
        "Returns a PNG image of the QR code encoding the specified user's stable identifier. "
        "Mentor/admin access only — accessible only for users in the mentor's scope or all users for admins."
    ),
    response_description="PNG image of the QR code.",
    responses={
        401: {"description": "Corpus login required."},
        403: {"description": "Mentor or admin access required."},
        404: {"description": "User not found."},
    },
)
def get_user_qr_code(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    """Generate QR code for a specific user (mentor/admin only)."""
    # Use the user_service to get the target user (enforces scope)
    user_record = user_service.get_user(db, current_user, user_id)
    target_user = db.query(User).filter(User.id == user_id).first()
    
    if target_user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    
    data = _get_qr_code_endpoint(target_user)
    buffer = _generate_qr_code(data)
    from fastapi.responses import Response
    return Response(content=buffer.read(), media_type="image/png")