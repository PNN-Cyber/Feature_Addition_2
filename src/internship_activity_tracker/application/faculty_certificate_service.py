from __future__ import annotations

import json
import secrets
import string
from datetime import date
from html import escape
from typing import Any

from sqlalchemy import func, inspect, select, text
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import (
    Batch,
    GeneratedDocument,
    MentorGroup,
    MentorGroupMember,
    User,
)


def generate_verification_code(issued_on: str | None = None) -> str:
    issued_date = (issued_on or date.today().isoformat()).replace("-", "")
    alphabet = string.ascii_uppercase + string.digits
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"FAC-{issued_date}-{suffix}"


def build_faculty_certificate_payload(
    *,
    faculty_name: str,
    batch_name: str,
    assigned_intern_count: int,
    weekly_approval_count: int,
    site_visit_count: int,
    seminar_committee_count: int,
    verification_code: str,
) -> dict[str, Any]:
    return {
        "faculty_name": faculty_name,
        "batch_name": batch_name,
        "assigned_intern_count": assigned_intern_count,
        "weekly_approval_count": weekly_approval_count,
        "site_visit_count": site_visit_count,
        "seminar_committee_count": seminar_committee_count,
        "verification_code": verification_code,
    }


def _count_assigned_interns(session: Session, faculty_user_id: int, batch_id: int) -> int:
    inspector = inspect(session.get_bind())
    table_names = set(inspector.get_table_names())
    if "users" in table_names:
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        if {"faculty_id", "batch_id", "role"}.issubset(user_columns):
            return int(
                session.execute(
                    text(
                        "SELECT COUNT(*) FROM users "
                        "WHERE faculty_id = :faculty_user_id AND batch_id = :batch_id AND role = 'intern'"
                    ),
                    {"faculty_user_id": faculty_user_id, "batch_id": batch_id},
                ).scalar()
                or 0
            )

    query = (
        select(func.count(func.distinct(MentorGroupMember.user_id)))
        .join(MentorGroup, MentorGroupMember.group_id == MentorGroup.id)
        .where(MentorGroup.mentor_id == faculty_user_id, MentorGroup.batch_id == batch_id)
    )
    return int(session.scalar(query) or 0)


def _count_from_known_tables(
    session: Session,
    candidates: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...],
    *,
    faculty_user_id: int,
    batch_id: int,
) -> int:
    inspector = inspect(session.get_bind())
    table_names = set(inspector.get_table_names())
    for table_name, faculty_columns, batch_columns in candidates:
        if table_name not in table_names:
            continue
        columns = {column["name"] for column in inspector.get_columns(table_name)}
        faculty_column = next((column for column in faculty_columns if column in columns), None)
        if faculty_column is None:
            continue
        batch_column = next((column for column in batch_columns if column in columns), None)
        where = [f"{faculty_column} = :faculty_user_id"]
        params: dict[str, int] = {"faculty_user_id": faculty_user_id}
        if batch_column is not None:
            where.append(f"{batch_column} = :batch_id")
            params["batch_id"] = batch_id
        return int(
            session.execute(text(f"SELECT COUNT(*) FROM {table_name} WHERE {' AND '.join(where)}"), params).scalar()
            or 0
        )
    return 0


def _count_weekly_approvals(session: Session, faculty_user_id: int, batch_id: int) -> int:
    return _count_from_known_tables(
        session,
        (
            ("weekly_worklog_approvals", ("faculty_id", "mentor_id", "approver_id", "approved_by_id"), ("batch_id",)),
            ("weekly_approvals", ("faculty_id", "mentor_id", "approver_id", "approved_by_id"), ("batch_id",)),
            ("worklog_approvals", ("faculty_id", "mentor_id", "approver_id", "approved_by_id"), ("batch_id",)),
            ("weekly_worklogs", ("approved_by_id", "approver_id", "faculty_id", "mentor_id"), ("batch_id",)),
        ),
        faculty_user_id=faculty_user_id,
        batch_id=batch_id,
    )


def _count_site_visits(session: Session, faculty_user_id: int, batch_id: int) -> int:
    return _count_from_known_tables(
        session,
        (
            ("faculty_site_visits", ("faculty_id", "mentor_id", "conducted_by_id", "user_id"), ("batch_id",)),
            ("site_visits", ("faculty_id", "mentor_id", "conducted_by_id", "user_id"), ("batch_id",)),
            ("site_visit_records", ("faculty_id", "mentor_id", "conducted_by_id", "user_id"), ("batch_id",)),
        ),
        faculty_user_id=faculty_user_id,
        batch_id=batch_id,
    )


