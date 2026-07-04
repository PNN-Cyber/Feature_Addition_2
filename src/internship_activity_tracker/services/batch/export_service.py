"""
Export service for generating CSV and Excel reports from batch compliance data.
No Streamlit dependencies - can be used in any context.
"""

import csv
import io
import os
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from internship_activity_tracker.application import batch_service
from internship_activity_tracker.infrastructure.models import User


def reports_to_csv(rows):
    """Convert a list of per-project summary dicts into CSV string.

    Args:
        rows: List of project report dicts

    Returns:
        CSV content as string
    """
    output = io.StringIO()
    writer = csv.writer(output)
    headers = [
        "project_id",
        "path",
        "branch",
        "python_count",
        "js_count",
        "common_requirements",
        "project_files",
        "tech_files",
        "license_status",
        "license_valid",
        "readme_status",
        "readme_notes",
    ]
    writer.writerow(headers)

    for r in rows:
        writer.writerow(
            [
                r.get("project_id"),
                r.get("path"),
                r.get("branch"),
                r.get("python_count"),
                r.get("js_count"),
                ";".join([os.path.basename(p) for p in r.get("common_requirements", [])]),
                ";".join([os.path.basename(p) for p in r.get("project_files", [])]),
                ";".join([os.path.basename(p) for p in r.get("tech_files", [])]),
                r.get("license_status"),
                r.get("license_valid"),
                r.get("readme_status"),
                ";".join(
                    r.get("readme_notes", [])
                    if isinstance(r.get("readme_notes"), list)
                    else ([r.get("readme_notes")] if r.get("readme_notes") else [])
                ),
            ]
        )

    return output.getvalue()


def prepare_export_data(results):
    """Prepare export data from batch results.

    Args:
        results: List of project compliance results

    Returns:
        List of rows suitable for export
    """
    return results


def reports_to_excel(rows):
    """Return Excel bytes for rows using pandas.

    Chooses an available engine (openpyxl or xlsxwriter).

    Args:
        rows: List of project report dicts

    Returns:
        Excel file content as bytes

    Raises:
        RuntimeError: If pandas or Excel engine is unavailable
    """
    try:
        from io import BytesIO

        import pandas as pd
    except Exception as e:
        raise RuntimeError(
            "pandas is required to generate Excel files. Install with: pip install pandas openpyxl"
        ) from e

    df_rows = []
    for r in rows:
        df_rows.append(
            {
                "project_id": r.get("project_id"),
                "path": r.get("path"),
                "branch": r.get("branch"),
                "python_count": r.get("python_count"),
                "js_count": r.get("js_count"),
                "common_requirements": ";".join([os.path.basename(p) for p in r.get("common_requirements", [])]),
                "project_files": ";".join([os.path.basename(p) for p in r.get("project_files", [])]),
                "tech_files": ";".join([os.path.basename(p) for p in r.get("tech_files", [])]),
                "license_status": r.get("license_status"),
                "license_valid": r.get("license_valid"),
                "readme_status": r.get("readme_status"),
                "readme_notes": ";".join(
                    r.get("readme_notes", [])
                    if isinstance(r.get("readme_notes"), list)
                    else ([r.get("readme_notes")] if r.get("readme_notes") else [])
                ),
            }
        )
    df = pd.DataFrame(df_rows)

    # Check available engines
    openpyxl_available = False
    xlsxwriter_available = False

    try:
        import openpyxl  # noqa: F401

        openpyxl_available = True
    except Exception:
        pass

    try:
        import xlsxwriter  # noqa: F401

        xlsxwriter_available = True
    except Exception:
        pass

    # Choose an available engine
    engine = None
    if openpyxl_available:
        engine = "openpyxl"
    elif xlsxwriter_available:
        engine = "xlsxwriter"

    if engine is None:
        raise RuntimeError(
            "No Excel writer available (openpyxl or xlsxwriter). Install with: pip install openpyxl or pip install xlsxwriter"
        )

    buf = BytesIO()
    try:
        # Use ExcelWriter context manager for proper file closure and flushing
        with pd.ExcelWriter(buf, engine=engine) as writer:
            df.to_excel(writer, index=False, sheet_name="Compliance Report")
    except Exception as e:
        raise RuntimeError(f"Failed to generate Excel file using engine '{engine}': {e}") from e

    buf.seek(0)
    return buf.getvalue()


