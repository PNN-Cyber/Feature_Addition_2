from __future__ import annotations

import logging
import secrets
import string
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.exceptions import AppError, ConflictError, NotFoundError
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.models import Batch, GeneratedDocument, User

logger = logging.getLogger(__name__)

# ── Prerequisite Seams (Gating Helpers) ─────────────────────────────────────────


def has_weekly_approvals(session: Session, user_id: int) -> bool:
    """Seam: Returns whether all weekly reports have both faculty and mentor approval."""
    # TODO: Once weekly approval tables/models (#55, #56) exist, query them here.
    return False


def has_submitted_feedback(session: Session, user_id: int) -> bool:
    """Seam: Returns whether the intern has submitted post-internship feedback."""
    # TODO: Once post-internship feedback model (#62) exists, query it here.
    return False


def has_overall_approval(session: Session, user_id: int) -> bool:
    """Seam: Returns whether the Incharge has granted overall approval with a grade."""
    # TODO: Once overall approval/grade model (#57) exists, query it here.
    return False


def get_overall_approved_interns_for_batch(session: Session, batch_id: int) -> list[User]:
    """Seam: Returns all interns in the batch who reached overall-approved status."""
    # TODO: Once overall approval model (#57) exists, query it here.
    return []


def get_overall_approval_grade(session: Session, user_id: int) -> str:
    """Seam: Retrieve overall approval grade for the user."""
    raise NotImplementedError(
        "get_overall_approval_grade: wire this up once #57's overall approval/grade model exists — do not leave a hardcoded default."
    )


# ── Unique Verification Code Generator ─────────────────────────────────────────


def generate_verification_code(session: Session) -> str:
    """Generates a unique 20-character random alphanumeric verification code."""
    chars = string.ascii_letters + string.digits
    for _ in range(100):
        code = "".join(secrets.choice(chars) for _ in range(20))
        exists = session.scalar(select(GeneratedDocument).where(GeneratedDocument.verification_code == code))
        if not exists:
            return code
    raise RuntimeError("Failed to generate a unique verification code after 100 attempts.")


# ── HTML to PDF Render & Corpus API Upload Helpers ─────────────────────────────


def render_html_to_pdf(html_content: str) -> bytes:
    """Compiles HTML template into PDF bytes using WeasyPrint."""
    try:
        from weasyprint import HTML

        pdf_bytes = HTML(string=html_content).write_pdf()
        if pdf_bytes is None:
            raise RuntimeError("WeasyPrint returned None for PDF bytes.")
        return pdf_bytes
    except ImportError as e:
        logger.error("WeasyPrint or its system dependencies (libpango, libcairo) are not functional: %s", e)
        raise RuntimeError(f"WeasyPrint library or its system dependencies are not installed/functional: {e}") from e


def upload_pdf_to_corpus(corpus_token: str, filename: str, content_bytes: bytes, user_id: int) -> str:
    """Uploads document to Corpus API as a single chunk and finalizes it."""
    client = CorpusClient()
    client.token = corpus_token

    upload_uuid = str(secrets.token_hex(16))

    try:
        client.upload_chunk(
            chunk_bytes=content_bytes,
            chunk_filename=filename,
            filename=filename,
            chunk_index=1,
            total_chunks=1,
            upload_uuid=upload_uuid,
        )
    except Exception as exc:
        raise RuntimeError(f"Corpus chunk upload failed: {exc}") from exc

    category_ids = []
    try:
        cat_ids = client.resolve_standup_category_ids()
        category_ids = [cat_ids["Internship"], cat_ids["Stand-Up"]]
    except Exception:
        pass

    try:
        resolved_user_id = client._resolve_user_to_uuid(str(user_id))
    except Exception:
        resolved_user_id = str(user_id)

    form_fields = {
        "upload_uuid": upload_uuid,
        "title": f"Generated Document: {filename}",
        "description": f"Internship Activity Tracker generated document: {filename}",
        "category_ids": category_ids,
        "tags": ["GeneratedDocument"],
        "user_id": resolved_user_id,
        "media_type": "document",
        "total_chunks": 1,
        "filename": filename,
        "release_rights": "true",
        "language": "en",
    }

    try:
        res = client.finalize_upload(form_fields)
        record_id = res.get("id") or res.get("uid") or res.get("record_id")
        if not record_id and isinstance(res.get("record"), dict):
            record_id = res.get("record", {}).get("id") or res.get("record", {}).get("uid")
        if not record_id:
            raise RuntimeError("Finalize response did not return a valid record ID")
        return str(record_id)
    except Exception as exc:
        raise RuntimeError(f"Corpus finalize upload failed: {exc}") from exc


