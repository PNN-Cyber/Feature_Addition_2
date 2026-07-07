"""Internship Activity Summary Service.

Orchestrates existing tracked data into a readable, structured summary for an intern.

Architecture
────────────
1. Resolve intern and date range (date_of_joining → today)
2. Obtain GitLab totals by REUSING weekly_performance_service aggregation
3. Obtain worklog metrics (gracefully absent if #52 not merged)
4. Obtain standup metrics (gracefully absent without corpus_token)
5. Obtain current skills (gracefully absent if #50 not merged)
6. Obtain completed Activity Point entries (gracefully absent if #61 not merged)
7. Normalize into a typed SummaryContext dataclass
8. Render to a readable, structured Markdown-style text
9. Return as SummaryResult — ready to be stored via #64's generated_documents
   mechanism once that feature is merged.

Non-negotiable rule: DO NOT query GitLab directly.
All GitLab data comes from weekly_performance_service.aggregate_intern_data().

No new tables or migrations are required.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import User

# ── Import weekly_performance aggregation (required, non-negotiable) ──────────
from internship_activity_tracker.services.weekly_performance.aggregator import aggregate_intern_data

logger = logging.getLogger(__name__)

_IST = timezone(timedelta(hours=5, minutes=30))

# ── Optional model imports — degrade gracefully if feature branch not merged ──


def _try_import_worklog():
    """Return the WorkLog model class, or None if #52 is not yet merged."""
    try:
        from internship_activity_tracker.infrastructure.models import (
            WorkLog,  # type: ignore[attr-defined]  # noqa: PLC0415
        )

        return WorkLog
    except ImportError:
        return None
    except Exception:
        return None


def _try_import_skill():
    """Return the Skill model class, or None if #50 is not yet merged."""
    try:
        from internship_activity_tracker.infrastructure.models import (
            Skill,  # type: ignore[attr-defined]  # noqa: PLC0415
        )

        return Skill
    except ImportError:
        return None
    except Exception:
        return None


def _try_import_activity_point_entry():
    """Return the ActivityPointEntry model class, or None if #61 is not yet merged."""
    try:
        from internship_activity_tracker.infrastructure.models import (
            ActivityPointEntry,  # type: ignore[attr-defined]  # noqa: PLC0415
        )

        return ActivityPointEntry
    except ImportError:
        return None
    except Exception:
        return None


# ── Typed internal summary context ────────────────────────────────────────────


@dataclass
class GitLabSummary:
    """GitLab activity totals for the reporting period."""

    commits: int = 0
    merge_requests: int = 0
    issues: int = 0
    total_time_seconds: int = 0
    active_days: int = 0


@dataclass
class WorklogSummary:
    """Worklog submission metrics for the reporting period."""

    submitted: int = 0
    draft: int = 0
    approved: int = 0
    total_logged: int = 0
    available: bool = False  # False when #52 not merged


@dataclass
class StandupSummary:
    """Standup participation metrics for the reporting period."""

    days_with_data: int = 0
    upload_count: int = 0
    good_count: int = 0
    delayed_count: int = 0
    missing_count: int = 0
    available: bool = False  # False when corpus_token not provided


@dataclass
class SkillEntry:
    name: str
    proficiency: str | None = None


@dataclass
class SkillSummary:
    """Current self-reported skills."""

    skills: list[SkillEntry] = field(default_factory=list)
    available: bool = False  # False when #50 not merged


@dataclass
class ActivityPointSummary:
    """Completed Activity Point Programme entries."""

    completed_count: int = 0
    activity_keys: list[str] = field(default_factory=list)
    available: bool = False  # False when #61 not merged


