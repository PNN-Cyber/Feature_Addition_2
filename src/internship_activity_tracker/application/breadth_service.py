from __future__ import annotations

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.moodle_service import _training_course_ids
from internship_activity_tracker.infrastructure.gitlab.users import get_user_profile_combined_async
from internship_activity_tracker.infrastructure.models import User


def _resolve_target_user(session, actor: User, user_id: int | None) -> User:
    """Shared permission check for all breadth metrics: self / mentor-with-batch-access / admin."""
    target_id = actor.id if user_id is None else user_id
    if target_id == actor.id:
        return actor
    target = session.get(User, target_id)
    if target is None:
        raise NotFoundError(f"User {target_id} not found.")
    if actor.role == "admin":
        return target
    if actor.role == "mentor" and target.batch_id is not None and can_access_batch(session, actor, target.batch_id):
        return target
    raise ForbiddenError("You do not have access to this user's breadth metrics.")


# ── Org-activity breadth (#109) ────────────────────────────────────────────────


def _count_hackathon_participations(session, user_id: int) -> int:
    # ponytail: hackathons (#29-#32) aren't implemented in this codebase yet —
    # always 0 until that table/service exists. Swap for a real query then.
    return 0


def _distinct_activity_point_keys(session, user_id: int) -> list[str]:
    # ponytail: the Activity Point Programme (#61's activity_point_entries)
    # doesn't exist yet — always empty until that table exists.
    return []


def get_org_activity_breadth(session, actor: User, user_id: int | None = None) -> dict:
    """distinct_org_activities_participated — hackathon submissions + distinct
    Activity Point Programme activity_key entries (issue #109).

    Pure aggregation over #29-#32 (hackathons) and #61 (Activity Point
    Programme) — both currently unbuilt, so this returns zero/empty until
    they land. The aggregation shape and endpoint are ready for real data.
    """
    target = _resolve_target_user(session, actor, user_id)
    hackathon_count = _count_hackathon_participations(session, target.id)
    activity_keys = _distinct_activity_point_keys(session, target.id)

    return {
        "user_id": target.id,
        "hackathon_participations": hackathon_count,
        "distinct_activity_keys": activity_keys,
        "distinct_org_activities_participated": hackathon_count + len(activity_keys),
    }


# ── Code breadth (#106) ────────────────────────────────────────────────────────


def get_code_breadth(
    session, actor: User, gl_client, user_id: int | None = None, primary_project_ids: list[int] | None = None
) -> dict:
    """distinct_projects_contributed_to — GitLab projects contributed to beyond the
    primary team project(s), reusing the existing contributedProjects/projectMemberships
    GraphQL query (no new GitLab integration). "Primary" projects are caller-supplied,
    the same way /batches/resolve-projects already works — there is no stored
    project_id on Batch/Team to resolve them from automatically.
    """
    target = _resolve_target_user(session, actor, user_id)
    if not target.gitlab_username:
        raise ConflictError("User has no GitLab username on file.")

    _, projects_dict, _ = gl_client._run_sync(get_user_profile_combined_async(gl_client, target.gitlab_username))
    primary_ids = set(primary_project_ids or [])
    # "contributed" already excludes the intern's own personal/profile namespace projects.
    beyond_primary = [p for p in projects_dict.get("contributed", []) if p.get("id") not in primary_ids]

    return {
        "user_id": target.id,
        "distinct_projects_contributed_to": len(beyond_primary),
        "projects": [{"id": p.get("id"), "name": p.get("name_with_namespace")} for p in beyond_primary],
    }


# ── Corpus breadth (#107) ───────────────────────────────────────────────────────