# ── HTML Document Templates ───────────────────────────────────────────────────


def get_synopsis_agreement_html(
    intern_name: str,
    intern_email: str,
    faculty_name: str,
    batch_name: str,
    team_name: str,
    programme_type: str,
    objectives: list[str],
    verification_code: str,
    generated_at: str,
) -> str:
    objectives_li = "".join(f"<li>{obj}</li>" for obj in objectives) if objectives else "<li>Not Specified</li>"
    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Internship Synopsis & Agreement</title>
    <style>
        @page {{
            size: A4;
            margin: 20mm;
        }}
        body {{
            font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif;
            color: #2D3748;
            line-height: 1.6;
        }}
        .header {{
            text-align: center;
            border-bottom: 2px solid #E2E8F0;
            padding-bottom: 15px;
            margin-bottom: 30px;
        }}
        .header h1 {{
            font-size: 24px;
            color: #1A365D;
            margin: 0;
            text-transform: uppercase;
            letter-spacing: 1px;
        }}
        .header p {{
            font-size: 14px;
            color: #718096;
            margin: 5px 0 0 0;
        }}
        .section {{
            margin-bottom: 25px;
        }}
        .section-title {{
            font-size: 16px;
            font-weight: bold;
            color: #2B6CB0;
            border-bottom: 1px solid #E2E8F0;
            padding-bottom: 5px;
            margin-bottom: 10px;
            text-transform: uppercase;
        }}
        .grid {{
            display: table;
            width: 100%;
            margin-bottom: 15px;
        }}
        .grid-row {{
            display: table-row;
        }}
        .grid-label {{
            display: table-cell;
            font-weight: bold;
            width: 30%;
            padding: 6px 0;
            color: #4A5568;
        }}
        .grid-value {{
            display: table-cell;
            padding: 6px 0;
        }}
        ul {{
            margin: 0;
            padding-left: 20px;
        }}
        li {{
            margin-bottom: 5px;
        }}
        .verification {{
            margin-top: 40px;
            background-color: #F7FAFC;
            border: 1px dashed #CBD5E0;
            padding: 15px;
            border-radius: 6px;
            font-size: 12px;
            color: #4A5568;
        }}
        .verification-code {{
            font-family: monospace;
            font-size: 14px;
            font-weight: bold;
            color: #2B6CB0;
        }}
    </style>
