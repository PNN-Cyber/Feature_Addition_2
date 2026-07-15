import re
from datetime import date

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import ForbiddenError
from internship_activity_tracker.application.faculty_certificate_service import (
    build_faculty_certificate_payload,
    generate_verification_code,
    issue_faculty_certificate,
    render_faculty_certificate_document,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorGroup, MentorGroupMember, User


@pytest.fixture()
def sqlite_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_build_faculty_certificate_payload_includes_required_fields() -> None:
    payload = build_faculty_certificate_payload(
        faculty_name="Dr. Asha Rao",
        batch_name="Summer 2026",
        assigned_intern_count=7,
        weekly_approval_count=12,
        site_visit_count=3,
        seminar_committee_count=2,
        verification_code="FAC-20260707-ABC123",
    )

    assert payload["faculty_name"] == "Dr. Asha Rao"
    assert payload["batch_name"] == "Summer 2026"
    assert payload["assigned_intern_count"] == 7
    assert payload["weekly_approval_count"] == 12
    assert payload["site_visit_count"] == 3
    assert payload["seminar_committee_count"] == 2
    assert payload["verification_code"] == "FAC-20260707-ABC123"


def test_generate_verification_code_matches_expected_pattern() -> None:
    code = generate_verification_code("2026-07-07")

    assert re.fullmatch(r"FAC-\d{8}-[A-Z0-9]{6}", code)


def test_issue_faculty_certificate_uses_tracked_counts(sqlite_session) -> None:
    admin = User(name="Admin", corpus_username="admin", role="admin")
    faculty = User(name="Dr. Asha Rao", corpus_username="asha", role="mentor")
    batch = Batch(name="Summer 2026", date="2026-06-01", start_date="2026-06-01", end_date="2026-07-31")
    intern_one = User(name="Intern One", corpus_username="intern1", role="intern", batch=batch)
    intern_two = User(name="Intern Two", corpus_username="intern2", role="intern", batch=batch)
    sqlite_session.add_all([admin, faculty, batch, intern_one, intern_two])
    sqlite_session.flush()

    group_one = MentorGroup(name="Group One", mentor_id=faculty.id, batch_id=batch.id, created_at=date(2026, 7, 1))
    group_two = MentorGroup(name="Group Two", mentor_id=faculty.id, batch_id=batch.id, created_at=date(2026, 7, 1))
    sqlite_session.add_all([group_one, group_two])
    sqlite_session.flush()
    sqlite_session.add_all(
        [
            MentorGroupMember(group_id=group_one.id, user_id=intern_one.id),
            MentorGroupMember(group_id=group_one.id, user_id=intern_two.id),
            MentorGroupMember(group_id=group_two.id, user_id=intern_one.id),
        ]
    )
    sqlite_session.execute(
        text("CREATE TABLE weekly_approvals (id INTEGER PRIMARY KEY, faculty_id INTEGER, batch_id INTEGER)")
    )
    sqlite_session.execute(
        text("CREATE TABLE faculty_site_visits (id INTEGER PRIMARY KEY, faculty_id INTEGER, batch_id INTEGER)")
    )
    sqlite_session.execute(
        text(
            "CREATE TABLE seminar_viva_committee_members (id INTEGER PRIMARY KEY, faculty_id INTEGER, batch_id INTEGER)"
        )
    )
    for table_name, count in (
        ("weekly_approvals", 3),
        ("faculty_site_visits", 2),
        ("seminar_viva_committee_members", 1),
    ):
        for _ in range(count):
            sqlite_session.execute(
                text(f"INSERT INTO {table_name} (faculty_id, batch_id) VALUES (:faculty_id, :batch_id)"),
                {"faculty_id": faculty.id, "batch_id": batch.id},
            )
    sqlite_session.commit()

    certificate = issue_faculty_certificate(sqlite_session, admin, faculty_user_id=faculty.id, batch_id=batch.id)

    assert certificate["document_type"] == "faculty_certificate"
    assert certificate["user_id"] == faculty.id
    assert certificate["batch_id"] == batch.id
    assert certificate["payload"]["assigned_intern_count"] == 2
    assert certificate["payload"]["weekly_approval_count"] == 3
    assert certificate["payload"]["site_visit_count"] == 2
    assert certificate["payload"]["seminar_committee_count"] == 1
    assert certificate["storage_url"] == f"/api/users/{faculty.id}/faculty-certificates/{certificate['id']}/download"

    html = render_faculty_certificate_document(sqlite_session, faculty, certificate["id"], faculty_user_id=faculty.id)
    assert "Faculty Appreciation Certificate" in html
    assert certificate["verification_code"] in html


def test_faculty_certificate_generation_is_not_self_service(sqlite_session) -> None:
    faculty = User(name="Dr. Asha Rao", corpus_username="asha", role="mentor")
    batch = Batch(name="Summer 2026", date="2026-06-01", start_date="2026-06-01", end_date="2026-07-31")
    sqlite_session.add_all([faculty, batch])
    sqlite_session.commit()

    with pytest.raises(ForbiddenError):
        issue_faculty_certificate(sqlite_session, faculty, faculty_user_id=faculty.id, batch_id=batch.id)