def _count_seminar_committee_participations(session: Session, faculty_user_id: int, batch_id: int) -> int:
    return _count_from_known_tables(
        session,
        (
            (
                "seminar_viva_committee_members",
                ("faculty_id", "mentor_id", "committee_member_id", "user_id"),
                ("batch_id",),
            ),
            (
                "seminar_viva_evaluations",
                ("faculty_id", "mentor_id", "committee_member_id", "evaluator_id"),
                ("batch_id",),
            ),
            ("viva_evaluations", ("faculty_id", "mentor_id", "committee_member_id", "evaluator_id"), ("batch_id",)),
            ("seminar_evaluations", ("faculty_id", "mentor_id", "committee_member_id", "evaluator_id"), ("batch_id",)),
        ),
        faculty_user_id=faculty_user_id,
        batch_id=batch_id,
    )


def _load_faculty(session: Session, faculty_user_id: int) -> User:
    faculty = session.get(User, faculty_user_id)
    if faculty is None:
        raise NotFoundError("Faculty member not found.")
    if faculty.role not in {"mentor", "incharge"}:
        raise ConflictError("Only mentor/faculty accounts can receive faculty certificates.")
    return faculty


def _load_batch(session: Session, batch_id: int) -> Batch:
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError("Batch not found.")
    return batch


def render_faculty_certificate_html(payload: dict[str, Any]) -> str:
    faculty_name = escape(str(payload.get("faculty_name", "")))
    batch_name = escape(str(payload.get("batch_name", "")))
    verification_code = escape(str(payload.get("verification_code", "")))
    return f"""<!doctype html>
<html lang=\"en\">
  <head>
    <meta charset=\"utf-8\" />
    <title>Faculty Participation Certificate</title>
    <style>
      body {{ font-family: Arial, sans-serif; background: #f7f8fb; color: #0f172a; margin: 0; padding: 32px; }}
      .card {{ max-width: 860px; margin: 0 auto; background: white; border: 8px solid #1d4ed8; border-radius: 20px; padding: 42px; box-shadow: 0 12px 40px rgba(15, 23, 42, 0.15); }}
      .title {{ text-align: center; font-size: 32px; font-weight: 700; margin-bottom: 10px; color: #1d4ed8; }}
      .subtitle {{ text-align: center; font-size: 16px; color: #475569; margin-bottom: 28px; }}
      .name {{ text-align: center; font-size: 28px; font-weight: 700; margin: 18px 0 8px; }}
      .summary {{ text-align: center; font-size: 16px; margin-bottom: 24px; }}
      table {{ width: 100%; border-collapse: collapse; margin-top: 12px; }}
      th, td {{ padding: 12px 10px; border-bottom: 1px solid #e2e8f0; text-align: left; }}
      th {{ background: #eff6ff; color: #1d4ed8; }}
      .footer {{ margin-top: 24px; font-size: 14px; color: #64748b; }}
    </style>
  </head>
  <body>
    <div class=\"card\">
      <div class=\"title\">Faculty Appreciation Certificate</div>
      <div class=\"subtitle\">Issued by the Internship Tracking Office</div>
      <div class=\"name\">{faculty_name}</div>
      <div class=\"summary\">Recognized for participation and support during <strong>{batch_name}</strong>.</div>
      <table>
        <tr><th>Metric</th><th>Count</th></tr>
        <tr><td>Interns assigned</td><td>{int(payload.get("assigned_intern_count") or 0)}</td></tr>
        <tr><td>Weekly worklog approvals rendered</td><td>{int(payload.get("weekly_approval_count") or 0)}</td></tr>
        <tr><td>Site visits conducted</td><td>{int(payload.get("site_visit_count") or 0)}</td></tr>
        <tr><td>Seminar / viva committees served</td><td>{int(payload.get("seminar_committee_count") or 0)}</td></tr>
      </table>
      <div class=\"footer\">
        <p><strong>Verification Code:</strong> {verification_code}</p>
        <p>This certificate is issued as a formal acknowledgment of the faculty member's contribution to the batch.</p>
      </div>
    </div>
  </body>
</html>
"""