</head>
<body>
    <div class="header">
        <h1>Internship Synopsis & Agreement</h1>
        <p>Swecha Internship Activity Tracker</p>
    </div>

    <div class="section">
        <div class="section-title">Internship Identity</div>
        <div class="grid">
            <div class="grid-row">
                <div class="grid-label">Intern Name:</div>
                <div class="grid-value">{intern_name}</div>
            </div>
            <div class="grid-row">
                <div class="grid-label">Email Address:</div>
                <div class="grid-value">{intern_email}</div>
            </div>
            <div class="grid-row">
                <div class="grid-label">Batch (Cohort):</div>
                <div class="grid-value">{batch_name}</div>
            </div>
            <div class="grid-row">
                <div class="grid-label">Assigned Team:</div>
                <div class="grid-value">{team_name}</div>
            </div>
            <div class="grid-row">
                <div class="grid-label">Programme Type:</div>
                <div class="grid-value">{programme_type}</div>
            </div>
            <div class="grid-row">
                <div class="grid-label">Assigned Faculty:</div>
                <div class="grid-value">{faculty_name}</div>
            </div>
        </div>
    </div>

    <div class="section">
        <div class="section-title">Internship Objectives</div>
        <ul>
            {objectives_li}
        </ul>
    </div>

    <div class="section">
        <div class="section-title">Terms & Responsibilities</div>
        <p>By engaging in this internship, the intern agrees to maintain continuous weekly compliance as validated by mentors and faculty supervisors. All work, commits, and activity tracking records will be maintained digitally. Document updates and final certification are subject to the evaluation rules of the program.</p>
    </div>

    <div class="verification">
        <div><strong>Status:</strong> Digitally Signed & Kickoff Approved (Verified Record)</div>
        <div><strong>Verification Code:</strong> <span class="verification-code">{verification_code}</span></div>
        <div><strong>Generated At:</strong> {generated_at}</div>
        <div style="margin-top: 5px; font-style: italic;">This document is generated digitally from authenticated records. No manual signature is required.</div>
    </div>
</body>
</html>
"""


def get_completion_certificate_html(
    intern_name: str,
    batch_name: str,
    grade: str,
    verification_code: str,
    generated_at: str,
) -> str:
    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Certificate of Completion</title>
    <style>
        @page {{
            size: A4 landscape;
            margin: 0;
        }}
        body {{
            font-family: 'Georgia', serif;
            color: #2D3748;
            background-color: #F7FAFC;
            margin: 0;
            padding: 0;
        }}
        .certificate-container {{
            border: 15px double #B7791F;
            padding: 40px;
            background-color: #FFFFFF;
            width: 257mm;
            height: 170mm;
            margin: 10mm;
            box-sizing: border-box;
            position: relative;
            text-align: center;
        }}
        .header {{
            font-size: 16px;
            font-weight: bold;
            color: #B7791F;
            letter-spacing: 3px;
            text-transform: uppercase;
            margin-top: 20px;
        }}
        .title {{
            font-size: 38px;
            color: #1A365D;
            margin: 20px 0;
            font-weight: normal;
        }}
        .subtitle {{
            font-size: 16px;
            font-style: italic;
            color: #4A5568;
            margin-bottom: 30px;
        }}
        .name {{
            font-size: 28px;
            font-weight: bold;
            color: #2B6CB0;
            border-bottom: 2px solid #E2E8F0;
            display: inline-block;
            padding-bottom: 5px;
            margin-bottom: 20px;
        }}
        .body {{
            font-size: 16px;
            line-height: 1.8;
            max-width: 700px;
            margin: 0 auto 30px auto;
            color: #4A5568;
        }}
        .grade {{
            font-size: 18px;
            font-weight: bold;
            color: #1A365D;
            margin-top: 10px;
        }}
        .footer {{
            position: absolute;
            bottom: 30px;
            left: 40px;
            right: 40px;
            display: flex;
            justify-content: space-between;
            align-items: flex-end;
            font-size: 12px;
            color: #718096;
            border-top: 1px solid #E2E8F0;
            padding-top: 15px;
        }}
        .footer-left {{
            text-align: left;
        }}
        .footer-right {{
            text-align: right;
        }}
        .verification-code {{
            font-family: monospace;
            font-size: 13px;
            font-weight: bold;
            color: #B7791F;
        }}
    </style>
</head>
<body>
    <div class="certificate-container">
        <div class="header">Swecha Internship Program</div>
        <div class="title">Certificate of Completion</div>
        <div class="subtitle">This is proudly presented to</div>
        <div class="name">{intern_name}</div>
        <div class="body">
            for successfully completing all requirements of the internship program during <strong>{batch_name}</strong>.
            The candidate met all performance metrics as verified by assigned mentors and faculty coordinators.
            <div class="grade">Graded: {grade}</div>
        </div>
        <div class="footer">
            <div class="footer-left">
                <strong>Verification Code:</strong> <span class="verification-code">{verification_code}</span><br>
                <strong>Date Issued:</strong> {generated_at}
            </div>
            <div class="footer-right">
                <strong>Status:</strong> Digitally Signed & Approved by Incharge<br>
                <em>System Generated Document</em>
            </div>
        </div>
    </div>
</body>
</html>
"""


