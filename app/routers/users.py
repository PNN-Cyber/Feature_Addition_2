from datetime import date

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import (
    FacultyAssignmentPayload,
    FacultyInternRecord,
    FacultyWorklogApprovalPayload,
    FacultyWorklogApprovalRecord,
    FacultyWorklogRejectPayload,
    MembershipRecord,
    UserCreatePayload,
    UserListResponse,
    UserRecord,
    UserUpdatePayload,
)
from internship_activity_tracker.application import user_service, worklog_faculty_approval_service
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


@router.post(
    "/faculty/assign",
    response_model=UserRecord,
    summary="Assign Faculty to Intern",
    description="Assign a faculty member to an intern. Admin only.",
    response_description="The updated intern profile.",
    responses={
        **_401,
        404: {"description": "Intern or faculty not found."},
        409: {"description": "Invalid assignment."},
    },
)
def assign_faculty(
    payload: FacultyAssignmentPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "admin":
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Admin access required.")
    return UserRecord(**user_service.assign_faculty(db, current_user, payload.intern_id, payload.faculty_id))


@router.post(
    "/faculty/reassign",
    response_model=UserRecord,
    summary="Reassign Faculty to Intern",
    description="Reassign a faculty member to an intern (overwrites any existing assignment). Admin only.",
    response_description="The updated intern profile.",
    responses={
        **_401,
        404: {"description": "Intern or faculty not found."},
        409: {"description": "Invalid assignment."},
    },
)
def reassign_faculty(
    payload: FacultyAssignmentPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "admin":
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Admin access required.")
    return UserRecord(**user_service.reassign_faculty(db, current_user, payload.intern_id, payload.faculty_id))


@router.get(
    "/faculty/interns",
    response_model=list[FacultyInternRecord],
    summary="List Assigned Interns",
    description="List all interns assigned to the current faculty member.",
    response_description="List of assigned interns.",
    responses={**_401},
)
def list_faculty_interns(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "faculty":
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Faculty access required.")
    return [FacultyInternRecord(**i) for i in user_service.list_assigned_interns(db, current_user)]


@router.post(
    "/faculty/worklogs/approve",
    response_model=FacultyWorklogApprovalRecord,
    summary="Approve Weekly Worklog",
    description="Approve an intern's weekly worklog. Faculty only.",
    response_description="The approval record.",
    responses={
        **_401,
        403: {"description": "Faculty access required or intern not assigned."},
        404: {"description": "Intern not found."},
        409: {"description": "Already approved or self-approval missing."},
    },
)
def approve_worklog_week(
    payload: FacultyWorklogApprovalPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "faculty":
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Faculty access required.")
    try:
        week_start_date = date.fromisoformat(payload.week_start_date)
    except ValueError:
        from fastapi import HTTPException

        raise HTTPException(status_code=422, detail="week_start_date must be a valid ISO date (YYYY-MM-DD).")
    return FacultyWorklogApprovalRecord(
        **worklog_faculty_approval_service.approve_week(db, current_user, payload.intern_id, week_start_date)
    )


@router.post(
    "/faculty/worklogs/reject",
    response_model=FacultyWorklogApprovalRecord,
    summary="Reject Weekly Worklog",
    description="Reject an intern's weekly worklog with comments. Faculty only.",
    response_description="The rejection record.",
    responses={
        **_401,
        403: {"description": "Faculty access required or intern not assigned."},
        404: {"description": "Intern not found."},
        409: {"description": "Already reviewed or self-approval missing."},
    },
)
def reject_worklog_week(
    payload: FacultyWorklogRejectPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "faculty":
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Faculty access required.")
    try:
        week_start_date = date.fromisoformat(payload.week_start_date)
    except ValueError:
        from fastapi import HTTPException

        raise HTTPException(status_code=422, detail="week_start_date must be a valid ISO date (YYYY-MM-DD).")
    return FacultyWorklogApprovalRecord(
        **worklog_faculty_approval_service.reject_week(
            db, current_user, payload.intern_id, week_start_date, payload.comments or ""
        )
    )


@router.get(
    "/faculty/worklogs/pending",
    response_model=list[FacultyWorklogApprovalRecord],
    summary="List Pending Weekly Worklogs",
    description="List all weeks with pending faculty approval for interns assigned to the current faculty member.",
    response_description="List of pending approval records.",
    responses={**_401},
)
def list_pending_worklogs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "faculty":
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Faculty access required.")
    return [
        FacultyWorklogApprovalRecord(**r) for r in worklog_faculty_approval_service.list_pending_weeks(db, current_user)
    ]
