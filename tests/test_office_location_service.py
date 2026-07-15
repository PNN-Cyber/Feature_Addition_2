import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.office_location_service import (
    create_office_location,
    list_office_locations,
    update_office_location,
)
from internship_activity_tracker.application.user_service import update_self_profile, update_user_profile
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import OfficeLocation, User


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


def test_create_office_location_requires_admin(session):
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern"})
    with pytest.raises(ForbiddenError):
        create_office_location(session, intern, name="HQ", address=None, city=None, state=None, is_remote=False)


def test_create_office_location_rejects_duplicate_name(session):
    admin = _admin(session)
    create_office_location(session, admin, name="HQ", address=None, city="Hyderabad", state=None, is_remote=False)
    with pytest.raises(ConflictError):
        create_office_location(session, admin, name="HQ", address=None, city=None, state=None, is_remote=False)


def test_list_office_locations_excludes_inactive_by_default(session):
    admin = _admin(session)
    active = create_office_location(
        session, admin, name="HQ", address=None, city="Hyderabad", state=None, is_remote=False
    )
    inactive = create_office_location(
        session, admin, name="Old Office", address=None, city=None, state=None, is_remote=False
    )
    update_office_location(
        session, admin, inactive["id"], name=None, address=None, city=None, state=None, is_remote=None, active=False
    )

    visible = list_office_locations(session)
    assert [loc["id"] for loc in visible] == [active["id"]]

    with_inactive = list_office_locations(session, include_inactive=True)
    assert {loc["id"] for loc in with_inactive} == {active["id"], inactive["id"]}


def test_remote_location_supported(session):
    admin = _admin(session)
    remote = create_office_location(session, admin, name="Remote", address=None, city=None, state=None, is_remote=True)
    assert remote["is_remote"] is True


def test_intern_can_select_work_location_during_profile_completion(session):
    admin = _admin(session)
    location = create_office_location(
        session, admin, name="HQ", address=None, city="Hyderabad", state=None, is_remote=False
    )
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern"})

    result = update_self_profile(session, intern, {"work_location_id": location["id"]})

    assert result["work_location_id"] == location["id"]
    assert result["work_location_name"] == "HQ"


def test_profile_completion_rejects_unknown_location(session):
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern"})
    with pytest.raises(NotFoundError):
        update_self_profile(session, intern, {"work_location_id": 999})


def test_profile_completion_rejects_deactivated_location(session):
    location = OfficeLocation(name="Old Office", active=False)
    session.add(location)
    session.flush()
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern"})

    with pytest.raises(NotFoundError):
        update_self_profile(session, intern, {"work_location_id": location.id})


def test_admin_can_set_work_location_on_another_user(session):
    admin = _admin(session)
    location = create_office_location(
        session, admin, name="HQ", address=None, city="Hyderabad", state=None, is_remote=False
    )
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern"})

    result = update_user_profile(session, admin, intern.id, {"work_location_id": location["id"]})

    assert result["work_location_id"] == location["id"]


def test_admin_can_clear_work_location(session):
    admin = _admin(session)
    location = create_office_location(
        session, admin, name="HQ", address=None, city="Hyderabad", state=None, is_remote=False
    )
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern"})
    update_user_profile(session, admin, intern.id, {"work_location_id": location["id"]})

    result = update_user_profile(session, admin, intern.id, {"work_location_id": None})

    assert result["work_location_id"] is None