@dataclass
class SummaryContext:
    """Normalized internal context passed to the narrative renderer."""

    # Intern identity
    intern_id: int = 0
    intern_name: str = ""
    corpus_username: str = ""
    gitlab_username: str = ""

    # Date range
    start_date: date = field(default_factory=date.today)
    end_date: date = field(default_factory=date.today)

    # Data sections
    gitlab: GitLabSummary = field(default_factory=GitLabSummary)
    worklog: WorklogSummary = field(default_factory=WorklogSummary)
    standup: StandupSummary = field(default_factory=StandupSummary)
    skills: SkillSummary = field(default_factory=SkillSummary)
    activity_points: ActivityPointSummary = field(default_factory=ActivityPointSummary)

    # Generation metadata
    generated_at: str = ""
    partial: bool = False  # True if any data source was unavailable


@dataclass
class SummaryResult:
    """The generated summary — content and metadata."""

    intern_name: str
    intern_id: int
    start_date: str
    end_date: str
    generated_at: str
    content: str  # Readable structured Markdown-style text
    context: dict[str, Any]  # Raw summary context for downstream processing
    document_type: str = "internship_summary"


# ── Data aggregation functions ────────────────────────────────────────────────


def _get_date_range(intern: User) -> tuple[date, date]:
    """Return (start_date, end_date) for the intern's reporting period.

    Priority:
    1. intern.date_of_joining (explicit per-intern joining date)
    2. intern.batch.start_date (batch-level start date)
    3. 90 days ago (safe fallback — logged as warning)

    End date is always today (IST).
    """
    today = date.today()

    start: date | None = None

    # Try explicit per-intern joining date
    if intern.date_of_joining:
        try:
            start = date.fromisoformat(str(intern.date_of_joining)[:10])
        except (ValueError, TypeError):
            logger.warning(
                "[ActivitySummary] Could not parse date_of_joining='%s' for user %d",
                intern.date_of_joining,
                intern.id,
            )

    # Try batch start date
    if start is None and intern.batch and intern.batch.start_date:
        try:
            start = date.fromisoformat(str(intern.batch.start_date)[:10])
        except (ValueError, TypeError):
            logger.warning(
                "[ActivitySummary] Could not parse batch.start_date='%s'",
                intern.batch.start_date,
            )

    # Last-resort fallback
    if start is None:
        start = today - timedelta(days=90)
        logger.warning(
            "[ActivitySummary] No joining/batch date found for user %d; using 90-day window",
            intern.id,
        )

    # Guard: start must not be in the future
    if start > today:
        start = today

    return start, today


def _aggregate_gitlab(
    intern: User,
    gitlab_client: Any,
    start: date,
    end: date,
) -> GitLabSummary:
    """Aggregate GitLab totals by reusing weekly_performance aggregate_intern_data.

    This function MUST NOT query GitLab directly.
    It calls aggregate_intern_data() which handles all GitLab fetching internally.
    """
    gitlab_username = (intern.gitlab_username or "").strip()
    if not gitlab_username:
        logger.info("[ActivitySummary] No gitlab_username for user %d — returning zero GitLab totals", intern.id)
        return GitLabSummary()

    if gitlab_client is None:
        logger.info(
            "[ActivitySummary] No gitlab_client available — returning zero GitLab totals for user %d", intern.id
        )
        return GitLabSummary()

    try:
        activity = aggregate_intern_data(
            gitlab_client,
            gitlab_username,
            corpus_uid=intern.corpus_username or "",
            intern_name=intern.name or "",
            start_date=start,
            end_date=end,
            global_username=intern.global_username,
            global_email=intern.global_email,
        )
    except Exception as exc:
        # Operational failure — log and raise; do NOT silently convert to zero activity
        logger.error("[ActivitySummary] GitLab aggregation failed for user %d: %s", intern.id, exc)
        raise

    total_commits = 0
    total_mrs = 0
    total_issues = 0
    total_time = 0
    active_days = 0

    # DailyData is a TypedDict — use dict-key access
    for day_data in activity.daily_data.values():
        gl = day_data["gitlab"]
        c = gl["commits"]
        m = gl["mrs"]
        i = gl["issues"]
        t = gl["time_spent_seconds"]
        total_commits += c
        total_mrs += m
        total_issues += i
        total_time += t
        if c + m + i > 0:
            active_days += 1

    return GitLabSummary(
        commits=total_commits,
        merge_requests=total_mrs,
        issues=total_issues,
        total_time_seconds=total_time,
        active_days=active_days,
    )


