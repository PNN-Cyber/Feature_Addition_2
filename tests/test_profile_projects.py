import os
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.application.profile_project_service import (
    create_project,
    delete_project,
    update_project,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient


@pytest.fixture()
def session():
    if "DATABASE_URL" not in os.environ:
        pytest.skip("PostgreSQL not reachable - set DATABASE_URL to a running instance")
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


@pytest.fixture
def mock_gitlab_client():
    client = MagicMock(spec=GitLabClient)
    client._get.return_value = {
        "id": 1234,
        "name": "Auto Title",
        "description": "Auto Description",
        "web_url": "https://gitlab.example.com/project",
    }
    return client


def test_intern_can_create_project(session):
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern One"})
    data = {
        "title": "My Awesome Project",
        "description": "Some desc",
        "tech_stack": ["Python", "FastAPI"],
    }
    project = create_project(session, intern, data)
    assert project["title"] == "My Awesome Project"
    assert project["tech_stack"] == ["Python", "FastAPI"]
    assert project["user_id"] == intern.id


def test_admin_cannot_create_project(session):
    admin = sync_user_from_corpus(session, {"username": "admin1", "full_name": "Admin", "roles": ["admin"]})
    with pytest.raises(ForbiddenError, match="Only interns can create profile projects"):
        create_project(session, admin, {"title": "Admin Project"})


def test_create_project_auto_populates_from_gitlab(session, mock_gitlab_client):
    intern = sync_user_from_corpus(session, {"username": "intern2", "full_name": "Intern Two"})
    data = {
        "title": "",
        "gitlab_project_path": "my/path",
    }
    project = create_project(session, intern, data, gl_client=mock_gitlab_client)
    mock_gitlab_client._get.assert_called_once_with("/projects/my%2Fpath")
    assert project["title"] == "Auto Title"
    assert project["description"] == "Auto Description"
    assert project["repo_url"] == "https://gitlab.example.com/project"


def test_create_project_requires_gitlab_client_if_path_provided(session):
    intern = sync_user_from_corpus(session, {"username": "intern3", "full_name": "Intern Three"})
    data = {
        "title": "No client",
        "gitlab_project_path": "my/path",
    }
    with pytest.raises(ForbiddenError, match="GitLab connection is required"):
        create_project(session, intern, data, gl_client=None)


def test_intern_can_update_own_project(session):
    intern = sync_user_from_corpus(session, {"username": "intern4", "full_name": "Intern Four"})
    project = create_project(session, intern, {"title": "Initial"})

    updated = update_project(session, intern, project["id"], {"title": "Updated"})
    assert updated["title"] == "Updated"


def test_intern_cannot_update_others_project(session):
    internA = sync_user_from_corpus(session, {"username": "internA", "full_name": "Intern A"})
    internB = sync_user_from_corpus(session, {"username": "internB", "full_name": "Intern B"})

    project = create_project(session, internA, {"title": "Project A"})

    with pytest.raises(ForbiddenError):
        update_project(session, internB, project["id"], {"title": "Hacked"})


def test_delete_project(session):
    intern = sync_user_from_corpus(session, {"username": "intern5", "full_name": "Intern Five"})
    project = create_project(session, intern, {"title": "To Delete"})

    delete_project(session, intern, project["id"])

    with pytest.raises(NotFoundError):
        delete_project(session, intern, project["id"])
