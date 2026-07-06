from __future__ import annotations

from datetime import datetime, timezone

import dateutil.parser
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.gitlab import comments as gitlab_comments
from internship_activity_tracker.infrastructure.gitlab.commits import _is_commit_match, _resolve_identity
from internship_activity_tracker.infrastructure.models import KnowledgeSharingEvent, TeamMembership, User

# ponytail: standup_mention and worklog_mention are valid source_type values (so
# rows can be inserted once the underlying data exists) but have no detector here.
# standup records carry no free-text field (audio isn't transcribed) and worklogs
# (#52) doesn't exist anywhere in this codebase yet — there is nothing to mine.
DOC_FILENAMES = gitlab_comments.DOC_FILENAMES


def _event_to_dict(event: KnowledgeSharingEvent) -> dict:
    return {
        "id": event.id,
        "helper_user_id": event.helper_user_id,
        "helper_name": event.helper.name if event.helper else "",
        "recipient_user_id": event.recipient_user_id,
        "recipient_name": event.recipient.name if event.recipient else "",
        "source_type": event.source_type,
        "reference": event.reference or "",
        "note": event.note or "",
        "detected_at": event.detected_at.isoformat(),
    }


def _were_ever_teammates(session: Session, user_a_id: int, user_b_id: int) -> bool:
    a_teams = set(session.scalars(select(TeamMembership.team_id).where(TeamMembership.user_id == user_a_id)).all())
    if not a_teams:
        return False
    b_teams = set(
        session.scalars(
            select(TeamMembership.team_id).where(
                TeamMembership.user_id == user_b_id, TeamMembership.team_id.in_(a_teams)
            )
        ).all()
    )
    return bool(b_teams)


def give_peer_kudos(session: Session, actor: User, recipient_user_id: int, note: str) -> dict:
    if recipient_user_id == actor.id:
        raise ConflictError("You cannot give yourself kudos.")
    recipient = session.get(User, recipient_user_id)
    if recipient is None:
        raise NotFoundError(f"User {recipient_user_id} not found.")
    if not _were_ever_teammates(session, actor.id, recipient_user_id):
        raise ForbiddenError("You can only give kudos to a current or former teammate.")
    note = (note or "").strip()
    if not note:
        raise ConflictError("A kudos note is required.")

    event = KnowledgeSharingEvent(
        helper_user_id=actor.id,
        recipient_user_id=recipient_user_id,
        source_type="peer_kudos",
        note=note,
        detected_at=datetime.now(timezone.utc),
    )
    session.add(event)
    session.flush()
    return _event_to_dict(_load_event(session, event.id))


def _load_event(session: Session, event_id: int) -> KnowledgeSharingEvent:
    event = session.scalar(
        select(KnowledgeSharingEvent)
        .options(selectinload(KnowledgeSharingEvent.helper), selectinload(KnowledgeSharingEvent.recipient))
        .where(KnowledgeSharingEvent.id == event_id)
    )
    if event is None:
        raise NotFoundError("Knowledge-sharing event not found.")
    return event


def list_events(
    session: Session,
    actor: User,
    *,
    user_id: int | None = None,
    direction: str | None = None,
    source_type: str | None = None,
) -> list[dict]:
    if user_id is not None and actor.role == "intern" and user_id != actor.id:
        raise ForbiddenError("You can only view your own knowledge-sharing events.")
    target_user_id = user_id if user_id is not None else (actor.id if actor.role == "intern" else None)

    query = select(KnowledgeSharingEvent).options(
        selectinload(KnowledgeSharingEvent.helper), selectinload(KnowledgeSharingEvent.recipient)
    )
    if target_user_id is not None:
        if direction == "given":
            query = query.where(KnowledgeSharingEvent.helper_user_id == target_user_id)
        elif direction == "received":
            query = query.where(KnowledgeSharingEvent.recipient_user_id == target_user_id)
        else:
            query = query.where(
                (KnowledgeSharingEvent.helper_user_id == target_user_id)
                | (KnowledgeSharingEvent.recipient_user_id == target_user_id)
            )
    if source_type is not None:
        query = query.where(KnowledgeSharingEvent.source_type == source_type)
    query = query.order_by(KnowledgeSharingEvent.detected_at.desc())

    rows = session.scalars(query).all()
    return [_event_to_dict(row) for row in rows]