def _aggregate_worklogs(session: Session, intern: User, start: date, end: date) -> WorklogSummary:
    """Aggregate worklog metrics.

    Returns WorklogSummary with available=False if #52 is not merged.
    Returns valid (possibly-zero) metrics when the table exists.
    """
    WorkLog = _try_import_worklog()
    if WorkLog is None:
        return WorklogSummary(available=False)

    try:
        rows = session.scalars(
            select(WorkLog).where(  # type: ignore[arg-type]
                WorkLog.user_id == intern.id,  # type: ignore[union-attr]
                WorkLog.log_date >= start,  # type: ignore[union-attr]
                WorkLog.log_date <= end,  # type: ignore[union-attr]
            )
        ).all()
    except Exception as exc:
        logger.warning("[ActivitySummary] Worklog query failed for user %d: %s", intern.id, exc)
        return WorklogSummary(available=False)

    submitted = sum(1 for r in rows if r.status in ("submitted", "approved"))
    approved = sum(1 for r in rows if r.status == "approved")
    draft = sum(1 for r in rows if r.status == "draft")

    return WorklogSummary(
        submitted=submitted,
        draft=draft,
        approved=approved,
        total_logged=len(rows),
        available=True,
    )


def _aggregate_standups(
    intern: User,
    corpus_token: str | None,
    start: date,
    end: date,
) -> StandupSummary:
    """Aggregate standup submission metrics.

    Returns StandupSummary with available=False if corpus_token is not provided.
    We cannot query Corpus without an authenticated token — we never silently
    return zeros as if no standups exist.
    """
    if not corpus_token:
        return StandupSummary(available=False)

    corpus_username = (intern.corpus_username or "").strip()
    if not corpus_username:
        return StandupSummary(available=False)

    try:
        from internship_activity_tracker.infrastructure.corpus.client import CorpusClient  # noqa: PLC0415

        client = CorpusClient()
        client.token = corpus_token

        records = client.fetch_records(
            corpus_username,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
        )
        all_media = client.extract_all_media(records)

        # Count audio uploads in the standup window
        standup_uploads: list[dict[str, Any]] = []
        for bucket in all_media.values():
            for entry in bucket:
                media_type = (entry.get("media_type") or entry.get("type") or "").lower()
                if media_type in ("audio", "video"):
                    standup_uploads.append(entry)

        days_span = (end - start).days + 1

        date_keys_with_uploads: set[str] = set()
        for u in standup_uploads:
            raw = u.get("published_date") or u.get("created_at") or ""
            day_key = str(raw)[:10]
            if day_key:
                date_keys_with_uploads.add(day_key)

        return StandupSummary(
            days_with_data=min(len(date_keys_with_uploads), days_span),
            upload_count=len(standup_uploads),
            available=True,
        )
    except Exception as exc:
        logger.warning("[ActivitySummary] Standup data retrieval failed for user %d: %s", intern.id, exc)
        return StandupSummary(available=False)


def _aggregate_skills(session: Session, intern: User) -> SkillSummary:
    """Retrieve current self-reported skills.

    Returns SkillSummary with available=False if #50 is not merged.
    """
    Skill = _try_import_skill()
    if Skill is None:
        return SkillSummary(available=False)

    try:
        rows = session.scalars(
            select(Skill).where(Skill.user_id == intern.id)  # type: ignore[union-attr,arg-type]
        ).all()
    except Exception as exc:
        logger.warning("[ActivitySummary] Skill query failed for user %d: %s", intern.id, exc)
        return SkillSummary(available=False)

    return SkillSummary(
        skills=[SkillEntry(name=r.name, proficiency=r.proficiency) for r in rows],
        available=True,
    )


