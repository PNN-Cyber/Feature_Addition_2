from __future__ import annotations

import os
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from internship_activity_tracker.application.project_service import (
    create_project,
    delete_project,
    get_project,
    list_projects,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import MentorBatch, User

TEST_URL = "https://code.swecha.org/tools/gitlab-compliance-checker"

pytestmark = pytest.mark.skipif("DATABASE_URL" not in os.environ, reason="DATABASE_URL not set")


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


def _make_batch(session, admin, name):
    return create_batch(session, admin, name=name, start_date=None, end_date=None)


class _FakeClient:
    def __init__(self):
        self._projects = {
            "tools%2Fgitlab-compliance-checker": {
                "id": 101,
                "path_with_namespace": "tools/gitlab-compliance-checker",
            },
            "group%2Fanother-repo": {
                "id": 202,
                "path_with_namespace": "group/another-repo",
            },
        }

    def _get(self, url):
        path = url.replace("/projects/", "")
        proj = self._projects.get(path)
        if proj is None:
            raise Exception(f"Project not found: {path}")
        return proj


class TestCreateProject:
    @patch("internship_activity_tracker.application.project_service.requests.head")
    def test_admin_creates_project(self, mock_head, session):
        mock_head.return_value.status_code = 200
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        client = _FakeClient()

        result = create_project(session, admin, client, batch["id"], "tools/gitlab-compliance-checker", TEST_URL)

        assert result["gitlab_project_id"] == 101
        assert result["path"] == "tools/gitlab-compliance-checker"
        assert result["batch_id"] == batch["id"]
        assert result["deployment_url"] == TEST_URL

    @patch("internship_activity_tracker.application.project_service.requests.head")
    def test_mentor_creates_project_with_access(self, mock_head, session):
        mock_head.return_value.status_code = 200
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor")
        session.flush()
        session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch["id"]))
        session.flush()
        client = _FakeClient()

        result = create_project(session, mentor, client, batch["id"], "group/another-repo", TEST_URL)

        assert result["gitlab_project_id"] == 202
        assert result["path"] == "group/another-repo"
        assert result["deployment_url"] == TEST_URL

    @patch("internship_activity_tracker.application.project_service.requests.head")
    def test_mentor_without_access_raises(self, mock_head, session):
        mock_head.return_value.status_code = 200
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        session.flush()
        client = _FakeClient()

        with pytest.raises(ConflictError, match="do not have access"):
            create_project(session, mentor, client, batch["id"], "tools/gitlab-compliance-checker", TEST_URL)

    @patch("internship_activity_tracker.application.project_service.requests.head")
    def test_intern_cannot_create(self, mock_head, session):
        mock_head.return_value.status_code = 200
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        client = _FakeClient()

        with pytest.raises(ForbiddenError, match="do not have permission"):
            create_project(session, intern, client, batch["id"], "tools/gitlab-compliance-checker", TEST_URL)

    @patch("internship_activity_tracker.application.project_service.requests.head")
    def test_duplicate_project_raises(self, mock_head, session):
        mock_head.return_value.status_code = 200
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        client = _FakeClient()

        create_project(session, admin, client, batch["id"], "tools/gitlab-compliance-checker", TEST_URL)

        with pytest.raises(ConflictError, match="already linked"):
            create_project(session, admin, client, batch["id"], "tools/gitlab-compliance-checker", TEST_URL)

    def test_unreachable_url_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        client = _FakeClient()

        with pytest.raises(BadRequestError, match="not reachable"):
            create_project(
                session,
                admin,
                client,
                batch["id"],
                "tools/gitlab-compliance-checker",
                "https://nonexistent.invalid/project",
            )


class TestListProjects:
    @patch("internship_activity_tracker.application.project_service.requests.head")
    def test_lists_by_batch(self, mock_head, session):
        mock_head.return_value.status_code = 200
        admin = _make_user(session, "Admin", "admin")
        batch1 = _make_batch(session, admin, "Batch A")
        batch2 = _make_batch(session, admin, "Batch B")
        client = _FakeClient()

        create_project(session, admin, client, batch1["id"], "tools/gitlab-compliance-checker", TEST_URL)
        create_project(session, admin, client, batch2["id"], "group/another-repo", TEST_URL)

        results = list_projects(session, admin, batch_id=batch1["id"])
        assert len(results) == 1
        assert results[0]["gitlab_project_id"] == 101

    @patch("internship_activity_tracker.application.project_service.requests.head")
    def test_lists_all_when_no_filter(self, mock_head, session):
        mock_head.return_value.status_code = 200
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Batch")
        client = _FakeClient()

        create_project(session, admin, client, batch["id"], "tools/gitlab-compliance-checker", TEST_URL)
        create_project(session, admin, client, batch["id"], "group/another-repo", TEST_URL)

        results = list_projects(session, admin)
        assert len(results) == 2


class TestGetProject:
    @patch("internship_activity_tracker.application.project_service.requests.head")
    def test_gets_by_id(self, mock_head, session):
        mock_head.return_value.status_code = 200
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Batch")
        client = _FakeClient()

        created = create_project(session, admin, client, batch["id"], "tools/gitlab-compliance-checker", TEST_URL)

        result = get_project(session, admin, created["id"])
        assert result["gitlab_project_id"] == 101
        assert result["path"] == "tools/gitlab-compliance-checker"
        assert result["deployment_url"] == TEST_URL

    def test_not_found_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        with pytest.raises(NotFoundError):
            get_project(session, admin, 999)


class TestDeleteProject:
    @patch("internship_activity_tracker.application.project_service.requests.head")
    def test_admin_deletes(self, mock_head, session):
        mock_head.return_value.status_code = 200
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Batch")
        client = _FakeClient()

        created = create_project(session, admin, client, batch["id"], "tools/gitlab-compliance-checker", TEST_URL)

        delete_project(session, admin, created["id"])

        with pytest.raises(NotFoundError):
            get_project(session, admin, created["id"])

    def test_not_found_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        with pytest.raises(NotFoundError):
            delete_project(session, admin, 999)

    @patch("internship_activity_tracker.application.project_service.requests.head")
    def test_intern_cannot_delete(self, mock_head, session):
        mock_head.return_value.status_code = 200
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Batch")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        client = _FakeClient()

        created = create_project(session, admin, client, batch["id"], "tools/gitlab-compliance-checker", TEST_URL)

        with pytest.raises(ForbiddenError, match="do not have permission"):
            delete_project(session, intern, created["id"])
