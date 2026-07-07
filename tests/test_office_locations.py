from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.dependencies import get_current_user, get_db
from app.main import app
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.office_location_service import (
    create_office_location,
    deactivate_office_location,
    update_office_location,
)
from internship_activity_tracker.application.serializers import office_location_to_dict, user_to_dict
from internship_activity_tracker.application.user_service import (
    create_user,
    update_self_profile,
    update_user_profile,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import OfficeLocation, User

pytestmark = pytest.mark.usefixtures("session")

_current_actor = None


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


@pytest.fixture()
def client(session):
    def _get_current_actor():
        global _current_actor
        return _current_actor

    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = _get_current_actor
    yield TestClient(app)
    app.dependency_overrides.clear()


# ── Service CRUD & Serialization Tests ───────────────────────────────────────────


def test_office_location_crud_and_serialization(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    # Create location
    loc = create_office_location(
        session,
        admin,
        name="Hyderabad HQ",
        address="Gachibowli",
        city="Hyderabad",
        state="Telangana",
        is_remote=False,
    )
    assert loc["name"] == "Hyderabad HQ"
    assert loc["address"] == "Gachibowli"
    assert loc["city"] == "Hyderabad"
    assert loc["state"] == "Telangana"
    assert loc["is_remote"] is False
    assert loc["active"] is True

    # Duplicate name check
    with pytest.raises(ConflictError):
        create_office_location(session, admin, name="Hyderabad HQ")

    # Update location
    updated = update_office_location(
        session,
        admin,
        loc["id"],
        name="Hyderabad HQ - Updated",
        city="Hyd",
    )
    assert updated["name"] == "Hyderabad HQ - Updated"
    assert updated["city"] == "Hyd"

    # Soft Deactivation
    deact = deactivate_office_location(session, admin, loc["id"])
    assert deact["active"] is False

    # Test serializer directly
    db_loc = session.get(OfficeLocation, loc["id"])
    serialized = office_location_to_dict(db_loc)
    assert serialized["name"] == "Hyderabad HQ - Updated"
    assert serialized["active"] is False


def test_office_location_permissions(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    intern = User(name="Intern", corpus_username="intern1", role="intern")
    session.add_all([admin, intern])
    session.flush()

    # Non-admin cannot create
    with pytest.raises(ForbiddenError):
        create_office_location(session, intern, name="Test office")

    loc = create_office_location(session, admin, name="Test office")

    # Non-admin cannot update
    with pytest.raises(ForbiddenError):
        update_office_location(session, intern, loc["id"], name="New name")

    # Non-admin cannot deactivate
    with pytest.raises(ForbiddenError):
        deactivate_office_location(session, intern, loc["id"])


# ── Profile Assignment & Validation Tests ───────────────────────────────────────


def test_user_work_location_assignment_validation(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    loc_active = create_office_location(session, admin, name="Active Office")
    loc_inactive = create_office_location(session, admin, name="Inactive Office")
    deactivate_office_location(session, admin, loc_inactive["id"])

    intern = User(name="Intern", corpus_username="intern1", role="intern")
    session.add(intern)
    session.flush()

    # Valid active location update self
    res = update_self_profile(session, intern, {"work_location_id": loc_active["id"]})
    assert res["work_location_id"] == loc_active["id"]
    assert res["work_location_name"] == "Active Office"

    # Verify serializer exposure
    assert user_to_dict(intern)["work_location_id"] == loc_active["id"]

    # Invalid location update self
    with pytest.raises(NotFoundError):
        update_self_profile(session, intern, {"work_location_id": 9999})

    # Inactive location update self
    with pytest.raises(ConflictError):
        update_self_profile(session, intern, {"work_location_id": loc_inactive["id"]})

    # Setting to null is allowed
    res_null = update_self_profile(session, intern, {"work_location_id": None})
    assert res_null["work_location_id"] is None
    assert res_null["work_location_name"] == ""

    # Create user with valid active location
    new_user = create_user(
        session,
        admin,
        {
            "name": "New Intern",
            "corpus_username": "new_intern",
            "work_location_id": loc_active["id"],
        },
    )
    assert new_user["work_location_id"] == loc_active["id"]

    # Create user with inactive location raises
    with pytest.raises(ConflictError):
        create_user(
            session,
            admin,
            {
                "name": "Failed Intern",
                "corpus_username": "failed_intern",
                "work_location_id": loc_inactive["id"],
            },
        )

    # Update user with active location
    updated = update_user_profile(
        session,
        admin,
        new_user["id"],
        {"work_location_id": loc_active["id"]},
    )
    assert updated["work_location_id"] == loc_active["id"]

    # Update user with inactive location raises
    with pytest.raises(ConflictError):
        update_user_profile(
            session,
            admin,
            new_user["id"],
            {"work_location_id": loc_inactive["id"]},
        )


# ── HTTP Router & Response Payload Tests ────────────────────────────────────────


def test_http_list_office_locations(session, client):
    global _current_actor
    admin = User(name="Admin", corpus_username="admin", role="admin")
    intern = User(name="Intern", corpus_username="intern1", role="intern")
    session.add_all([admin, intern])
    session.flush()

    create_office_location(session, admin, name="Active Office")
    loc_inact = create_office_location(session, admin, name="Inactive Office")
    deactivate_office_location(session, admin, loc_inact["id"])

    # 1. Intern GET lists only active
    _current_actor = intern
    res = client.get("/api/office-locations/")
    assert res.status_code == 200
    data = res.json()
    assert len(data["locations"]) == 1
    assert data["locations"][0]["name"] == "Active Office"

    # 2. Admin GET lists all
    _current_actor = admin
    res = client.get("/api/office-locations/")
    assert res.status_code == 200
    data = res.json()
    assert len(data["locations"]) == 2

    # 3. Admin GET active_only works
    res = client.get("/api/office-locations/?active_only=true")
    assert res.status_code == 200
    data = res.json()
    assert len(data["locations"]) == 1


def test_http_crud_operations(session, client):
    global _current_actor
    admin = User(name="Admin", corpus_username="admin", role="admin")
    intern = User(name="Intern", corpus_username="intern1", role="intern")
    session.add_all([admin, intern])
    session.flush()

    # 1. Non-admin POST creates location returns 403
    _current_actor = intern
    res = client.post("/api/office-locations/", json={"name": "Forbidden Office"})
    assert res.status_code == 403

    # 2. Admin POST creates location returns 200 and matches record payload
    _current_actor = admin
    res = client.post(
        "/api/office-locations/",
        json={
            "name": "New Swecha Office",
            "address": "Hyd Road",
            "city": "Hyderabad",
            "state": "TS",
            "is_remote": False,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["id"] is not None
    assert data["name"] == "New Swecha Office"
    assert data["active"] is True
    loc_id = data["id"]

    # 3. Non-admin PATCH updates returns 403
    _current_actor = intern
    res = client.patch(f"/api/office-locations/{loc_id}", json={"name": "Forbidden Patch"})
    assert res.status_code == 403

    # 4. Admin PATCH updates returns 200
    _current_actor = admin
    res = client.patch(f"/api/office-locations/{loc_id}", json={"city": "Secunderabad"})
    assert res.status_code == 200
    assert res.json()["city"] == "Secunderabad"

    # 5. Non-admin DELETE deactivates returns 403
    _current_actor = intern
    res = client.delete(f"/api/office-locations/{loc_id}")
    assert res.status_code == 403

    # 6. Admin DELETE deactivates returns 200
    _current_actor = admin
    res = client.delete(f"/api/office-locations/{loc_id}")
    assert res.status_code == 200
    assert res.json()["active"] is False
