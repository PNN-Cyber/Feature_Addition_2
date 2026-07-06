from __future__ import annotations

import csv
import io
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import NotFoundError
from internship_activity_tracker.infrastructure.models import Hackathon, HackathonSubmission


def _serialize_submission(submission: HackathonSubmission, rank: int) -> dict[str, Any]:
    return {
        "id": submission.id,
        "team_name": submission.team_name,
        "submission_title": submission.submission_title,
        "submission_link": submission.submission_link,
        "submitted_at": submission.submitted_at,
        "innovation": submission.innovation,
        "impact": submission.impact,
        "feasibility": submission.feasibility,
        "presentation": submission.presentation,
        "total_score": submission.total_score,
        "rank": rank,
    }


def get_hackathon_detail(
    session: Session, hackathon_id: int, *, sort_by: str = "score", descending: bool = True
) -> dict[str, Any]:
    hackathon = session.get(Hackathon, hackathon_id)
    if hackathon is None:
        raise NotFoundError("Hackathon not found.")

    query = select(HackathonSubmission).where(HackathonSubmission.hackathon_id == hackathon_id)
    submissions = list(session.scalars(query).all())

    for submission in submissions:
        submission.total_score = (
            (submission.innovation or 0)
            + (submission.impact or 0)
            + (submission.feasibility or 0)
            + (submission.presentation or 0)
        )

    if sort_by == "team_name":
        submissions.sort(key=lambda item: (item.team_name or "").lower(), reverse=descending)
    elif sort_by == "date":
        submissions.sort(key=lambda item: item.submitted_at or "", reverse=descending)
    else:
        submissions.sort(key=lambda item: item.total_score or 0, reverse=descending)

    ranked_submissions = []
    for index, submission in enumerate(submissions, start=1):
        ranked_submissions.append(_serialize_submission(submission, index))

    return {
        "id": hackathon.id,
        "name": hackathon.name,
        "start_date": hackathon.start_date,
        "end_date": hackathon.end_date,
        "status": hackathon.status,
        "submission_count": len(ranked_submissions),
        "submissions": ranked_submissions,
    }


def export_hackathon_submissions_csv(
    session: Session, hackathon_id: int, *, sort_by: str = "score", descending: bool = True
) -> str:
    detail = get_hackathon_detail(session, hackathon_id, sort_by=sort_by, descending=descending)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "team_name",
            "submission_title",
            "total_score",
            "submission_link",
            "submitted_at",
            "innovation",
            "impact",
            "feasibility",
            "presentation",
            "rank",
        ]
    )
    for submission in detail["submissions"]:
        writer.writerow(
            [
                submission["team_name"],
                submission["submission_title"],
                submission["submission_link"],
                submission["submitted_at"],
                submission["innovation"],
                submission["impact"],
                submission["feasibility"],
                submission["presentation"],
                submission["total_score"],
                submission["rank"],
            ]
        )
    return output.getvalue()
