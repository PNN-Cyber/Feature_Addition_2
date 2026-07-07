import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.degree_service import create_degree, list_degrees, update_degree
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.user_service import update_self_profile
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Degree, User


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


def _admin(session) -> User:
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()
    return admin


def test_create_degree_requires_admin(session):
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern"})
    with pytest.raises(ForbiddenError):
        create_degree(session, intern, name="B.Tech", level="undergraduate")


def test_create_degree_rejects_duplicate_name(session):
    admin = _admin(session)
    create_degree(session, admin, name="B.Tech", level="undergraduate")
    with pytest.raises(ConflictError):
        create_degree(session, admin, name="B.Tech", level=None)


def test_list_degrees_excludes_inactive_by_default(session):
    admin = _admin(session)
    active = create_degree(session, admin, name="B.Tech", level="undergraduate")
    inactive = create_degree(session, admin, name="Diploma", level="diploma")
    update_degree(session, admin, inactive["id"], name=None, level=None, active=False)

    visible = list_degrees(session)
    assert [d["id"] for d in visible] == [active["id"]]

    with_inactive = list_degrees(session, include_inactive=True)
    assert {d["id"] for d in with_inactive} == {active["id"], inactive["id"]}


def test_update_degree_renames_and_rejects_conflicting_name(session):
    admin = _admin(session)
    degree_a = create_degree(session, admin, name="B.Tech", level="undergraduate")
    create_degree(session, admin, name="B.Sc", level="undergraduate")

    renamed = update_degree(session, admin, degree_a["id"], name="B.Tech (Hons)", level=None, active=None)
    assert renamed["name"] == "B.Tech (Hons)"

    with pytest.raises(ConflictError):
        update_degree(session, admin, degree_a["id"], name="B.Sc", level=None, active=None)


def test_intern_can_select_active_degree_during_profile_completion(session):
    admin = _admin(session)
    degree = create_degree(session, admin, name="B.Tech", level="undergraduate")
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern"})

    result = update_self_profile(session, intern, {"degree_id": degree["id"]})

    assert result["degree_id"] == degree["id"]
    assert result["degree_name"] == "B.Tech"


def test_profile_completion_rejects_unknown_degree(session):
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern"})
    with pytest.raises(NotFoundError):
        update_self_profile(session, intern, {"degree_id": 999})


def test_profile_completion_rejects_deactivated_degree(session):
    degree = Degree(name="Old Diploma", level="diploma", active=False)
    session.add(degree)
    session.flush()
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern"})

    with pytest.raises(NotFoundError):
        update_self_profile(session, intern, {"degree_id": degree.id})
