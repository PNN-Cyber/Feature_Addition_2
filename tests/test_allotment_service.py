import os
from datetime import datetime

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.allotment_service import (
    create_project_opening,
    delete_project_opening,
    finalize_allotment,
    get_my_preferences,
    get_project_opening,
    list_project_openings,
    run_allotment_matching,
    submit_preferences,
    update_project_opening,
)
from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import NotFoundError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import (
    SkillAssessment,
    Team,
    TeamMembership,
    User,
)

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


@pytest.fixture()
def admin(session):
    user = User(name="Admin User", corpus_username="admin", role="admin")
    session.add(user)
    session.flush()
    return user


@pytest.fixture()
def mentor(session):
    user = User(name="Mentor User", corpus_username="mentor", role="mentor")
    session.add(user)
    session.flush()
    return user


@pytest.fixture()
def batch(session, admin):
    b = create_batch(session, admin, name="Summer 2026", start_date="2026-06-01", end_date="2026-08-31")
    # Fetch batch from DB to get the correct object
    from internship_activity_tracker.infrastructure.models import Batch

    return session.get(Batch, b["id"])


def test_project_opening_crud(session, admin, mentor, batch):
    # 1. Create project opening
    op1_data = {
        "title": "Machine Learning Backend",
        "description": "Build ML models and pipelines",
        "required_skills": ["Python", "PyTorch"],
        "capacity": 2,
    }

    op1 = create_project_opening(session, admin, batch.id, op1_data)
    assert op1["title"] == "Machine Learning Backend"
    assert op1["capacity"] == 2
    assert op1["required_skills"] == ["Python", "PyTorch"]

    # 2. List project openings
    openings = list_project_openings(session, admin, batch.id)
    assert len(openings) == 1
    assert openings[0]["id"] == op1["id"]

    # 3. Get single project opening
    fetched = get_project_opening(session, admin, op1["id"])
    assert fetched["title"] == "Machine Learning Backend"

    # 4. Update project opening
    updated = update_project_opening(session, admin, op1["id"], {"capacity": 3, "title": "ML Platform"})
    assert updated["capacity"] == 3
    assert updated["title"] == "ML Platform"

    # 5. Delete project opening
    delete_project_opening(session, admin, op1["id"])
    with pytest.raises(NotFoundError):
        get_project_opening(session, admin, op1["id"])


def test_intern_preferences(session, admin, batch):
    # Create openings
    op1 = create_project_opening(session, admin, batch.id, {"title": "Frontend", "capacity": 2})
    op2 = create_project_opening(session, admin, batch.id, {"title": "Backend", "capacity": 1})

    # Create intern
    intern = User(name="Intern 1", corpus_username="intern1", role="intern", batch_id=batch.id)
    session.add(intern)
    session.flush()

    # Submit preferences
    prefs = submit_preferences(session, intern, [op2["id"], op1["id"]])
    assert len(prefs) == 2
    assert prefs[0]["opening_id"] == op2["id"]
    assert prefs[0]["rank"] == 1
    assert prefs[1]["opening_id"] == op1["id"]
    assert prefs[1]["rank"] == 2

    # Get preferences
    my_prefs = get_my_preferences(session, intern)
    assert len(my_prefs) == 2
    assert my_prefs[0]["opening_id"] == op2["id"]


def test_matching_algorithm(session, admin, batch):
    # Setup openings
    # Op1: capacity 1, requires Python, Go
    op1_data = {"title": "Backend", "required_skills": ["Python", "Go"], "capacity": 1}
    op1 = create_project_opening(session, admin, batch.id, op1_data)

    # Op2: capacity 1, requires JavaScript
    op2_data = {"title": "Frontend", "required_skills": ["JavaScript"], "capacity": 1}
    op2 = create_project_opening(session, admin, batch.id, op2_data)

    # Setup Interns
    i1 = User(name="Alice", corpus_username="alice", role="intern", batch_id=batch.id)
    i2 = User(name="Bob", corpus_username="bob", role="intern", batch_id=batch.id)
    session.add_all([i1, i2])
    session.flush()

    # Setup baseline assessments
    # Alice has Python (expert: 4), Go (expert: 4) -> Backend score = 8
    # Bob has Python (intermediate: 2) -> Backend score = 2
    # Alice has no JS. Bob has JS (advanced: 3) -> Frontend score = 3
    now = datetime.utcnow()
    a1 = SkillAssessment(user_id=i1.id, skill_name="Python", proficiency="expert", phase="baseline", assessed_at=now)
    a2 = SkillAssessment(user_id=i1.id, skill_name="Go", proficiency="expert", phase="baseline", assessed_at=now)

    a3 = SkillAssessment(
        user_id=i2.id, skill_name="Python", proficiency="intermediate", phase="baseline", assessed_at=now
    )
    a4 = SkillAssessment(
        user_id=i2.id, skill_name="JavaScript", proficiency="advanced", phase="baseline", assessed_at=now
    )
    session.add_all([a1, a2, a3, a4])
    session.flush()

    # Submit preferences: both want Backend (op1) first, Frontend (op2) second
    submit_preferences(session, i1, [op1["id"], op2["id"]])
    submit_preferences(session, i2, [op1["id"], op2["id"]])

    # Run preview
    preview = run_allotment_matching(session, admin, batch.id)
    # Alice should get Backend (higher score: 8 vs Bob's 2)
    # Bob should get Frontend (first pref Backend is full, proposed to Frontend)
    alice_match = next(p for p in preview if p["user_id"] == i1.id)
    bob_match = next(p for p in preview if p["user_id"] == i2.id)

    assert alice_match["opening_id"] == op1["id"]
    assert alice_match["matched_preference_rank"] == 1
    assert alice_match["skill_fit_score"] == 8.0

    assert bob_match["opening_id"] == op2["id"]
    assert bob_match["matched_preference_rank"] == 2
    assert bob_match["skill_fit_score"] == 3.0

    # Finalize matching
    results = finalize_allotment(session, admin, batch.id)
    assert len(results) == 2

    # Check that teams were created and users were assigned
    # Team names should be opening titles
    team_backend = session.scalar(select(Team).where(Team.name == "Backend", Team.batch_id == batch.id))
    team_frontend = session.scalar(select(Team).where(Team.name == "Frontend", Team.batch_id == batch.id))

    assert team_backend is not None
    assert team_frontend is not None

    # Alice in Backend, Bob in Frontend
    assert i1.team_id == team_backend.id
    assert i2.team_id == team_frontend.id

    # Double check TeamMembership
    mem1 = session.scalar(
        select(TeamMembership).where(TeamMembership.user_id == i1.id, TeamMembership.team_id == team_backend.id)
    )
    assert mem1 is not None
    assert mem1.left_at is None