def get_corpus_breadth(
    session, actor: User, corpus_client, user_id: int | None = None, since: str | None = None, until: str | None = None
) -> dict:
    """distinct_corpus_content_categories — Corpus content-type variety beyond
    standup-audio, reusing the existing fetch_records/extract_all_media pair
    (the same data get_user_corpus_files already fetches — no new API calls).
    Standup entries are excluded via the "Stand-Up" category id, the same
    identity standup_service.py already resolves records against.
    """
    target = _resolve_target_user(session, actor, user_id)

    records = corpus_client.fetch_records(target.corpus_username, start_date=since, end_date=until)
    try:
        standup_category_id = corpus_client.resolve_standup_category_ids().get("Stand-Up")
    except Exception:
        standup_category_id = None

    if standup_category_id:
        non_standup_records = [r for r in records if standup_category_id not in (r.get("category_ids") or [])]
    else:
        non_standup_records = records

    buckets = corpus_client.extract_all_media(non_standup_records)
    categories = sorted(name for name, items in buckets.items() if items)

    return {
        "user_id": target.id,
        "distinct_corpus_content_categories": len(categories),
        "categories": categories,
    }


# ── Learning breadth (#108) ─────────────────────────────────────────────────────


def get_learning_breadth(session, actor: User, moodle_client, user_id: int | None = None) -> dict:
    """distinct_courses_beyond_required — Moodle courses enrolled in beyond
    MOODLE_TRAINING_COURSE_IDS, reusing MoodleClient.get_enrolled_courses (#58) —
    no new Moodle integration.
    """
    target = _resolve_target_user(session, actor, user_id)
    emails = [e for e in (target.email, target.global_email) if e]
    if not emails:
        raise ConflictError("User has no email on file to resolve a Moodle account.")

    moodle_user = None
    for email in emails:
        moodle_user = moodle_client.get_user_by_email(email)
        if moodle_user is not None:
            break
    if moodle_user is None:
        raise NotFoundError("No Moodle account found for this user's email(s).")

    required_ids = _training_course_ids()
    enrolled = moodle_client.get_enrolled_courses(moodle_user["id"])
    beyond_required = [c for c in enrolled if c.get("id") not in required_ids]

    return {
        "user_id": target.id,
        "distinct_courses_beyond_required": len(beyond_required),
        "courses": [{"course_id": c.get("id"), "course_name": c.get("fullname", "")} for c in beyond_required],
    }


# ── Combined score (#105) ───────────────────────────────────────────────────────


def get_combined_breadth(
    session,
    actor: User,
    *,
    user_id: int | None = None,
    gl_client=None,
    corpus_client=None,
    moodle_client=None,
    primary_project_ids: list[int] | None = None,
) -> dict:
    """contribution_breadth_score — sums all 4 dimensions. Descriptive, not a
    target to game (per the issue) — a human still weighs these, this just
    surfaces the counts. gl_client/corpus_client/moodle_client are each
    optional: a missing integration degrades that dimension to 0 rather than
    failing the whole combined score.
    """
    target = _resolve_target_user(session, actor, user_id)

    code_count = 0
    if gl_client is not None and target.gitlab_username:
        try:
            code_count = get_code_breadth(session, actor, gl_client, target.id, primary_project_ids)[
                "distinct_projects_contributed_to"
            ]
        except Exception:
            code_count = 0

    corpus_count = 0
    if corpus_client is not None:
        try:
            corpus_count = get_corpus_breadth(session, actor, corpus_client, target.id)[
                "distinct_corpus_content_categories"
            ]
        except Exception:
            corpus_count = 0

    learning_count = 0
    if moodle_client is not None:
        try:
            learning_count = get_learning_breadth(session, actor, moodle_client, target.id)[
                "distinct_courses_beyond_required"
            ]
        except Exception:
            learning_count = 0

    org_count = get_org_activity_breadth(session, actor, target.id)["distinct_org_activities_participated"]

    return {
        "user_id": target.id,
        "code_breadth": code_count,
        "corpus_breadth": corpus_count,
        "learning_breadth": learning_count,
        "org_activity_breadth": org_count,
        "contribution_breadth_score": code_count + corpus_count + learning_count + org_count,
    }