def _aggregate_activity_points(session: Session, intern: User) -> ActivityPointSummary:
    """Retrieve completed Activity Point entries.

    Returns ActivityPointSummary with available=False if #61 is not merged.
    Only counts entries with status == 'approved' (completed and verified).
    """
    ActivityPointEntry = _try_import_activity_point_entry()
    if ActivityPointEntry is None:
        return ActivityPointSummary(available=False)

    try:
        rows = session.scalars(
            select(ActivityPointEntry).where(  # type: ignore[arg-type]
                ActivityPointEntry.user_id == intern.id,  # type: ignore[union-attr]
                ActivityPointEntry.status == "approved",  # type: ignore[union-attr]
            )
        ).all()
    except Exception as exc:
        logger.warning("[ActivitySummary] ActivityPointEntry query failed for user %d: %s", intern.id, exc)
        return ActivityPointSummary(available=False)

    return ActivityPointSummary(
        completed_count=len(rows),
        activity_keys=sorted({r.activity_key for r in rows}),
        available=True,
    )


# ── Narrative renderer ────────────────────────────────────────────────────────


def _render_summary(ctx: SummaryContext) -> str:
    """Render the summary context into a readable, structured document.

    Output is Markdown-compatible structured text.
    Factual and restrained — no unsupported performance judgments.
    Optional sections appear only when their data is available.
    Zero values are phrased accurately, not omitted.
    """
    lines: list[str] = []

    # ── Title ─────────────────────────────────────────────────────────────────
    lines.append("# Internship Activity Summary")
    lines.append("")

    # ── Intern and period ─────────────────────────────────────────────────────
    lines.append(f"**Intern:** {ctx.intern_name}")
    if ctx.corpus_username:
        lines.append(f"**Corpus username:** {ctx.corpus_username}")
    if ctx.gitlab_username:
        lines.append(f"**GitLab username:** {ctx.gitlab_username}")
    lines.append(f"**Reporting period:** {ctx.start_date} to {ctx.end_date}")
    days_span = (ctx.end_date - ctx.start_date).days + 1
    lines.append(f"**Duration:** {days_span} day{'s' if days_span != 1 else ''}")
    lines.append(f"**Generated:** {ctx.generated_at}")
    lines.append("")

    # ── GitLab Activity ───────────────────────────────────────────────────────
    lines.append("## Development Activity (GitLab)")
    lines.append("")
    gl = ctx.gitlab
    lines.append(f"- **Commits:** {gl.commits}")
    lines.append(f"- **Merge Requests opened/updated:** {gl.merge_requests}")
    lines.append(f"- **Issues opened/updated:** {gl.issues}")
    if gl.total_time_seconds > 0:
        hours = gl.total_time_seconds // 3600
        minutes = (gl.total_time_seconds % 3600) // 60
        if hours > 0:
            time_str = f"{hours}h {minutes}m"
        else:
            time_str = f"{minutes}m"
        lines.append(f"- **Time logged on GitLab:** {time_str}")
    if gl.active_days > 0:
        lines.append(f"- **Active days with GitLab contributions:** {gl.active_days}")

    if gl.commits == 0 and gl.merge_requests == 0 and gl.issues == 0:
        lines.append("")
        lines.append(
            "*No GitLab activity was recorded for this period. "
            "This may reflect the intern having no linked GitLab account, "
            "or no contributions during the reporting window.*"
        )
    lines.append("")

    # ── Worklog ───────────────────────────────────────────────────────────────
    if ctx.worklog.available:
        lines.append("## Worklog Submission")
        lines.append("")
        wl = ctx.worklog
        lines.append(f"- **Total worklog entries logged:** {wl.total_logged}")
        lines.append(f"- **Submitted (including approved):** {wl.submitted}")
        lines.append(f"- **Approved:** {wl.approved}")
        if wl.draft > 0:
            lines.append(f"- **Remaining as draft:** {wl.draft}")
        if wl.total_logged == 0:
            lines.append("")
            lines.append("*No worklog entries were recorded for this period.*")
        lines.append("")

    # ── Standup ───────────────────────────────────────────────────────────────
    if ctx.standup.available:
        lines.append("## Standup Participation")
        lines.append("")
        st = ctx.standup
        lines.append(f"- **Total standup uploads:** {st.upload_count}")
        if st.days_with_data > 0:
            lines.append(f"- **Days with at least one standup submission:** {st.days_with_data}")
        if st.upload_count == 0:
            lines.append("")
            lines.append("*No standup audio submissions were recorded for this period.*")
        lines.append("")

    # ── Skills ────────────────────────────────────────────────────────────────
    if ctx.skills.available:
        lines.append("## Self-Reported Skills")
        lines.append("")
        sk = ctx.skills
        if sk.skills:
            lines.append(
                "The intern has reported the following skills on their profile "
                "(self-reported; not independently verified):"
            )
            lines.append("")
            for skill in sk.skills:
                if skill.proficiency:
                    lines.append(f"- {skill.name} *(proficiency: {skill.proficiency})*")
                else:
                    lines.append(f"- {skill.name}")
        else:
            lines.append("*No skills have been reported on the intern's profile.*")
        lines.append("")

    # ── Activity Points ───────────────────────────────────────────────────────
    if ctx.activity_points.available:
        lines.append("## Activity Point Programme")
        lines.append("")
        ap = ctx.activity_points
        if ap.completed_count > 0:
            lines.append(f"- **Completed and approved Activity Point entries:** {ap.completed_count}")
            if ap.activity_keys:
                lines.append(f"- **Activities participated in:** {', '.join(ap.activity_keys)}")
        else:
            lines.append("*No Activity Point entries have been approved for this intern.*")
        lines.append("")

    # ── Closing note ──────────────────────────────────────────────────────────
    lines.append("---")
    lines.append("")
    lines.append(
        "*This summary was generated automatically from data recorded in the "
        "Internship Work Tracker. All figures reflect the data available at the "
        "time of generation. The summary can be regenerated at any time to reflect "
        "the most current data.*"
    )

    return "\n".join(lines)


