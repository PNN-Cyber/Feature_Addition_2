from __future__ import annotations

import os
from datetime import date

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.profile_service import (
    create_certification,
    create_education,
    create_experience,
    create_skill,
    create_volunteering,
    delete_certification,
    delete_education,
    delete_experience,
    delete_skill,
    delete_volunteering,
    get_full_profile,
    list_certifications,
    list_education,
    list_experience,
    list_pinned_projects,
    list_skills,
    list_volunteering,
    pin_project,
    unpin_project,
    update_certification,
    update_education,
    update_experience,
    update_skill,
    update_volunteering,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Education, User

pytestmark = pytest.mark.skipif("DATABASE_URL" not in os.environ, reason="DATABASE_URL not set")


@pytest.fixture()
def session():
    url = os.environ["DATABASE_URL"]
    engine = create_engine(url)
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        conn.commit()
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _make_user(session, name: str, role: str = "intern") -> User:
    u = User(name=name, corpus_username=name.lower(), role=role)
    session.add(u)
    session.flush()
    return u


# ── Education ─────────────────────────────────────────────────────────────────


class TestEducation:
    def test_create(self, session):
        user = _make_user(session, "Alice")
        entry = create_education(session, user, {"institution_name": "ICFAI University", "degree": "B.Tech"})
        assert entry["institution_name"] == "ICFAI University"
        assert entry["degree"] == "B.Tech"
        assert entry["user_id"] == user.id

    def test_list(self, session):
        user = _make_user(session, "Alice")
        create_education(session, user, {"institution_name": "Univ A", "start_date": date(2020, 1, 1)})
        create_education(session, user, {"institution_name": "Univ B", "start_date": date(2021, 1, 1)})
        entries = list_education(session, user)
        assert len(entries) == 2
        assert entries[0]["institution_name"] == "Univ B"

    def test_list_scoped_to_user(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        create_education(session, alice, {"institution_name": "Univ A"})
        create_education(session, bob, {"institution_name": "Univ B"})
        assert len(list_education(session, alice)) == 1

    def test_update(self, session):
        user = _make_user(session, "Alice")
        entry = create_education(session, user, {"institution_name": "Old Univ", "degree": "B.Tech"})
        updated = update_education(session, user, entry["id"], {"institution_name": "New Univ"})
        assert updated["institution_name"] == "New Univ"
        assert updated["degree"] == "B.Tech"

    def test_update_other_users_entry_raises(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        entry = create_education(session, alice, {"institution_name": "Univ A"})
        with pytest.raises(ForbiddenError, match="own entries"):
            update_education(session, bob, entry["id"], {"institution_name": "Hacked"})

    def test_delete(self, session):
        user = _make_user(session, "Alice")
        entry = create_education(session, user, {"institution_name": "Univ A"})
        delete_education(session, user, entry["id"])
        assert len(list_education(session, user)) == 0

    def test_delete_other_users_entry_raises(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        entry = create_education(session, alice, {"institution_name": "Univ A"})
        with pytest.raises(ForbiddenError, match="own entries"):
            delete_education(session, bob, entry["id"])

    def test_not_found_raises(self, session):
        user = _make_user(session, "Alice")
        with pytest.raises(NotFoundError):
            update_education(session, user, 999, {"institution_name": "Nope"})

    def test_cascade_on_user_delete(self, session):
        user = _make_user(session, "Alice")
        create_education(session, user, {"institution_name": "Univ A"})
        uid = user.id
        session.delete(user)
        session.flush()
        remaining = session.query(Education).filter(Education.user_id == uid).count()
        assert remaining == 0


# ── Experience ────────────────────────────────────────────────────────────────


class TestExperience:
    def test_create(self, session):
        user = _make_user(session, "Alice")
        entry = create_experience(session, user, {"title": "SWE Intern", "organization": "Tech Corp"})
        assert entry["title"] == "SWE Intern"
        assert entry["organization"] == "Tech Corp"

    def test_list_ordered_by_start_date(self, session):
        user = _make_user(session, "Alice")
        create_experience(session, user, {"title": "Job A", "organization": "Org A", "start_date": date(2022, 1, 1)})
        create_experience(session, user, {"title": "Job B", "organization": "Org B", "start_date": date(2023, 1, 1)})
        entries = list_experience(session, user)
        assert entries[0]["title"] == "Job B"

    def test_update(self, session):
        user = _make_user(session, "Alice")
        entry = create_experience(session, user, {"title": "Old", "organization": "Org"})
        updated = update_experience(session, user, entry["id"], {"title": "Updated"})
        assert updated["title"] == "Updated"

    def test_delete(self, session):
        user = _make_user(session, "Alice")
        entry = create_experience(session, user, {"title": "Job", "organization": "Org"})
        delete_experience(session, user, entry["id"])
        assert len(list_experience(session, user)) == 0

    def test_other_user_cannot_delete(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        entry = create_experience(session, alice, {"title": "Job", "organization": "Org"})
        with pytest.raises(ForbiddenError):
            delete_experience(session, bob, entry["id"])


# ── Certification ─────────────────────────────────────────────────────────────


class TestCertification:
    def test_create(self, session):
        user = _make_user(session, "Alice")
        entry = create_certification(
            session, user, {"name": "AWS SA", "issuing_organization": "Amazon", "credential_url": "https://example.com"}
        )
        assert entry["name"] == "AWS SA"
        assert entry["credential_url"] == "https://example.com"

    def test_list_ordered_by_issue_date(self, session):
        user = _make_user(session, "Alice")
        create_certification(
            session, user, {"name": "C1", "issuing_organization": "O1", "issue_date": date(2022, 1, 1)}
        )
        create_certification(
            session, user, {"name": "C2", "issuing_organization": "O2", "issue_date": date(2023, 1, 1)}
        )
        entries = list_certifications(session, user)
        assert entries[0]["name"] == "C2"

    def test_update_and_delete(self, session):
        user = _make_user(session, "Alice")
        entry = create_certification(session, user, {"name": "Old", "issuing_organization": "Org"})
        update_certification(session, user, entry["id"], {"name": "New"})
        assert list_certifications(session, user)[0]["name"] == "New"
        delete_certification(session, user, entry["id"])
        assert len(list_certifications(session, user)) == 0

    def test_other_user_cannot_edit(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        entry = create_certification(session, alice, {"name": "C", "issuing_organization": "O"})
        with pytest.raises(ForbiddenError):
            update_certification(session, bob, entry["id"], {"name": "Hacked"})


# ── Volunteering ──────────────────────────────────────────────────────────────


class TestVolunteering:
    def test_create(self, session):
        user = _make_user(session, "Alice")
        entry = create_volunteering(session, user, {"organization": "NGO", "role": "Teacher", "cause": "Education"})
        assert entry["organization"] == "NGO"
        assert entry["role"] == "Teacher"

    def test_list_ordered_by_start_date(self, session):
        user = _make_user(session, "Alice")
        create_volunteering(session, user, {"organization": "O1", "start_date": date(2022, 1, 1)})
        create_volunteering(session, user, {"organization": "O2", "start_date": date(2023, 1, 1)})
        entries = list_volunteering(session, user)
        assert entries[0]["organization"] == "O2"

    def test_update_delete(self, session):
        user = _make_user(session, "Alice")
        entry = create_volunteering(session, user, {"organization": "Old"})
        update_volunteering(session, user, entry["id"], {"organization": "New"})
        assert list_volunteering(session, user)[0]["organization"] == "New"
        delete_volunteering(session, user, entry["id"])
        assert len(list_volunteering(session, user)) == 0

    def test_other_user_blocked(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        entry = create_volunteering(session, alice, {"organization": "NGO"})
        with pytest.raises(ForbiddenError):
            delete_volunteering(session, bob, entry["id"])


# ── Skill ─────────────────────────────────────────────────────────────────────


class TestSkill:
    def test_create(self, session):
        user = _make_user(session, "Alice")
        entry = create_skill(session, user, {"name": "Python", "proficiency": "advanced"})
        assert entry["name"] == "python"
        assert entry["proficiency"] == "advanced"

    def test_case_insensitive_unique(self, session):
        user = _make_user(session, "Alice")
        create_skill(session, user, {"name": "Python"})
        with pytest.raises(ConflictError, match="already exists"):
            create_skill(session, user, {"name": "python"})

    def test_unique_per_user(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        create_skill(session, alice, {"name": "Python"})
        create_skill(session, bob, {"name": "Python"})
        assert len(list_skills(session, alice)) == 1
        assert len(list_skills(session, bob)) == 1

    def test_list_alphabetical(self, session):
        user = _make_user(session, "Alice")
        create_skill(session, user, {"name": "Zebra"})
        create_skill(session, user, {"name": "Alpha"})
        names = [s["name"] for s in list_skills(session, user)]
        assert names == ["alpha", "zebra"]

    def test_update_skill(self, session):
        user = _make_user(session, "Alice")
        entry = create_skill(session, user, {"name": "Python", "proficiency": "beginner"})
        updated = update_skill(session, user, entry["id"], {"proficiency": "advanced"})
        assert updated["proficiency"] == "advanced"
        assert updated["name"] == "python"

    def test_update_name_with_duplicate_raises(self, session):
        user = _make_user(session, "Alice")
        create_skill(session, user, {"name": "Python"})
        java = create_skill(session, user, {"name": "Java"})
        with pytest.raises(ConflictError, match="already exists"):
            update_skill(session, user, java["id"], {"name": "Python"})

    def test_delete(self, session):
        user = _make_user(session, "Alice")
        entry = create_skill(session, user, {"name": "Python"})
        delete_skill(session, user, entry["id"])
        assert len(list_skills(session, user)) == 0

    def test_other_user_cannot_delete(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        entry = create_skill(session, alice, {"name": "Python"})
        with pytest.raises(ForbiddenError):
            delete_skill(session, bob, entry["id"])


# ── Pinned Projects ────────────────────────────────────────────────────────────


class TestPinnedProject:
    def test_pin_and_list(self, session):
        admin = _make_user(session, "Admin", role="admin")
        from internship_activity_tracker.application.batch_service import create_batch
        from internship_activity_tracker.infrastructure.models import Project as ProjectModel

        batch = create_batch(session, admin, name="Batch A", start_date=None, end_date=None)
        proj = ProjectModel(
            batch_id=batch["id"], gitlab_project_id=1, path="group/repo", deployment_url="https://example.com"
        )
        session.add(proj)
        session.flush()

        user = _make_user(session, "Alice")
        pin_project(session, user, proj.id)

        pinned = list_pinned_projects(session, user)
        assert len(pinned) == 1
        assert pinned[0]["path"] == "group/repo"

    def test_pin_duplicate_raises(self, session):
        admin = _make_user(session, "Admin", role="admin")
        from internship_activity_tracker.application.batch_service import create_batch

        batch = create_batch(session, admin, name="Batch B", start_date=None, end_date=None)
        user = _make_user(session, "Alice")
        from internship_activity_tracker.infrastructure.models import Project as ProjectModel

        proj = ProjectModel(batch_id=batch["id"], gitlab_project_id=1, path="r", deployment_url="https://e.com")
        session.add(proj)
        session.flush()
        pin_project(session, user, proj.id)
        with pytest.raises(ConflictError, match="already pinned"):
            pin_project(session, user, proj.id)

    def test_unpin(self, session):
        admin = _make_user(session, "Admin", role="admin")
        from internship_activity_tracker.application.batch_service import create_batch

        batch = create_batch(session, admin, name="Batch C", start_date=None, end_date=None)
        user = _make_user(session, "Alice")
        from internship_activity_tracker.infrastructure.models import Project as ProjectModel

        proj = ProjectModel(batch_id=batch["id"], gitlab_project_id=1, path="r", deployment_url="https://e.com")
        session.add(proj)
        session.flush()
        pin_project(session, user, proj.id)
        unpin_project(session, user, proj.id)
        assert len(list_pinned_projects(session, user)) == 0

    def test_unpin_not_pinned_raises(self, session):
        user = _make_user(session, "Alice")
        with pytest.raises(NotFoundError, match="not pinned"):
            unpin_project(session, user, 999)

    def test_scoped_to_user(self, session):
        admin = _make_user(session, "Admin", role="admin")
        from internship_activity_tracker.application.batch_service import create_batch

        batch = create_batch(session, admin, name="Batch D", start_date=None, end_date=None)
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        from internship_activity_tracker.infrastructure.models import Project as ProjectModel

        proj = ProjectModel(batch_id=batch["id"], gitlab_project_id=1, path="r", deployment_url="https://e.com")
        session.add(proj)
        session.flush()
        pin_project(session, alice, proj.id)
        assert len(list_pinned_projects(session, bob)) == 0


# ── Full Profile ──────────────────────────────────────────────────────────────


class TestFullProfile:
    def test_returns_all_sections_for_own_user(self, session):
        user = _make_user(session, "Alice")
        create_education(session, user, {"institution_name": "Univ"})
        create_experience(session, user, {"title": "Job", "organization": "Org"})
        create_certification(session, user, {"name": "Cert", "issuing_organization": "Issuer"})
        create_volunteering(session, user, {"organization": "NGO"})
        create_skill(session, user, {"name": "Python"})

        profile = get_full_profile(session, user)
        assert len(profile["education"]) == 1
        assert len(profile["experience"]) == 1
        assert len(profile["certifications"]) == 1
        assert len(profile["projects"]) == 0
        assert len(profile["volunteering"]) == 1
        assert len(profile["skills"]) == 1

    def test_admin_can_view_any_users_profile(self, session):
        admin = _make_user(session, "Admin", role="admin")
        intern = _make_user(session, "Intern")
        create_education(session, intern, {"institution_name": "Univ X"})
        create_skill(session, intern, {"name": "Go"})

        profile = get_full_profile(session, admin, target_user_id=intern.id)
        assert len(profile["education"]) == 1
        assert profile["skills"][0]["name"] == "go"

    def test_mentor_can_view_interns_profile(self, session):
        admin = _make_user(session, "Admin", role="admin")
        from internship_activity_tracker.application.batch_service import create_batch

        batch = create_batch(session, admin, name="Batch A", start_date=None, end_date=None)
        mentor = _make_user(session, "Mentor", role="mentor")
        from internship_activity_tracker.infrastructure.models import MentorBatch

        session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch["id"]))
        session.flush()
        intern = _make_user(session, "Intern")
        intern.batch_id = batch["id"]
        session.flush()
        create_education(session, intern, {"institution_name": "Univ"})

        profile = get_full_profile(session, mentor, target_user_id=intern.id)
        assert len(profile["education"]) == 1

    def test_mentor_cannot_view_unassigned_batch_intern(self, session):
        admin = _make_user(session, "Admin", role="admin")
        from internship_activity_tracker.application.batch_service import create_batch

        batch_a = create_batch(session, admin, name="Batch A", start_date=None, end_date=None)
        batch_b = create_batch(session, admin, name="Batch B", start_date=None, end_date=None)
        mentor = _make_user(session, "Mentor", role="mentor")
        from internship_activity_tracker.infrastructure.models import MentorBatch

        session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch_a["id"]))
        session.flush()
        intern = _make_user(session, "Intern")
        intern.batch_id = batch_b["id"]
        session.flush()
        create_education(session, intern, {"institution_name": "Univ"})

        with pytest.raises(ForbiddenError, match="assigned batches"):
            get_full_profile(session, mentor, target_user_id=intern.id)

    def test_intern_cannot_view_others_profile(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        with pytest.raises(ForbiddenError, match="own profile"):
            get_full_profile(session, bob, target_user_id=alice.id)

    def test_scoped_to_user(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        create_education(session, alice, {"institution_name": "Alice Univ"})
        create_education(session, bob, {"institution_name": "Bob Univ"})
        profile = get_full_profile(session, alice)
        assert len(profile["education"]) == 1
        assert profile["education"][0]["institution_name"] == "Alice Univ"
