from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import (
    FacultyCertificateIssuePayload,
    FacultyCertificateListResponse,
    MembershipRecord,
    UserCreatePayload,
    UserListResponse,
    UserRecord,
    UserUpdatePayload,
)
from internship_activity_tracker.application import user_service
from internship_activity_tracker.application.faculty_certificate_service import (
    get_faculty_certificate,
    issue_faculty_certificate,
    list_faculty_certificates,
    render_faculty_certificate_document,
)
from internship_activity_tracker.infrastructure.models import User
from internship_activity_tracker.services.weekly_performance.models import parse_intern_csv

router = APIRouter(tags=["Users"])

_401 = {401: {"description": "Corpus login required."}}
_404 = {404: {"description": "User not found."}}


@router.get(
    "/",
    response_model=UserListResponse,
    summary="List Users",
    description=(
        "Returns users visible to the current user based on their role. "
        "Admins see all users. Mentors see users in their assigned batches. Interns see only themselves. "
        "Use `q` to search by name or username, and `team_ids`/`batch_ids` to filter."
    ),
    response_description="List of users.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_users(
    q: str | None = Query(
        default=None,
        description="Search term — matches against name or username.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "alice"}},
    ),
    team_ids: str | None = Query(
        default=None,
        description="Comma-separated team IDs to filter by.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "1,2"}},
    ),
    batch_ids: str | None = Query(
        default=None,
        description="Comma-separated batch IDs to filter by.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "3"}},
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    parsed_team_ids = [int(item) for item in team_ids.split(",") if item.strip()] if team_ids else None
    parsed_batch_ids = [int(item) for item in batch_ids.split(",") if item.strip()] if batch_ids else None
    users = user_service.list_users(db, current_user, q=q, team_ids=parsed_team_ids, batch_ids=parsed_batch_ids)
    return UserListResponse(users=users)


@router.post(
    "/",
    response_model=UserRecord,
    summary="Create User",
    description=(
        "Manually create a new user. Provide at minimum a `name` and `corpus_username`. "
        "Optionally assign them to a batch, set their role (intern/mentor/admin), "
        "and link their GitLab and global usernames for activity tracking."
    ),
    response_description="The newly created user.",
    responses={
        **_401,
        409: {"description": "A user with that corpus_username already exists."},
    },
)
def create_user(
    payload: UserCreatePayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return UserRecord(**user_service.create_user(db, current_user, payload.model_dump()))


@router.post(
    "/import/{batch_id}",
    summary="Bulk Import Users from CSV",
    description=(
        "Upload a CSV file to create multiple interns at once and assign them to a batch. "
        "Expected CSV columns: `name`, `corpus_username`, `gitlab_username`, `email`, `role`, "
        "`institution_id`, `institution_name`, `global_username`, `global_email`, `date_of_joining`. "
        "Only `name` and `corpus_username` are required. Rows that fail are reported individually."
    ),
    response_description="Count of successfully imported users and list of per-row errors.",
    responses={**_401, 404: {"description": "Batch not found."}},
)
async def import_users(
    batch_id: int,
    file: UploadFile = File(..., description="CSV file with intern data."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    content = await file.read()
    rows = parse_intern_csv(content)
    imported = 0
    errors: list[str] = []
    for index, row in enumerate(rows, start=1):
        try:
            payload = {
                "name": row.get("name") or row.get("gitlab_username") or row.get("corpus_username"),
                "corpus_username": row.get("corpus_username") or row.get("gitlab_username") or f"imported-{index}",
                "batch_id": batch_id,
                "role": row.get("role") or "intern",
                "email": row.get("email"),
                "institution_id": row.get("institution_id"),
                "institution_name": row.get("institution_name"),
                "gitlab_username": row.get("gitlab_username"),
                "global_username": row.get("global_username"),
                "global_email": row.get("global_email"),
                "date_of_joining": row.get("date_of_joining"),
            }
            user_service.create_user(db, current_user, payload)
            imported += 1
        except Exception as exc:
            errors.append(f"Row {index}: {exc}")
    return {"imported": imported, "errors": errors}


@router.post(
    "/{user_id}/faculty-certificates",
    summary="Issue Faculty Certificate",
    description="Admin-only issuance of a faculty participation certificate for a specific user and batch.",
    response_description="Issued certificate metadata.",
    responses={**_401, **_404, 403: {"description": "Only admins can issue faculty certificates."}},
)
def issue_faculty_certificate_endpoint(
    user_id: int,
    payload: FacultyCertificateIssuePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return issue_faculty_certificate(
        db,
        current_user,
        faculty_user_id=user_id,
        batch_id=payload.batch_id,
        assigned_intern_count=payload.assigned_intern_count,
        weekly_approval_count=payload.weekly_approval_count,
        site_visit_count=payload.site_visit_count,
        seminar_committee_count=payload.seminar_committee_count,
    )


@router.get(
    "/{user_id}/faculty-certificates",
    response_model=FacultyCertificateListResponse,
    summary="List Faculty Certificates",
    description="Admins can view any faculty certificate; faculty can view their own.",
    response_description="List of faculty certificates.",
    responses={**_401, **_404},
)
def list_faculty_certificates_endpoint(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return FacultyCertificateListResponse(
        certificates=list_faculty_certificates(db, current_user, faculty_user_id=user_id)
    )


@router.get(
    "/{user_id}/faculty-certificates/{document_id}",
    summary="Get Faculty Certificate",
    description="Fetch the metadata for a faculty certificate.",
    response_description="Certificate metadata.",
    responses={**_401, **_404},
)
def get_faculty_certificate_endpoint(
    user_id: int,
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_faculty_certificate(db, current_user, document_id, faculty_user_id=user_id)


@router.get(
    "/{user_id}/faculty-certificates/{document_id}/download",
    summary="Download Faculty Certificate",
    description="Download the faculty certificate HTML document.",
    response_description="HTML certificate content.",
    responses={**_401, **_404},
)
def download_faculty_certificate_endpoint(
    user_id: int,
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    html = render_faculty_certificate_document(db, current_user, document_id, faculty_user_id=user_id)
    return HTMLResponse(content=html, media_type="text/html")


@router.get(
    "/{user_id}/memberships",
    response_model=list[MembershipRecord],
    summary="Get User Membership History",
    description="Returns the full team membership history for a user. Admin and mentor access only.",
    response_description="List of membership records ordered most-recent first.",
    responses={**_401, **_404},
)
def get_user_memberships(user_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [MembershipRecord(**m) for m in user_service.get_user_membership_history(db, current_user, user_id)]


@router.get(
    "/{user_id}",
    response_model=UserRecord,
    summary="Get User",
    description="Returns the full profile of a specific user by their numeric ID.",
    response_description="The user's profile.",
    responses={**_401, **_404},
)
def get_user(user_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return UserRecord(**user_service.get_user(db, current_user, user_id))


@router.patch(
    "/{user_id}",
    response_model=UserRecord,
    summary="Update User",
    description=(
        "Update a user's profile fields. Admin/mentor only for most fields. "
        "Updatable fields: `gitlab_username`, `global_username`, `global_email`, "
        "`date_of_joining`, `batch_id`, `team_id`, `role`. All fields are optional."
    ),
    response_description="The updated user profile.",
    responses={**_401, **_404},
)
def update_user(
    user_id: int,
    payload: UserUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return UserRecord(
        **user_service.update_user_profile(db, current_user, user_id, payload.model_dump(exclude_unset=True))
    )


@router.delete(
    "/{user_id}",
    summary="Delete User",
    description="Permanently delete a user. Admin only.",
    response_description="Status ok.",
    responses={**_401, **_404},
)
def delete_user(user_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    user_service.delete_user(db, current_user, user_id)
    return {"status": "ok"}