def get_batch_roster_html(
    batch_name: str,
    interns: list[dict[str, Any]],
    verification_code: str,
    generated_at: str,
) -> str:
    rows = ""
    for i, intern in enumerate(interns):
        rows += f"""
        <tr>
            <td>{i + 1}</td>
            <td>{intern["name"]}</td>
            <td>{intern["email"]}</td>
            <td>{intern["team_name"]}</td>
            <td>{intern["verification_code"]}</td>
        </tr>
        """
    if not interns:
        rows = '<tr><td colspan="5" style="text-align: center; color: #A0AEC0;">No overall-approved interns found in this batch.</td></tr>'

    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Batch Completion Roster</title>
    <style>
        @page {{
            size: A4;
            margin: 20mm;
        }}
        body {{
            font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif;
            color: #2D3748;
            line-height: 1.6;
        }}
        .header {{
            border-bottom: 3px solid #2B6CB0;
            padding-bottom: 10px;
            margin-bottom: 25px;
        }}
        .header h1 {{
            font-size: 22px;
            color: #1A365D;
            margin: 0;
            text-transform: uppercase;
        }}
        .header p {{
            font-size: 13px;
            color: #718096;
            margin: 5px 0 0 0;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 30px;
            font-size: 12px;
        }}
        th, td {{
            border: 1px solid #E2E8F0;
            padding: 8px 10px;
            text-align: left;
        }}
        th {{
            background-color: #EDF2F7;
            font-weight: bold;
            color: #2D3748;
        }}
        tr:nth-child(even) {{
            background-color: #F7FAFC;
        }}
        .summary {{
            margin-bottom: 25px;
            font-size: 14px;
        }}
        .verification {{
            background-color: #F7FAFC;
            border: 1px dashed #CBD5E0;
            padding: 15px;
            border-radius: 6px;
            font-size: 11px;
            color: #4A5568;
        }}
        .verification-code {{
            font-family: monospace;
            font-weight: bold;
            color: #2B6CB0;
        }}
    </style>
</head>
<body>
    <div class="header">
        <h1>Batch Completion Roster</h1>
        <p>Batch: <strong>{batch_name}</strong></p>
    </div>

    <div class="summary">
        <strong>Total Approved Interns:</strong> {len(interns)}
    </div>

    <table>
        <thead>
            <tr>
                <th style="width: 8%;">S.No</th>
                <th style="width: 25%;">Intern Name</th>
                <th style="width: 27%;">Email</th>
                <th style="width: 20%;">Team Name</th>
                <th style="width: 20%;">Cert Code</th>
            </tr>
        </thead>
        <tbody>
            {rows}
        </tbody>
    </table>

    <div class="verification">
        <div><strong>Document Status:</strong> Official Batch Release Roster (Verified Record)</div>
        <div><strong>Roster Verification Code:</strong> <span class="verification-code">{verification_code}</span></div>
        <div><strong>Released At:</strong> {generated_at}</div>
        <div style="margin-top: 5px; font-style: italic;">This roster lists all interns in this cohort who reached overall-approved status.</div>
    </div>