PERFORMANCE_EXPORT_HEADERS = [
    "Name",
    "Corpus username",
    "GitLab username",
    "Team",
    "Batch",
    "Total commits",
    "MRs opened",
    "MRs merged",
    "Issues closed",
    "Total corpus audio contributions",
    "Total time logged (hours)",
    "Standup submission rate (%)",
    "Average MR description quality score",
    "Leaderboard score",
]


@dataclass(frozen=True)
class BatchPerformanceExport:
    csv_content: str
    filename: str


def _parse_export_date(value: str | None, field_name: str) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{field_name} must be a valid ISO date string (YYYY-MM-DD).",
        ) from exc


def _sanitize_filename_part(value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    clean = clean.strip("._-")
    return clean or "batch"


def _numeric(value: Any, *, decimal_places: int | None = None) -> int | str:
    if value is None:
        value = 0
    if decimal_places is None:
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0
    try:
        number = Decimal(str(value))
    except Exception:
        number = Decimal("0")
    quantized = number.quantize(Decimal("1") if decimal_places == 0 else Decimal(f"1.{'0' * decimal_places}"))
    text = format(quantized, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _zero_metrics() -> dict[str, int | str]:
    return {
        "total_commits": 0,
        "mrs_opened": 0,
        "mrs_merged": 0,
        "issues_closed": 0,
        "total_corpus_audio_contributions": 0,
        "total_time_logged_hours": "0",
        "standup_submission_rate": "0",
        "average_mr_description_quality_score": "0",
        "leaderboard_score": 0,
    }


def _load_performance_metrics(
    session,
    intern_ids: list[int],
    *,
    start_date: date | None,
    end_date: date | None,
) -> dict[int, dict[str, Any]]:
    """Load stored activity metrics for the selected interns.

    The current schema does not include persistent activity metric tables; GitLab
    and Corpus activity endpoints fetch live data and keep only request/session
    caches. This function is intentionally the database aggregation boundary so a
    future stored metrics table can be wired in here without changing the CSV
    contract or endpoint behavior.
    """
    _ = (session, intern_ids, start_date, end_date)
    return {}


def _build_performance_rows(
    interns: list[User],
    *,
    metrics_by_user_id: dict[int, dict[str, Any]],
    batch_name: str,
) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for intern in interns:
        metrics = {**_zero_metrics(), **metrics_by_user_id.get(intern.id, {})}
        rows.append(
            [
                intern.name or "",
                intern.corpus_username or "",
                intern.gitlab_username or "",
                intern.team.name if intern.team else "",
                batch_name,
                _numeric(metrics.get("total_commits")),
                _numeric(metrics.get("mrs_opened")),
                _numeric(metrics.get("mrs_merged")),
                _numeric(metrics.get("issues_closed")),
                _numeric(metrics.get("total_corpus_audio_contributions")),
                _numeric(metrics.get("total_time_logged_hours"), decimal_places=2),
                _numeric(metrics.get("standup_submission_rate"), decimal_places=2),
                _numeric(metrics.get("average_mr_description_quality_score"), decimal_places=2),
                _numeric(metrics.get("leaderboard_score")),
            ]
        )
    return rows


def performance_rows_to_csv(rows: list[list[Any]]) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(PERFORMANCE_EXPORT_HEADERS)
    writer.writerows(rows)
    return output.getvalue()


def build_batch_performance_export(
    session,
    actor: User,
    batch_id: int,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
) -> BatchPerformanceExport:
    start = _parse_export_date(start_date, "start_date")
    end = _parse_export_date(end_date, "end_date")
    if start and end and start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date must be on or before end_date.",
        )

    batch = batch_service.get_batch(session, actor, batch_id)
    interns = session.scalars(
        select(User)
        .options(selectinload(User.team))
        .where(User.batch_id == batch_id, User.role == "intern")
        .order_by(User.name, User.corpus_username)
    ).all()

    metrics = _load_performance_metrics(
        session,
        [intern.id for intern in interns],
        start_date=start,
        end_date=end,
    )
    rows = _build_performance_rows(interns, metrics_by_user_id=metrics, batch_name=batch.name)
    filename = f"{_sanitize_filename_part(batch.name)}_performance_{date.today().isoformat()}.csv"
    return BatchPerformanceExport(csv_content=performance_rows_to_csv(rows), filename=filename)