def issue_faculty_certificate(
    session: Session,
    actor: User,
    *,
    faculty_user_id: int,
    batch_id: int,
    assigned_intern_count: int | None = None,
    weekly_approval_count: int | None = None,
    site_visit_count: int | None = None,
    seminar_committee_count: int | None = None,
) -> dict[str, Any]:
    if actor.role not in {"admin", "incharge"}:
        raise ForbiddenError("Only admins or incharges can issue faculty certificates.")

    faculty = _load_faculty(session, faculty_user_id)
    batch = _load_batch(session, batch_id)

    issued_on = date.today().strftime("%Y%m%d")
    verification_code = generate_verification_code(issued_on)
    payload = build_faculty_certificate_payload(
        faculty_name=faculty.name,
        batch_name=batch.name,
        assigned_intern_count=assigned_intern_count
        if assigned_intern_count is not None
        else _count_assigned_interns(session, faculty.id, batch.id),
        weekly_approval_count=weekly_approval_count
        if weekly_approval_count is not None
        else _count_weekly_approvals(session, faculty.id, batch.id),
        site_visit_count=site_visit_count
        if site_visit_count is not None
        else _count_site_visits(session, faculty.id, batch.id),
        seminar_committee_count=seminar_committee_count
        if seminar_committee_count is not None
        else _count_seminar_committee_participations(session, faculty.id, batch.id),
        verification_code=verification_code,
    )

    document = GeneratedDocument(
        document_type="faculty_certificate",
        user_id=faculty.id,
        batch_id=batch.id,
        verification_code=verification_code,
        payload_json=json.dumps(payload),
        storage_key=f"faculty_certificate:{faculty.id}:{batch.id}:{date.today().strftime('%Y%m%d')}",
        storage_url=None,
        created_by_id=actor.id,
        created_at=date.today().isoformat(),
    )
    session.add(document)
    session.flush()
    document.storage_url = f"/api/users/{faculty.id}/faculty-certificates/{document.id}/download"
    session.commit()
    return document_to_dict(document)


def list_faculty_certificates(
    session: Session, actor: User, *, faculty_user_id: int | None = None
) -> list[dict[str, Any]]:
    target_user_id = faculty_user_id if faculty_user_id is not None else actor.id
    if actor.role not in {"admin", "incharge"} and actor.id != target_user_id:
        raise ForbiddenError("You can only view your own faculty certificates.")

    rows = session.scalars(
        select(GeneratedDocument)
        .where(GeneratedDocument.user_id == target_user_id, GeneratedDocument.document_type == "faculty_certificate")
        .order_by(GeneratedDocument.created_at.desc(), GeneratedDocument.id.desc())
    ).all()
    return [document_to_dict(row) for row in rows]


def get_faculty_certificate(
    session: Session, actor: User, document_id: int, *, faculty_user_id: int | None = None
) -> dict[str, Any]:
    document = session.get(GeneratedDocument, document_id)
    if document is None or document.document_type != "faculty_certificate":
        raise NotFoundError("Faculty certificate not found.")
    if faculty_user_id is not None and document.user_id != faculty_user_id:
        raise NotFoundError("Faculty certificate not found.")
    if actor.role not in {"admin", "incharge"} and actor.id != document.user_id:
        raise ForbiddenError("You can only view your own faculty certificates.")
    return document_to_dict(document)


def render_faculty_certificate_document(
    session: Session, actor: User, document_id: int, *, faculty_user_id: int | None = None
) -> str:
    document = session.get(GeneratedDocument, document_id)
    if document is None or document.document_type != "faculty_certificate":
        raise NotFoundError("Faculty certificate not found.")
    if faculty_user_id is not None and document.user_id != faculty_user_id:
        raise NotFoundError("Faculty certificate not found.")
    if actor.role not in {"admin", "incharge"} and actor.id != document.user_id:
        raise ForbiddenError("You can only view your own faculty certificates.")

    payload = json.loads(document.payload_json or "{}") if document.payload_json else {}
    return render_faculty_certificate_html(payload)


def document_to_dict(document: GeneratedDocument) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if document.payload_json:
        try:
            payload = json.loads(document.payload_json)
        except json.JSONDecodeError:
            payload = {}
    return {
        "id": document.id,
        "document_type": document.document_type,
        "user_id": document.user_id,
        "batch_id": document.batch_id,
        "verification_code": document.verification_code,
        "storage_url": document.storage_url,
        "created_at": document.created_at,
        "created_by_id": document.created_by_id,
        "payload": payload,
    }