</body>
</html>
"""


# ── Service Actions ───────────────────────────────────────────────────────────


def generate_synopsis_agreement(
    session: Session,
    corpus_token: str,
    user_id: int,
    *,
    programme_type: str | None = None,
    objectives: list[str] | None = None,
    faculty_id: int | None = None,
) -> str:
    """Generates the kickoff Synopsis/Agreement document, uploads to Corpus, and records metadata."""
    user = session.scalar(
        select(User)
        .options(selectinload(User.batch), selectinload(User.team))
        .where(User.id == user_id, User.role == "intern")
    )
    if not user:
        raise NotFoundError("Intern not found.")

    # Prevent duplicate synopsis generation if one already exists
    existing = session.scalar(
        select(GeneratedDocument).where(
            GeneratedDocument.user_id == user_id,
            GeneratedDocument.document_type == "synopsis_agreement",
        )
    )
    if existing:
        raise ConflictError("Synopsis/Agreement has already been generated for this intern.")

    # Look up faculty user if faculty_id provided
    faculty_name = "Not Assigned"
    if faculty_id:
        faculty = session.scalar(select(User).where(User.id == faculty_id, User.role == "faculty"))
        if faculty:
            faculty_name = faculty.name

    resolved_programme = programme_type or "Regular"
    resolved_objectives = objectives or ["Achieve weekly compliance metrics", "Contribute code on GitLab"]
    batch_name = user.batch.name if user.batch else "Unassigned Batch"
    team_name = user.team.name if user.team else "Unassigned Team"

    verification_code = generate_verification_code(session)
    generated_at_dt = datetime.now(timezone.utc)
    generated_at_str = generated_at_dt.strftime("%Y-%m-%d %H:%M:%S UTC")

    # Construct snapshot
    snapshot = {
        "intern_id": user.id,
        "intern_name": user.name,
        "intern_email": user.email or "",
        "faculty_id": faculty_id,
        "faculty_name": faculty_name,
        "batch_id": user.batch_id,
        "batch_name": batch_name,
        "team_id": user.team_id,
        "team_name": team_name,
        "programme_type": resolved_programme,
        "objectives": resolved_objectives,
        "generated_at": generated_at_dt.isoformat(),
    }

    # Render HTML and compile PDF
    html_content = get_synopsis_agreement_html(
        intern_name=user.name,
        intern_email=user.email or "",
        faculty_name=faculty_name,
        batch_name=batch_name,
        team_name=team_name,
        programme_type=resolved_programme,
        objectives=resolved_objectives,
        verification_code=verification_code,
        generated_at=generated_at_str,
    )
    pdf_bytes = render_html_to_pdf(html_content)

    # Upload to Corpus
    filename = f"synopsis_agreement_{user.id}_{verification_code}.pdf"
    corpus_file_id = upload_pdf_to_corpus(corpus_token, filename, pdf_bytes, user.id)

    # Record in database
    doc = GeneratedDocument(
        user_id=user.id,
        batch_id=user.batch_id,
        document_type="synopsis_agreement",
        verification_code=verification_code,
        source_snapshot=snapshot,
        corpus_file_id=corpus_file_id,
        generated_at=generated_at_dt,
    )
    session.add(doc)
    session.flush()

    return verification_code


def generate_completion_certificate(session: Session, corpus_token: str, user_id: int) -> str:
    """Generates the Completion Certificate, checking prerequisite gating seams."""
    user = session.scalar(
        select(User).options(selectinload(User.batch)).where(User.id == user_id, User.role == "intern")
    )
    if not user:
        raise NotFoundError("Intern not found.")

    # 1. Prerequisite checks (raises AppError on failure)
    if not has_weekly_approvals(session, user_id):
        raise AppError("Prerequisite not met: Every week must have both faculty and mentor approval.")

    if not has_submitted_feedback(session, user_id):
        raise AppError("Prerequisite not met: Intern feedback has not been submitted.")

    if not has_overall_approval(session, user_id):
        raise AppError("Prerequisite not met: Overall approval and grade from Incharge is required.")

    # Check for duplicate certificate
    existing = session.scalar(
        select(GeneratedDocument).where(
            GeneratedDocument.user_id == user_id,
            GeneratedDocument.document_type == "completion_certificate",
        )
    )
    if existing:
        raise ConflictError("Completion Certificate has already been generated for this intern.")

    grade = get_overall_approval_grade(session, user_id)
    batch_name = user.batch.name if user.batch else "Unassigned Batch"

    verification_code = generate_verification_code(session)
    generated_at_dt = datetime.now(timezone.utc)
    generated_at_str = generated_at_dt.strftime("%Y-%m-%d %H:%M:%S UTC")

    # Construct snapshot
    snapshot = {
        "intern_id": user.id,
        "intern_name": user.name,
        "intern_email": user.email or "",
        "batch_id": user.batch_id,
        "batch_name": batch_name,
        "grade": grade,
        "generated_at": generated_at_dt.isoformat(),
    }

    # Render HTML and compile PDF
    html_content = get_completion_certificate_html(
        intern_name=user.name,
        batch_name=batch_name,
        grade=grade,
        verification_code=verification_code,
        generated_at=generated_at_str,
    )
    pdf_bytes = render_html_to_pdf(html_content)

    # Upload to Corpus
    filename = f"completion_certificate_{user.id}_{verification_code}.pdf"
    corpus_file_id = upload_pdf_to_corpus(corpus_token, filename, pdf_bytes, user.id)

    # Record in database
    doc = GeneratedDocument(
        user_id=user.id,
        batch_id=user.batch_id,
        document_type="completion_certificate",
        verification_code=verification_code,
        source_snapshot=snapshot,
        corpus_file_id=corpus_file_id,
        generated_at=generated_at_dt,
    )
    session.add(doc)
    session.flush()

    return verification_code


def generate_batch_roster(session: Session, corpus_token: str, batch_id: int) -> str:
    """Generates the Batch Completion Roster for overall-approved interns in the batch."""
    batch = session.get(Batch, batch_id)
    if not batch:
        raise NotFoundError("Batch not found.")

    # Look up all overall-approved interns for this batch
    approved_interns = get_overall_approved_interns_for_batch(session, batch_id)

    # Resolve team names and certificate verification codes (if any)
    interns_list = []
    for intern in approved_interns:
        # Find their completion certificate code
        cert = session.scalar(
            select(GeneratedDocument).where(
                GeneratedDocument.user_id == intern.id,
                GeneratedDocument.document_type == "completion_certificate",
            )
        )
        interns_list.append(
            {
                "id": intern.id,
                "name": intern.name,
                "email": intern.email or "",
                "team_name": intern.team.name if intern.team else "Unassigned",
                "verification_code": cert.verification_code if cert else "No Certificate",
            }
        )

    verification_code = generate_verification_code(session)
    generated_at_dt = datetime.now(timezone.utc)
    generated_at_str = generated_at_dt.strftime("%Y-%m-%d %H:%M:%S UTC")

    # Construct snapshot
    snapshot = {
        "batch_id": batch.id,
        "batch_name": batch.name,
        "interns": interns_list,
        "generated_at": generated_at_dt.isoformat(),
    }

    # Render HTML and compile PDF
    html_content = get_batch_roster_html(
        batch_name=batch.name,
        interns=interns_list,
        verification_code=verification_code,
        generated_at=generated_at_str,
    )
    pdf_bytes = render_html_to_pdf(html_content)

    # Upload to Corpus (associate upload with batch creator or placeholder ID)
    filename = f"batch_roster_{batch.id}_{verification_code}.pdf"
    # We pass 0 as user_id placeholder for batch rosters
    corpus_file_id = upload_pdf_to_corpus(corpus_token, filename, pdf_bytes, 0)

    # Record in database
    doc = GeneratedDocument(
        user_id=None,
        batch_id=batch.id,
        document_type="batch_roster",
        verification_code=verification_code,
        source_snapshot=snapshot,
        corpus_file_id=corpus_file_id,
        generated_at=generated_at_dt,
    )
    session.add(doc)
    session.flush()

    return verification_code
