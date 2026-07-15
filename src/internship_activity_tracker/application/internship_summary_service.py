import logging
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from internship_activity_tracker.application.document_service import (
    generate_verification_code,
    render_html_to_pdf,
    upload_pdf_to_corpus,
)
from internship_activity_tracker.application.exceptions import NotFoundError
from internship_activity_tracker.application.standup_service import standup_overview
from internship_activity_tracker.application.user_service import _get_user
from internship_activity_tracker.application.weekly_performance_service import get_single_weekly_activity
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient
from internship_activity_tracker.infrastructure.models import GeneratedDocument

logger = logging.getLogger(__name__)


def get_internship_summary_html(
    intern_name: str,
    batch_name: str,
    start_date: str,
    end_date: str,
    verification_code: str,
    generated_at: str,
    gitlab_stats: dict,
    standup_stats: dict,
    worklog_stats: dict | None,
    skill_growth: dict | None,
    contribution_breadth: dict | None,
    activity_points: dict | None,
) -> str:
    # Build HTML sections for optional parts
    worklogs_section = ""
    if worklog_stats:
        worklogs_section = f"""
        <div class="section">
            <div class="section-title">Worklog Progress</div>
            <ul>
                <li>Submitted: {worklog_stats.get("submitted", 0)}</li>
                <li>Pending: {worklog_stats.get("pending", 0)}</li>
                <li>Completion: {worklog_stats.get("completion_percentage", 0)}%</li>
            </ul>
        </div>
        """

    skill_section = ""
    if skill_growth:
        skill_section = f"""
        <div class="section">
            <div class="section-title">Skill Growth (Baseline vs Current)</div>
            <ul>
                <li>Improvements: {skill_growth.get("improvements", "N/A")}</li>
                <li>Current Strengths: {skill_growth.get("current_strengths", "N/A")}</li>
            </ul>
        </div>
        """

    breadth_section = ""
    if contribution_breadth:
        breadth_section = f"""
        <div class="section">
            <div class="section-title">Contribution Breadth</div>
            <ul>
                <li>Repositories: {contribution_breadth.get("repositories", 0)}</li>
                <li>Technologies: {", ".join(contribution_breadth.get("technologies", []))}</li>
            </ul>
        </div>
        """

    points_section = ""
    if activity_points:
        points_section = f"""
        <div class="section">
            <div class="section-title">Activity Points</div>
            <ul>
                <li>Completed Points: {activity_points.get("completed", 0)}</li>
                <li>Total Points Available: {activity_points.get("total", 0)}</li>
                <li>Highlights: {activity_points.get("highlights", "N/A")}</li>
            </ul>
        </div>
        """

    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Internship Activity Summary</title>
    <style>
        @page {{ size: A4; margin: 20mm; }}
        body {{ font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; color: #2D3748; line-height: 1.6; }}
        .header {{ text-align: center; border-bottom: 2px solid #E2E8F0; padding-bottom: 15px; margin-bottom: 30px; }}
        .header h1 {{ font-size: 24px; color: #1A365D; margin: 0; text-transform: uppercase; }}
        .header p {{ font-size: 14px; color: #718096; margin: 5px 0 0 0; }}
        .section {{ margin-bottom: 25px; }}
        .section-title {{ font-size: 16px; font-weight: bold; color: #2B6CB0; border-bottom: 1px solid #E2E8F0; padding-bottom: 5px; margin-bottom: 10px; text-transform: uppercase; }}
        ul {{ margin: 0; padding-left: 20px; }}
        li {{ margin-bottom: 5px; }}
        .verification {{ margin-top: 40px; background-color: #F7FAFC; border: 1px dashed #CBD5E0; padding: 15px; border-radius: 6px; font-size: 12px; color: #4A5568; }}
        .verification-code {{ font-family: monospace; font-size: 14px; font-weight: bold; color: #2B6CB0; }}
    </style>
</head>
<body>
    <div class="header">
        <h1>Internship Activity Summary</h1>
        <p>{intern_name} | {batch_name}</p>
        <p>Date Range: {start_date} to {end_date}</p>
    </div>

    <div class="section">
        <div class="section-title">Overall Narrative</div>
        <p>The intern has consistently participated in project development, contributing effectively to the assigned tasks and team goals throughout the internship period.</p>
    </div>

    <div class="section">
        <div class="section-title">GitLab Contributions</div>
        <ul>
            <li>{gitlab_stats.get("commits", 0)} commits</li>
            <li>{gitlab_stats.get("merge_requests", 0)} merge requests</li>
            <li>{gitlab_stats.get("issues", 0)} issues</li>
        </ul>
    </div>

    <div class="section">
        <div class="section-title">Standup Participation</div>
        <ul>
            <li>Completed: {standup_stats.get("completed", 0)}</li>
            <li>Expected: {standup_stats.get("expected", 0)}</li>
            <li>Completion %: {standup_stats.get("completion_percentage", 0)}%</li>
        </ul>
    </div>

    {worklogs_section}
    {skill_section}
    {breadth_section}
    {points_section}

    <div class="verification">
        <div><strong>Status:</strong> Officially Generated Activity Summary</div>
        <div><strong>Verification Code:</strong> <span class="verification-code">{verification_code}</span></div>
        <div><strong>Generated At:</strong> {generated_at}</div>
    </div>
</body>
</html>
"""
    return html


def generate_internship_summary(
    session: Session, corpus_token: str, internship_id: int, gitlab_client: GitLabClient
) -> dict:
    # 1. Fetch User
    user = _get_user(session, internship_id)
    if not user:
        raise NotFoundError("Intern not found.")

    batch_name = user.batch.name if user.batch else "Unassigned Batch"

    # Determine date range
    start_date_str = user.batch.start_date if (user.batch and user.batch.start_date) else user.date_of_joining
    if not start_date_str:
        start_date_str = date.today().isoformat()
    end_date_str = date.today().isoformat()

    # 2. GitLab Aggregation (Reuse weekly_performance_service)
    gitlab_stats = {"commits": 0, "merge_requests": 0, "issues": 0}
    try:
        activity_resp = get_single_weekly_activity(
            current_user=user,
            client=gitlab_client,
            corpus_token=corpus_token,
            start_date=start_date_str,
            end_date=end_date_str,
            include_commits=True,
        )
        # Handle dict or Pydantic model response
        gitlab_stats["commits"] = getattr(activity_resp, "commits_count", 0)
        gitlab_stats["merge_requests"] = len(getattr(activity_resp, "merge_requests", []))
        gitlab_stats["issues"] = len(getattr(activity_resp, "issues", []))
    except Exception as e:
        logger.warning(f"Failed to fetch GitLab stats for summary: {e}")

    # 3. Standups (Reuse standup_service)
    standup_stats = {"completed": 0, "expected": 0, "completion_percentage": 0}
    try:
        overview = standup_overview(session, user)
        completed = overview.get("overall", {}).get("completed", 0)
        expected = overview.get("overall", {}).get("expected", 0)
        percentage = overview.get("overall", {}).get("percentage", 0)
        standup_stats = {"completed": completed, "expected": expected, "completion_percentage": percentage}
    except Exception as e:
        logger.warning(f"Failed to fetch standup stats for summary: {e}")

    # 4. Optional Services
    import importlib.util

    worklog_stats = None
    if importlib.util.find_spec("internship_activity_tracker.application.worklog_service"):
        from internship_activity_tracker.application.worklog_service import get_intern_worklogs  # noqa: F401

        try:
            worklog_stats = get_intern_worklogs(session, user.id)
        except Exception as e:
            logger.warning(f"Error calling get_intern_worklogs: {e}")

    skill_growth = None
    if importlib.util.find_spec("internship_activity_tracker.application.skill_service"):
        from internship_activity_tracker.application.skill_service import get_skill_growth  # noqa: F401

        try:
            skill_growth = get_skill_growth(session, user.id)
        except Exception as e:
            logger.warning(f"Error calling get_skill_growth: {e}")

    contribution_breadth = None
    if importlib.util.find_spec("internship_activity_tracker.application.contribution_service"):
        from internship_activity_tracker.application.contribution_service import get_contribution_breadth  # noqa: F401

        try:
            contribution_breadth = get_contribution_breadth(session, user.id)
        except Exception as e:
            logger.warning(f"Error calling get_contribution_breadth: {e}")

    activity_points = None
    if importlib.util.find_spec("internship_activity_tracker.application.activity_service"):
        from internship_activity_tracker.application.activity_service import get_activity_points  # noqa: F401

        try:
            activity_points = get_activity_points(session, user.id)
        except Exception as e:
            logger.warning(f"Error calling get_activity_points: {e}")

    # 5. Document Generation
    verification_code = generate_verification_code(session)
    generated_at_dt = datetime.now(timezone.utc)
    generated_at_str = generated_at_dt.strftime("%Y-%m-%d %H:%M:%S UTC")

    # Render HTML and PDF
    html_content = get_internship_summary_html(
        intern_name=user.name,
        batch_name=batch_name,
        start_date=start_date_str[:10],
        end_date=end_date_str[:10],
        verification_code=verification_code,
        generated_at=generated_at_str,
        gitlab_stats=gitlab_stats,
        standup_stats=standup_stats,
        worklog_stats=worklog_stats,
        skill_growth=skill_growth,
        contribution_breadth=contribution_breadth,
        activity_points=activity_points,
    )

    pdf_bytes = render_html_to_pdf(html_content)

    # Upload to corpus
    filename = f"internship_summary_{user.id}_{verification_code}.pdf"
    try:
        corpus_file_id = upload_pdf_to_corpus(corpus_token, filename, pdf_bytes, user.id)
    except Exception as e:
        logger.warning(f"Failed to upload document to corpus, continuing. Error: {e}")
        corpus_file_id = None

    # Snapshot
    snapshot = {
        "intern_id": user.id,
        "intern_name": user.name,
        "batch_name": batch_name,
        "start_date": start_date_str[:10],
        "end_date": end_date_str[:10],
        "gitlab_stats": gitlab_stats,
        "standup_stats": standup_stats,
        "generated_at": generated_at_dt.isoformat(),
    }

    # Save to db
    doc = GeneratedDocument(
        user_id=user.id,
        batch_id=user.batch_id,
        document_type="internship_summary",
        verification_code=verification_code,
        source_snapshot=snapshot,
        corpus_file_id=corpus_file_id,
        generated_at=generated_at_dt,
    )
    session.add(doc)
    session.flush()

    return {
        "verification_code": verification_code,
        "corpus_file_id": corpus_file_id,
        "document_type": "internship_summary",
        "generated_at": generated_at_dt.isoformat(),
    }
