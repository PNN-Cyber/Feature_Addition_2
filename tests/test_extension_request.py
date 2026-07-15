from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import extension_request_service
from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import MentorBatch, User


@pytest.fixture()
def session():
    url = os.environ["DATABASE_URL"]
    engine = create_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _make_user(session, name, role, **kw):
    u = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(u)
    session.flush()
    return u


def _make_batch(session, admin, name, start_date="2025-06-01", end_date="2025-08-31"):
    return create_batch(session, admin, name=name, start_date=start_date, end_date=end_date)


def _give_batch_access(session, mentor, batch_id):
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch_id))
    session.flush()


class TestCreateExtensionRequest:
    def test_intern_creates_extension_request_success(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])

        payload = {
            "requested_weeks": 4,
            "sop": "I would like to complete my project feature.",
            "summary_document_id": 99,
        }
        res = extension_request_service.create_request(session, intern, payload)

        assert res["user_id"] == intern.id
        assert res["requested_weeks"] == 4
        assert res["current_end_date"] == "2025-08-31"
        assert res["requested_end_date"] == "2025-09-28"  # 2025-08-31 + 28 days
        assert res["summary_document_id"] == 99
        assert res["sop"] == "I would like to complete my project feature."
        assert res["status"] == "pending"

    def test_intern_creates_request_invalid_weeks(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])

        with pytest.raises(ConflictError, match="must be between 1 and 26"):
            extension_request_service.create_request(
                session, intern, {"requested_weeks": 27, "sop": "Valid", "summary_document_id": 1}
            )

        with pytest.raises(ConflictError, match="must be between 1 and 26"):
            extension_request_service.create_request(
                session, intern, {"requested_weeks": 0, "sop": "Valid", "summary_document_id": 1}
            )

    def test_non_intern_raises_forbidden(self, session):
        admin = _make_user(session, "Admin", "admin")
        with pytest.raises(ForbiddenError):
            extension_request_service.create_request(
                session, admin, {"requested_weeks": 4, "sop": "Valid", "summary_document_id": 1}
            )

    def test_missing_sop_raises_conflict(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])

        with pytest.raises(ConflictError, match="SOP is required"):
            extension_request_service.create_request(
                session, intern, {"requested_weeks": 4, "sop": "", "summary_document_id": 1}
            )

    def test_multiple_pending_requests_not_allowed(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])

        payload = {
            "requested_weeks": 4,
            "sop": "SOP 1",
            "summary_document_id": 99,
        }
        extension_request_service.create_request(session, intern, payload)

        with pytest.raises(ConflictError, match="already a pending extension request"):
            extension_request_service.create_request(session, intern, payload)


class TestReviewExtensionRequest:
    def test_mentor_approves_request_updates_user_extended_until(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])

        req_res = extension_request_service.create_request(
            session, intern, {"requested_weeks": 8, "sop": "Need more time", "summary_document_id": 100}
        )

        # Review request
        review_payload = {"action": "approve", "comments": "Approved for 8 weeks"}
        reviewed = extension_request_service.review_request(session, mentor, req_res["id"], review_payload)

        assert reviewed["status"] == "approved"
        assert reviewed["reviewed_by"] == mentor.id
        assert reviewed["comments"] == "Approved for 8 weeks"

        # Check target user extended_until
        assert intern.extended_until == reviewed["requested_end_date"]  # pyrefly: ignore [missing-attribute]
        assert intern.extended_until == "2025-10-26"  # 2025-08-31 + 56 days

    def test_mentor_rejects_request_does_not_update_user(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])

        req_res = extension_request_service.create_request(
            session, intern, {"requested_weeks": 8, "sop": "Need more time", "summary_document_id": 100}
        )

        # Review request
        review_payload = {"action": "reject", "comments": "Not approved"}
        reviewed = extension_request_service.review_request(session, mentor, req_res["id"], review_payload)

        assert reviewed["status"] == "rejected"
        assert intern.extended_until is None  # pyrefly: ignore [missing-attribute]

    def test_intern_cannot_review(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])

        req_res = extension_request_service.create_request(
            session, intern, {"requested_weeks": 8, "sop": "Need more time", "summary_document_id": 100}
        )

        with pytest.raises(ForbiddenError):
            extension_request_service.review_request(session, intern, req_res["id"], {"action": "approve"})


class TestListAndGetExtensionRequests:
    def test_list_requests_visibility(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch1 = _make_batch(session, admin, "Summer 2025")
        batch2 = _make_batch(session, admin, "Winter 2025")

        mentor = _make_user(session, "Mentor1", "mentor")
        _give_batch_access(session, mentor, batch1["id"])

        intern1 = _make_user(session, "Intern1", "intern", batch_id=batch1["id"])
        intern2 = _make_user(session, "Intern2", "intern", batch_id=batch2["id"])

        req1 = extension_request_service.create_request(
            session, intern1, {"requested_weeks": 4, "sop": "Intern 1", "summary_document_id": 1}
        )
        extension_request_service.create_request(
            session, intern2, {"requested_weeks": 6, "sop": "Intern 2", "summary_document_id": 2}
        )

        # Admin lists all
        admin_list = extension_request_service.list_requests(session, admin)
        assert len(admin_list) == 2

        # Mentor lists (should only see request in batch1)
        mentor_list = extension_request_service.list_requests(session, mentor)
        assert len(mentor_list) == 1
        assert mentor_list[0]["id"] == req1["id"]

        # Intern lists (should only see own)
        intern_list = extension_request_service.list_requests(session, intern1)
        assert len(intern_list) == 1
        assert intern_list[0]["id"] == req1["id"]

    def test_get_request_details_permissions(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch1 = _make_batch(session, admin, "Summer 2025")
        batch2 = _make_batch(session, admin, "Winter 2025")

        mentor = _make_user(session, "Mentor1", "mentor")
        _give_batch_access(session, mentor, batch1["id"])

        intern1 = _make_user(session, "Intern1", "intern", batch_id=batch1["id"])
        intern2 = _make_user(session, "Intern2", "intern", batch_id=batch2["id"])

        req1 = extension_request_service.create_request(
            session, intern1, {"requested_weeks": 4, "sop": "Intern 1", "summary_document_id": 1}
        )

        # Intern 1 can view own
        assert extension_request_service.get_request(session, intern1, req1["id"])["id"] == req1["id"]

        # Intern 2 cannot view Intern 1's
        with pytest.raises(ForbiddenError):
            extension_request_service.get_request(session, intern2, req1["id"])

        # Mentor (with access to batch1) can view
        assert extension_request_service.get_request(session, mentor, req1["id"])["id"] == req1["id"]
