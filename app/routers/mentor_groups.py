import csv
import io
from collections.abc import Sequence

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import (
    BulkImportSkippedItem,
    MentorGroupBulkImportResponse,
    MentorGroupListResponse,
    MentorGroupPayload,
    MentorGroupRecord,
    MentorGroupUpdatePayload,
)
from internship_activity_tracker.application import mentor_group_service, user_service
from internship_activity_tracker.infrastructure.models import Batch, User

router = APIRouter(tags=["Mentor Groups"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_404 = {404: {"description": "Group not found."}}


def _resolve_corpus_column(fieldnames: Sequence[str] | None) -> str | None:
    if not fieldnames:
        return None
    lowered = {f.lower().strip() for f in fieldnames}
    candidates = {"corpus_usernames", "corpus_username", "corpus username", "corpus"}
    for c in candidates:
        if c in lowered:
            for f in fieldnames:
                if f.lower().strip() == c:
                    return f
    return None


@router.post(
    "",
    response_model=MentorGroupRecord,
    status_code=201,
    summary="Create Mentor Group",
    description=(
        "Create a named group of interns within a batch. "
        "At least one intern must be provided. "
        "Names must be unique per mentor per batch."
    ),
    responses={**_401, **_403, 409: {"description": "Duplicate group name."}},
)
def create_group(
    payload: MentorGroupPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = mentor_group_service.create_group(
        db,
        current_user,
        name=payload.name,
        batch_id=payload.batch_id,
        intern_ids=payload.intern_ids,
        mentor_id=payload.mentor_id,
    )
    return MentorGroupRecord(**result)


@router.post(
    "/bulk-import",
    response_model=MentorGroupBulkImportResponse,
    status_code=201,
    summary="Bulk Import Interns via CSV",
    description=(
        "Upload a CSV file containing corpus_usernames to bulk-create a mentor group. "
        "Expected CSV column: `corpus_usernames` (case-insensitive). "
        "At most 1000 rows are accepted. "
        "Usernames that don't exist, aren't interns, or belong to a different batch "
        "are reported individually — the group is still created with the valid entries."
    ),
    responses={
        **_401,
        **_403,
        404: {"description": "Batch not found."},
        409: {"description": "No valid interns or duplicate name."},
    },
)
async def bulk_import_group(
    name: str = Form(...),
    batch_id: int = Form(...),
    mentor_id: int | None = Form(default=None),
    file: UploadFile = File(..., description="CSV file with corpus_usernames column."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found.")

    content = await file.read()
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="File is not valid UTF-8 text.")

    reader = csv.DictReader(io.StringIO(decoded))
    if reader.fieldnames is None:
        raise HTTPException(status_code=422, detail="CSV file is empty or has no header row.")

    col = _resolve_corpus_column(reader.fieldnames)
    if col is None:
        raise HTTPException(
            status_code=422, detail="CSV must have a column named 'corpus_usernames' or 'corpus_username'."
        )

    rows = []
    for i, row in enumerate(reader, start=1):
        val = (row.get(col) or "").strip()
        if not val:
            continue
        rows.append((i, val))

    if len(rows) > 1000:
        raise HTTPException(status_code=422, detail="CSV exceeds maximum of 1000 rows.")

    not_found: list[str] = []
    skipped: list[BulkImportSkippedItem] = []
    valid_ids: list[int] = []
    seen_usernames: set[str] = set()

    for row_num, username in rows:
        if username.lower() in seen_usernames:
            continue
        seen_usernames.add(username.lower())

        user = user_service.get_user_by_corpus_username(db, username)
        if user is None:
            not_found.append(username)
            continue
        if user.role != "intern":
            skipped.append(
                BulkImportSkippedItem(
                    row=row_num, corpus_username=username, reason=f"User '{user.name}' is a {user.role}, not an intern."
                )
            )
            continue
        if user.batch_id != batch_id:
            batch_name = batch.name
            skipped.append(
                BulkImportSkippedItem(
                    row=row_num,
                    corpus_username=username,
                    reason=f"User '{user.name}' belongs to batch '{batch_name}', not the selected batch.",
                )
            )
            continue
        valid_ids.append(user.id)

    if not valid_ids:
        raise HTTPException(status_code=409, detail="No valid interns found in CSV. Check the report for details.")

    try:
        result = mentor_group_service.create_group(
            db,
            current_user,
            name=name,
            batch_id=batch_id,
            intern_ids=valid_ids,
            mentor_id=mentor_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    return MentorGroupBulkImportResponse(
        group=MentorGroupRecord(**result),
        imported=len(valid_ids),
        not_found=not_found,
        skipped=skipped,
    )


@router.get(
    "",
    response_model=MentorGroupListResponse,
    summary="List My Groups",
    description="List all groups created by the currently logged-in mentor. Filter by batch with ?batch_id=X.",
    responses={**_401, **_403},
)
def list_groups(
    batch_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    groups = mentor_group_service.list_groups(db, current_user, batch_id=batch_id)
    return MentorGroupListResponse(groups=[MentorGroupRecord(**g) for g in groups])


@router.get(
    "/admin/all",
    response_model=MentorGroupListResponse,
    summary="Admin: List All Groups",
    description="Admin-only. Lists all mentor groups across all mentors, grouped by mentor. Filter by batch with ?batch_id=X.",
    responses={**_401, **_403},
)
def admin_list_all(
    batch_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    groups = mentor_group_service.admin_list_all_groups(db, current_user, batch_id=batch_id)
    return MentorGroupListResponse(groups=[MentorGroupRecord(**g) for g in groups])


@router.get(
    "/{group_id}",
    response_model=MentorGroupRecord,
    summary="Get Group",
    description="Get a single mentor group by ID, including its full intern list.",
    responses={**_401, **_403, **_404},
)
def get_group(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = mentor_group_service.get_group(db, current_user, group_id)
    return MentorGroupRecord(**result)


@router.patch(
    "/{group_id}",
    response_model=MentorGroupRecord,
    summary="Update Group",
    description=(
        "Rename a group and/or replace its intern list. "
        "Only the group's owner or an admin can update it. "
        "Providing intern_ids replaces the entire member list."
    ),
    responses={**_401, **_403, **_404, 409: {"description": "Duplicate name or invalid intern."}},
)
def update_group(
    group_id: int,
    payload: MentorGroupUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = mentor_group_service.update_group(
        db,
        current_user,
        group_id=group_id,
        name=payload.name,
        intern_ids=payload.intern_ids,
    )
    return MentorGroupRecord(**result)


@router.delete(
    "/{group_id}",
    status_code=204,
    summary="Delete Group",
    description="Delete a mentor group. Only the owner or an admin can delete it.",
    responses={**_401, **_403, **_404},
)
def delete_group(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    mentor_group_service.delete_group(db, current_user, group_id)