def _parse_gitlab_datetime(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    return dateutil.parser.isoparse(value)


def _insert_event_if_new(
    session: Session,
    *,
    helper_user_id: int,
    recipient_user_id: int | None,
    source_type: str,
    reference: str,
    detected_at: datetime,
) -> bool:
    stmt = (
        pg_insert(KnowledgeSharingEvent)
        .values(
            helper_user_id=helper_user_id,
            recipient_user_id=recipient_user_id,
            source_type=source_type,
            reference=reference,
            detected_at=detected_at,
        )
        .on_conflict_do_nothing(index_elements=["helper_user_id", "source_type", "reference"])
        .returning(KnowledgeSharingEvent.id)
    )
    # rowcount is unreliable for ON CONFLICT DO NOTHING with psycopg (-1) — check RETURNING instead.
    result = session.execute(stmt)
    return result.first() is not None


def _record_comment_event(
    session: Session,
    note: dict,
    source_type: str,
    project_id: int,
    noteable_iid: int,
    users_by_gitlab_username: dict[str, User],
) -> int:
    author_username = ((note.get("author") or {}).get("username") or "").lower()
    helper = users_by_gitlab_username.get(author_username)
    if helper is None:
        return 0  # commenter isn't a tracked intern/mentor

    recipient = None
    for mentioned in gitlab_comments.extract_mentions(note.get("body") or ""):
        candidate = users_by_gitlab_username.get(mentioned)
        if candidate is not None and candidate.id != helper.id:
            recipient = candidate
            break

    reference = f"gitlab:project={project_id}:{source_type}:{noteable_iid}:note={note.get('id')}"
    inserted = _insert_event_if_new(
        session,
        helper_user_id=helper.id,
        recipient_user_id=recipient.id if recipient else None,
        source_type=source_type,
        reference=reference,
        detected_at=_parse_gitlab_datetime(note.get("created_at")),
    )
    return 1 if inserted else 0


def _user_identity_dict(user: User) -> dict:
    return {
        "username": user.gitlab_username or "",
        "name": user.name or "",
        "global_username": user.global_username or "",
        "global_email": user.global_email or "",
        "email": user.email or "",
    }


def _record_doc_edit(session: Session, commit: dict, project_id: int, filename: str, candidates: list[User]) -> int:
    author_name = (commit.get("author_name") or "").lower()
    author_email = (commit.get("author_email") or "").lower()
    helper = None
    for candidate in candidates:
        api_username, display_name, global_username, global_email, email_local = _resolve_identity(
            _user_identity_dict(candidate)
        )
        if _is_commit_match(
            api_username, display_name, global_username, global_email, email_local, author_name, author_email
        ):
            helper = candidate
            break
    if helper is None:
        return 0

    reference = f"gitlab:project={project_id}:shared_doc_edit:{filename}:sha={commit.get('id')}"
    inserted = _insert_event_if_new(
        session,
        helper_user_id=helper.id,
        recipient_user_id=None,
        source_type="shared_doc_edit",
        reference=reference,
        detected_at=_parse_gitlab_datetime(commit.get("created_at")),
    )
    return 1 if inserted else 0


def detect_events(
    session: Session,
    gl_client,
    actor: User,
    *,
    project_ids: list[int],
    since: str | None = None,
    until: str | None = None,
) -> dict:
    """Mentor/admin-triggered on-demand mining of comment mentions and doc edits.

    No background job/cron infra exists in this codebase — mirrors POST
    /standup/refresh's on-demand, request/response-only pattern.
    """
    if actor.role not in ("mentor", "admin"):
        raise ForbiddenError("Only mentors and admins can trigger detection.")

    tracked_users = list(session.scalars(select(User).where(User.gitlab_username.is_not(None))).all())
    users_by_gitlab_username = {(u.gitlab_username or "").lower(): u for u in tracked_users}

    created = 0
    for project_id in project_ids:
        for mr in gitlab_comments.fetch_project_merge_requests(gl_client, project_id, since, until):
            for note in gitlab_comments.fetch_mr_comments(gl_client, project_id, mr["iid"]):
                created += _record_comment_event(
                    session, note, "mr_comment", project_id, mr["iid"], users_by_gitlab_username
                )
        for issue in gitlab_comments.fetch_project_issues(gl_client, project_id, since, until):
            for note in gitlab_comments.fetch_issue_comments(gl_client, project_id, issue["iid"]):
                created += _record_comment_event(
                    session, note, "issue_comment", project_id, issue["iid"], users_by_gitlab_username
                )
        for filename in DOC_FILENAMES:
            for commit in gitlab_comments.fetch_doc_edit_commits(gl_client, project_id, filename, since, until):
                created += _record_doc_edit(session, commit, project_id, filename, tracked_users)

    session.flush()
    return {"created": created}
