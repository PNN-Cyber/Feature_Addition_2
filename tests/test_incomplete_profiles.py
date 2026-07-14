import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import user_service
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, User

pytestmark = pytest.mark.usefixtures("session")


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


def test_list_incomplete_profiles_uses_corpus_profile_when_available(session):
    batch = Batch(name="Batch A")
    session.add(batch)
    session.flush()

    admin = User(name="Admin User", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    intern = User(name="Intern User", corpus_username="intern", role="intern", batch_id=batch.id)
    session.add(intern)
    session.flush()

    results = user_service.list_incomplete_profiles(
        session,
        admin,
    )

    assert len(results) == 1
    assert results[0]["user"]["id"] == intern.id
    assert "GitLab Username" in results[0]["missing_fields"]


def test_list_incomplete_profiles_excludes_complete_profiles(session):
    batch = Batch(name="Batch B")
    session.add(batch)
    session.flush()

    admin = User(name="Admin User", corpus_username="admin2", role="admin")
    session.add(admin)
    session.flush()

    # User with all required fields filled
    complete_intern = User(
        name="Complete User",
        corpus_username="complete",
        role="intern",
        batch_id=batch.id,
        email="complete@example.com",
        institution_id="INST001",
        institution_name="Test University",
        gitlab_username="complete_gl",
        global_username="complete_gh",
        global_email="complete@gmail.com",
        date_of_joining="2025-06-01",
    )
    session.add(complete_intern)
    session.flush()

    results = user_service.list_incomplete_profiles(session, admin)

    # Should not include the complete user
    assert len(results) == 0


def test_list_incomplete_profiles_filters_by_batch(session):
    batch_a = Batch(name="Batch A")
    batch_b = Batch(name="Batch B")
    session.add_all([batch_a, batch_b])
    session.flush()

    admin = User(name="Admin User", corpus_username="admin3", role="admin")
    session.add(admin)
    session.flush()

    intern_a = User(
        name="Intern A",
        corpus_username="intern_a",
        role="intern",
        batch_id=batch_a.id,
    )
    intern_b = User(
        name="Intern B",
        corpus_username="intern_b",
        role="intern",
        batch_id=batch_b.id,
    )
    session.add_all([intern_a, intern_b])
    session.flush()

    # Filter by batch_a only
    results = user_service.list_incomplete_profiles(session, admin, batch_ids=[batch_a.id])

    assert len(results) == 1
    assert results[0]["user"]["id"] == intern_a.id


def test_list_incomplete_profiles_non_admin_raises(session):
    batch = Batch(name="Batch C")
    session.add(batch)
    session.flush()

    non_admin = User(name="Regular User", corpus_username="regular", role="intern", batch_id=batch.id)
    session.add(non_admin)
    session.flush()

    with pytest.raises(user_service.ForbiddenError, match="Only admins and mentors can view incomplete profiles"):
        user_service.list_incomplete_profiles(session, non_admin)


def test_list_incomplete_profiles_mentor_sees_only_assigned_batches(session):
    batch_a = Batch(name="Batch A")
    batch_b = Batch(name="Batch B")
    session.add_all([batch_a, batch_b])
    session.flush()

    admin = User(name="Admin User", corpus_username="admin4", role="admin")
    session.add(admin)
    session.flush()

    mentor = User(name="Mentor User", corpus_username="mentor", role="mentor", batch_id=batch_a.id)
    session.add(mentor)
    session.flush()

    # Assign mentor to batch_a only
    from internship_activity_tracker.infrastructure.models import MentorBatch

    assignment = MentorBatch(mentor_id=mentor.id, batch_id=batch_a.id)
    session.add(assignment)
    session.flush()

    intern_a = User(name="Intern A", corpus_username="intern_a2", role="intern", batch_id=batch_a.id)
    intern_b = User(name="Intern B", corpus_username="intern_b2", role="intern", batch_id=batch_b.id)
    session.add_all([intern_a, intern_b])
    session.flush()

    results = user_service.list_incomplete_profiles(session, mentor)

    # Mentor should only see intern from batch_a
    assert len(results) == 1
    assert results[0]["user"]["id"] == intern_a.id


def test_list_incomplete_profiles_sorted_by_completion_pct(session):
    batch = Batch(name="Batch D")
    session.add(batch)
    session.flush()

    admin = User(name="Admin User", corpus_username="admin5", role="admin")
    session.add(admin)
    session.flush()

    # User with 0% completion (no fields filled)
    empty_intern = User(
        name="Empty User",
        corpus_username="empty",
        role="intern",
        batch_id=batch.id,
    )
    session.add(empty_intern)
    session.flush()

    # User with some fields filled
    partial_intern = User(
        name="Partial User",
        corpus_username="partial",
        role="intern",
        batch_id=batch.id,
        email="partial@example.com",
        institution_id="INST002",
    )
    session.add(partial_intern)
    session.flush()

    results = user_service.list_incomplete_profiles(session, admin)

    assert len(results) == 2
    # Should be sorted by completion_pct ascending (lowest first)
    assert results[0]["completion_pct"] < results[1]["completion_pct"]
    assert results[0]["user"]["corpus_username"] == "empty"
    assert results[1]["user"]["corpus_username"] == "partial"


def test_list_incomplete_profiles_with_corpus_api(session, monkeypatch):
    batch = Batch(name="Batch A")
    session.add(batch)
    session.flush()

    admin = User(name="Admin User", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    intern = User(
        name="Intern User",
        corpus_username="intern",
        role="intern",
        batch_id=batch.id,
        gitlab_username="intern_gl",
        global_username="intern_gh",
        global_email="intern_gh@example.com",
        date_of_joining="2025-06-01",
    )
    session.add(intern)
    session.flush()

    class FakeResponse:
        def __init__(self, json_data, status_code=200):
            self.json_data = json_data
            self.status_code = status_code

        def raise_for_status(self):
            if self.status_code >= 400:
                import requests

                # pyrefly: ignore [bad-argument-type]
                raise requests.HTTPError(response=self)
            return None

        def json(self):
            return self.json_data

    def fake_get(url, headers=None, timeout=None):
        if "api/v1/users/intern" in url:
            return FakeResponse(
                {
                    "id": "intern-uuid",
                    "username": "intern",
                    "email": "intern@example.com",
                    "phone": "+1234567890",
                    "gender": "male",
                    "profile_picture_path": "/path/to/pic.jpg",
                    "profession": "Designation 1",
                    "organisation": "Dept 1",
                    "institution_id": "inst-uuid",
                }
            )
        elif "api/v1/institutions/inst-uuid" in url:
            return FakeResponse(
                {"id": "inst-uuid", "college_name": "Test College", "university_name": "Test University"}
            )
        return FakeResponse({}, 404)

    import requests

    monkeypatch.setattr(requests, "get", fake_get)

    results = user_service.list_incomplete_profiles(session, admin, corpus_token="valid-token")

    # All 12 fields are filled (4 local, 3 shared from Corpus, 5 Corpus-specific)
    # So the profile is complete and should not be in results
    assert len(results) == 0


def test_list_incomplete_profiles_with_corpus_api_incomplete(session, monkeypatch):
    batch = Batch(name="Batch A")
    session.add(batch)
    session.flush()

    admin = User(name="Admin User", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    intern = User(
        name="Intern User",
        corpus_username="intern",
        role="intern",
        batch_id=batch.id,
        gitlab_username="intern_gl",
        global_username="intern_gh",
        global_email="intern_gh@example.com",
        date_of_joining="2025-06-01",
    )
    session.add(intern)
    session.flush()

    class FakeResponse:
        def __init__(self, json_data, status_code=200):
            self.json_data = json_data
            self.status_code = status_code

        def raise_for_status(self):
            if self.status_code >= 400:
                import requests

                # pyrefly: ignore [bad-argument-type]
                raise requests.HTTPError(response=self)
            return None

        def json(self):
            return self.json_data

    def fake_get(url, headers=None, timeout=None):
        if "api/v1/users/intern" in url:
            return FakeResponse(
                {
                    "id": "intern-uuid",
                    "username": "intern",
                    # email is missing
                    # phone is missing
                    "gender": "male",
                    "profile_picture_path": "/path/to/pic.jpg",
                    "profession": "Designation 1",
                    "organisation": "Dept 1",
                    "institution_id": "inst-uuid",
                }
            )
        elif "api/v1/institutions/inst-uuid" in url:
            return FakeResponse(
                {"id": "inst-uuid", "college_name": "Test College", "university_name": "Test University"}
            )
        return FakeResponse({}, 404)

    import requests

    monkeypatch.setattr(requests, "get", fake_get)

    results = user_service.list_incomplete_profiles(session, admin, corpus_token="valid-token")

    assert len(results) == 1
    assert "Email" in results[0]["missing_fields"]
    assert "Phone Number" in results[0]["missing_fields"]
    assert results[0]["completion_pct"] < 100


def test_list_incomplete_profiles_corpus_api_failure_fallback(session, monkeypatch):
    batch = Batch(name="Batch A")
    session.add(batch)
    session.flush()

    admin = User(name="Admin User", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    # Local user has complete tracker fields + shared fields filled
    intern = User(
        name="Intern User",
        corpus_username="intern",
        role="intern",
        batch_id=batch.id,
        email="intern@example.com",
        institution_id="inst-uuid",
        institution_name="Test College",
        gitlab_username="intern_gl",
        global_username="intern_gh",
        global_email="intern_gh@example.com",
        date_of_joining="2025-06-01",
    )
    session.add(intern)
    session.flush()

    def fake_get_fail(url, headers=None, timeout=None):
        import requests

        raise requests.ConnectionError("Could not connect to Corpus")

    import requests

    monkeypatch.setattr(requests, "get", fake_get_fail)

    results = user_service.list_incomplete_profiles(session, admin, corpus_token="valid-token")

    # Should fall back to local fields (7 fields checked, all complete)
    # So results should be empty
    assert len(results) == 0