# ── Authorization ─────────────────────────────────────────────────────────────


def _authorize_summary_access(session: Session, actor: User, intern: User) -> None:
    """Raise ForbiddenError if actor may not access intern's summary.

    Allowed actors:
    - The intern themselves
    - Mentors with access to the intern's batch
    - Admins (unrestricted)
    """
    if actor.id == intern.id:
        return  # Intern accessing own summary

    if actor.role == "admin":
        return  # Admin has unrestricted access

    if actor.role == "mentor":
        if intern.batch_id is not None and can_access_batch(session, actor, intern.batch_id):
            return
        raise ForbiddenError(
            "You do not have access to this intern's batch. "
            "Only mentors assigned to the intern's batch can view their summary."
        )

    raise ForbiddenError("You are not authorized to view this intern's activity summary.")


# ── Public orchestration entry point ─────────────────────────────────────────


def generate_summary(
    session: Session,
    actor: User,
    intern_id: int,
    gitlab_client: Any | None = None,
    corpus_token: str | None = None,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> SummaryResult:
    """Generate an internship activity summary for the given intern.

    Parameters
    ----------
    session:
        SQLAlchemy session.
    actor:
        The user requesting the summary (authorization subject).
    intern_id:
        ID of the intern whose summary is to be generated.
    gitlab_client:
        An authenticated GitLab client. If None, GitLab section will show zeros
        and the operational reason is logged (NOT silently zeroed from a real failure).
    corpus_token:
        Corpus authentication token. If None, standup section is omitted.
    start_date:
        Override the start date. Defaults to intern's date_of_joining or batch start.
    end_date:
        Override the end date. Defaults to today.

    Returns
    -------
    SummaryResult with rendered content and raw context.
    """
    from datetime import datetime  # noqa: PLC0415

    # ── Resolve intern ────────────────────────────────────────────────────────
    intern = session.get(User, intern_id)
    if intern is None:
        raise NotFoundError(f"Intern with id={intern_id} not found.")

    if intern.role != "intern":
        raise ForbiddenError("Activity summaries can only be generated for interns.")

    # ── Authorization ─────────────────────────────────────────────────────────
    _authorize_summary_access(session, actor, intern)

    # ── Date range ────────────────────────────────────────────────────────────
    computed_start, computed_end = _get_date_range(intern)
    effective_start = start_date if start_date is not None else computed_start
    effective_end = end_date if end_date is not None else computed_end

    generated_at = datetime.now(tz=_IST).strftime("%Y-%m-%d %H:%M:%S IST")

    logger.info(
        "[ActivitySummary] Generating for intern=%d (%s) period=%s→%s actor=%d role=%s",
        intern.id,
        intern.corpus_username,
        effective_start,
        effective_end,
        actor.id,
        actor.role,
    )

    # ── Data aggregation ─────────────────────────────────────────────────────

    # GitLab totals — MUST use aggregate_intern_data, never query GitLab directly
    gitlab_summary = _aggregate_gitlab(intern, gitlab_client, effective_start, effective_end)

    # Worklog (gracefully absent if #52 not merged)
    worklog_summary = _aggregate_worklogs(session, intern, effective_start, effective_end)

    # Standup (gracefully absent without corpus_token)
    standup_summary = _aggregate_standups(intern, corpus_token, effective_start, effective_end)

    # Skills (gracefully absent if #50 not merged)
    skills_summary = _aggregate_skills(session, intern)

    # Activity Points (gracefully absent if #61 not merged)
    ap_summary = _aggregate_activity_points(session, intern)

    # ── Build context ─────────────────────────────────────────────────────────
    partial = not worklog_summary.available or not standup_summary.available
    ctx = SummaryContext(
        intern_id=intern.id,
        intern_name=intern.name or intern.corpus_username or f"Intern #{intern.id}",
        corpus_username=intern.corpus_username or "",
        gitlab_username=intern.gitlab_username or "",
        start_date=effective_start,
        end_date=effective_end,
        gitlab=gitlab_summary,
        worklog=worklog_summary,
        standup=standup_summary,
        skills=skills_summary,
        activity_points=ap_summary,
        generated_at=generated_at,
        partial=partial,
    )

    # ── Render narrative ──────────────────────────────────────────────────────
    content = _render_summary(ctx)

    # ── Build result ──────────────────────────────────────────────────────────
    # Raw context dict for downstream consumers (e.g. #64 generated_documents)
    context_dict: dict[str, Any] = {
        "intern_id": ctx.intern_id,
        "intern_name": ctx.intern_name,
        "corpus_username": ctx.corpus_username,
        "gitlab_username": ctx.gitlab_username,
        "start_date": str(ctx.start_date),
        "end_date": str(ctx.end_date),
        "generated_at": ctx.generated_at,
        "partial": ctx.partial,
        "gitlab": {
            "commits": ctx.gitlab.commits,
            "merge_requests": ctx.gitlab.merge_requests,
            "issues": ctx.gitlab.issues,
            "total_time_seconds": ctx.gitlab.total_time_seconds,
            "active_days": ctx.gitlab.active_days,
        },
        "worklog": {
            "available": ctx.worklog.available,
            "total_logged": ctx.worklog.total_logged,
            "submitted": ctx.worklog.submitted,
            "approved": ctx.worklog.approved,
            "draft": ctx.worklog.draft,
        },
        "standup": {
            "available": ctx.standup.available,
            "upload_count": ctx.standup.upload_count,
            "days_with_data": ctx.standup.days_with_data,
        },
        "skills": {
            "available": ctx.skills.available,
            "count": len(ctx.skills.skills),
            "names": [s.name for s in ctx.skills.skills],
        },
        "activity_points": {
            "available": ctx.activity_points.available,
            "completed_count": ctx.activity_points.completed_count,
            "activity_keys": ctx.activity_points.activity_keys,
        },
    }

    return SummaryResult(
        intern_name=ctx.intern_name,
        intern_id=ctx.intern_id,
        start_date=str(ctx.start_date),
        end_date=str(ctx.end_date),
        generated_at=ctx.generated_at,
        content=content,
        context=context_dict,
        document_type="internship_summary",
    )
