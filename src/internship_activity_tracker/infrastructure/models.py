"""
ORM models for the Internship Activity Tracker.

Tables
──────
  batches          — internship cohorts  (e.g. "Summer 2025")
  teams            — teams within a batch  (globally unique names)
                       • start_date / end_date track team lifetime
                       • end_date auto-set when the last member leaves
  users            — intern / mentor / admin accounts
  team_memberships — full history: which user was in which team and when
                       • joined_at / left_at track exact membership duration
                       • left_at = NULL  →  currently active in this team
                       • rows are NEVER deleted — history is permanent
  mentor_batches   — many-to-many: which batches a mentor can access
                       • rows are KEPT even if user role changes back to intern
  mentor_groups    — named intern collections created by mentors
                       • one group belongs to exactly one batch
                       • at least 1 member required; auto-deleted when last member leaves
                       • names are unique per (mentor, batch) pair
  mentor_group_members — many-to-many: which interns are in a mentor group
                       • unique (group_id, user_id)
                       • cascade-deleted when the group or user is deleted
"""

from datetime import date, datetime, timezone
from typing import List, Optional

from geoalchemy2 import Geography
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

# ── Batch ─────────────────────────────────────────────────────────────────────


class Batch(Base):
    """A named internship cohort (e.g. 'Summer 2025')."""

    __tablename__ = "batches"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    date: Mapped[Optional[str]] = mapped_column(String)  # ISO date — set once on creation, never updated
    start_date: Mapped[Optional[str]] = mapped_column(String)
    end_date: Mapped[Optional[str]] = mapped_column(String)
    team_change_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    teams: Mapped[List["Team"]] = relationship(back_populates="batch", cascade="all, delete-orphan")
    users: Mapped[List["User"]] = relationship(back_populates="batch")
    mentor_assignments: Mapped[List["MentorBatch"]] = relationship(back_populates="batch", cascade="all, delete-orphan")
    projects: Mapped[List["Project"]] = relationship(back_populates="batch", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Batch(name='{self.name}')>"

    def __str__(self) -> str:
        return self.name


# ── Team ──────────────────────────────────────────────────────────────────────


class Team(Base):
    """
    A team within a Batch.

    Design decisions
    ────────────────
    • Team names are GLOBALLY unique — the same name cannot exist in any
      other batch or time period.  This prevents "Team A" ambiguity.
    • start_date is set on creation; end_date is NULL while the team is
      active and auto-set to today when the last member leaves.
    • created_by stores the user.id of the intern who created the team
      (plain integer — no FK to avoid circular dependency with users).
    • Old teams are NEVER deleted — their rows are preserved with end_date
      set so history queries always work.
    """

    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), nullable=False)
    start_date: Mapped[str] = mapped_column(String, nullable=False)  # ISO date
    end_date: Mapped[Optional[str]] = mapped_column(String)  # NULL = active
    created_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # user.id (no FK — avoids circular dep)

    batch: Mapped["Batch"] = relationship(back_populates="teams")
    members: Mapped[List["User"]] = relationship(
        back_populates="team",
        foreign_keys="[User.team_id]",
    )
    memberships: Mapped[List["TeamMembership"]] = relationship(back_populates="team", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Team(name='{self.name}', batch_id={self.batch_id}, active={self.end_date is None})>"

    def __str__(self) -> str:
        return f"{self.name} ({self.batch.name if self.batch else 'No Batch'})"


# ── Institution ───────────────────────────────────────────────────────────────


class Institution(Base):
    """A Corpus institution cached locally."""

    __tablename__ = "institutions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    university_name: Mapped[Optional[str]] = mapped_column(String)
    college_name: Mapped[Optional[str]] = mapped_column(String)
    academic_stream: Mapped[Optional[str]] = mapped_column(String)
    district: Mapped[Optional[str]] = mapped_column(String)
    address: Mapped[Optional[str]] = mapped_column(String)
    code: Mapped[Optional[str]] = mapped_column(String)
    college_type: Mapped[Optional[str]] = mapped_column(String)
    management_type: Mapped[Optional[str]] = mapped_column(String)
    medium: Mapped[Optional[str]] = mapped_column(String)
    synced_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


# ── Degree ────────────────────────────────────────────────────────────────────


class Degree(Base):
    """Reference table for degree programs."""

    __tablename__ = "degrees"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    level: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    branches: Mapped[List["Branch"]] = relationship(back_populates="degree", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Degree(name='{self.name}', level='{self.level}')>"


# ── Branch ────────────────────────────────────────────────────────────────────


class Branch(Base):
    """Reference table for branch/specialization under a degree."""

    __tablename__ = "branches"
    __table_args__ = (UniqueConstraint("degree_id", "name", name="uq_branches_degree_name"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    degree_id: Mapped[int] = mapped_column(ForeignKey("degrees.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    degree: Mapped["Degree"] = relationship(back_populates="branches")

    def __repr__(self) -> str:
        return f"<Branch(name='{self.name}', degree_id={self.degree_id})>"


# ── User ──────────────────────────────────────────────────────────────────────


class User(Base):
    """
    An intern, mentor, or admin registered in the tracker.

    Field groups
    ────────────
    Auto-filled on first Corpus login (GET /api/v1/auth/me):
        name, corpus_username, email, institution_id, institution_name

    User fills in (profile completion form):
        gitlab_username, global_username, global_email, date_of_joining

    Admin assigns:
        role, batch_id

    Intern self-service:
        team_id  — set when intern creates / joins a team
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    # ── Corpus-sourced (written on first login) ───────────────────────────────
    name: Mapped[str] = mapped_column(String, nullable=False)
    corpus_username: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String, unique=True, index=True)
    institution_id: Mapped[Optional[str]] = mapped_column(String, ForeignKey("institutions.id"), index=True)
    institution_name: Mapped[Optional[str]] = mapped_column(String)

    # ── User-provided ─────────────────────────────────────────────────────────
    gitlab_username: Mapped[Optional[str]] = mapped_column(String, unique=True, index=True)
    global_username: Mapped[Optional[str]] = mapped_column(String, index=True)
    global_email: Mapped[Optional[str]] = mapped_column(String, index=True)
    date_of_joining: Mapped[Optional[str]] = mapped_column(String)
    degree_id: Mapped[Optional[int]] = mapped_column(ForeignKey("degrees.id"), nullable=True)
    branch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("branches.id"), nullable=True)

    # ── Role ──────────────────────────────────────────────────────────────────
    role: Mapped[str] = mapped_column(String, nullable=False, default="intern")

    # ── Assignments ───────────────────────────────────────────────────────────
    batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("batches.id"))
    team_id: Mapped[Optional[int]] = mapped_column(ForeignKey("teams.id"))  # current team only

    batch: Mapped[Optional["Batch"]] = relationship(back_populates="users")
    institution: Mapped[Optional["Institution"]] = relationship("Institution")
    degree: Mapped[Optional["Degree"]] = relationship("Degree")
    branch: Mapped[Optional["Branch"]] = relationship("Branch")
    team: Mapped[Optional["Team"]] = relationship(
        back_populates="members",
        foreign_keys=[team_id],
    )
    memberships: Mapped[List["TeamMembership"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    mentor_batches: Mapped[List["MentorBatch"]] = relationship(back_populates="mentor", cascade="all, delete-orphan")
    education_entries: Mapped[List["Education"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    experiences: Mapped[List["Experience"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    certifications: Mapped[List["Certification"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    volunteering_entries: Mapped[List["Volunteering"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    skills: Mapped[List["Skill"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    pinned_projects: Mapped[List["PinnedProject"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    supervisor_evaluation: Mapped[Optional["SupervisorEvaluation"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        foreign_keys="SupervisorEvaluation.user_id",
        uselist=False,
    )

    def __repr__(self) -> str:
        return f"<User(corpus_username='{self.corpus_username}', role='{self.role}')>"

    def __str__(self) -> str:
        return f"{self.name} (@{self.corpus_username})"


Member = User


# ── TeamMembership ────────────────────────────────────────────────────────────


class TeamMembership(Base):
    """
    Permanent historical record of every team a user has ever been in.

    Why this exists
    ───────────────
    users.team_id stores ONLY the current team.  When an intern moves from
    Team A → Team B, team_id is overwritten and the Team A record is lost.
    This table prevents that — every move creates a new row.

    How it works
    ────────────
    • A user joins Team A:
        INSERT (user_id, team_id=A, joined_at=today, left_at=NULL)
        UPDATE users SET team_id = A

    • User later moves to Team B:
        UPDATE team_memberships SET left_at=today WHERE user_id=X AND left_at IS NULL
        INSERT (user_id, team_id=B, joined_at=today, left_at=NULL)
        UPDATE users SET team_id = B
        -- if Team A now has 0 members: UPDATE teams SET end_date=today WHERE id=A

    • Query "who was ever in Team A?":
        SELECT * FROM team_memberships WHERE team_id = A

    • Query "where has User X been?":
        SELECT * FROM team_memberships WHERE user_id = X ORDER BY joined_at

    Invariant enforced in service code
    ───────────────────────────────────
    At most ONE row per user has left_at = NULL  (their current active team).
    """

    __tablename__ = "team_memberships"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), nullable=False, index=True)
    joined_at: Mapped[str] = mapped_column(String, nullable=False)  # ISO date
    left_at: Mapped[Optional[str]] = mapped_column(String)  # NULL = currently active

    user: Mapped["User"] = relationship(back_populates="memberships")
    team: Mapped["Team"] = relationship(back_populates="memberships")

    def __repr__(self) -> str:
        status = "active" if self.left_at is None else f"left {self.left_at}"
        return f"<TeamMembership(user_id={self.user_id}, team_id={self.team_id}, {status})>"


# ── MentorBatch ───────────────────────────────────────────────────────────────


class MentorBatch(Base):
    """
    Maps a mentor to the batches they are allowed to access (many-to-many).

    Design decisions
    ────────────────
    • One row per (mentor, batch) pair.
    • Rows are KEPT even if the user's role changes back to intern — this
      preserves the historical assignment and lets admins re-promote quickly.
    • Access enforcement is done at query time: role == "mentor" AND
      batch_id IN (SELECT batch_id FROM mentor_batches WHERE mentor_id = user.id).
    """

    __tablename__ = "mentor_batches"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    mentor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), nullable=False, index=True)

    mentor: Mapped["User"] = relationship(back_populates="mentor_batches")
    batch: Mapped["Batch"] = relationship(back_populates="mentor_assignments")

    def __repr__(self) -> str:
        return f"<MentorBatch(mentor_id={self.mentor_id}, batch_id={self.batch_id})>"


# ── MentorGroup ───────────────────────────────────────────────────────────────


class MentorGroup(Base):
    """
    A named collection of interns created by a mentor within a specific batch.

    Design decisions
    ────────────────
    • One group belongs to exactly one batch (batch_id is non-nullable).
    • Names are unique per (mentor_id, batch_id) pair — enforced by a DB
      unique constraint.
    • At least 1 member is required to create a group; removing the last
      member triggers auto-deletion in the service layer.
    • Groups are private to the creating mentor — other mentors cannot see
      or use them even if they share the same batch.
    • Admins can view all groups (organised by mentor) and delete any group.
    """

    __tablename__ = "mentor_groups"
    __table_args__ = (UniqueConstraint("mentor_id", "batch_id", "name", name="uq_mentor_group_name"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    mentor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[date] = mapped_column(Date, nullable=False)

    mentor: Mapped["User"] = relationship("User", foreign_keys=[mentor_id])
    batch: Mapped["Batch"] = relationship("Batch")
    members: Mapped[List["MentorGroupMember"]] = relationship(back_populates="group", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<MentorGroup(name='{self.name}', mentor_id={self.mentor_id}, batch_id={self.batch_id})>"


# ── MentorGroupMember ─────────────────────────────────────────────────────────


class MentorGroupMember(Base):
    """
    Join table between MentorGroup and User (intern).

    • unique(group_id, user_id) prevents duplicate membership.
    • Cascade-deleted when the parent group or the user is removed.
    """

    __tablename__ = "mentor_group_members"
    __table_args__ = (UniqueConstraint("group_id", "user_id", name="uq_mentor_group_member"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("mentor_groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    group: Mapped["MentorGroup"] = relationship(back_populates="members")
    user: Mapped["User"] = relationship("User")

    def __repr__(self) -> str:
        return f"<MentorGroupMember(group_id={self.group_id}, user_id={self.user_id})>"


# ── Hackathon ──────────────────────────────────────────────────────────────────


class Hackathon(Base):
    """A hackathon event with phases, registrations, and submissions."""

    __tablename__ = "hackathons"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("batches.id"), nullable=True, index=True)
    series_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("hackathon_series.id", ondelete="SET NULL"), nullable=True, index=True
    )
    start_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    max_team_size: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(
        String, nullable=False, default="draft", index=True
    )  # draft / active / completed / cancelled
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, onupdate=lambda: datetime.now(timezone.utc))

    phases: Mapped[List["HackathonPhase"]] = relationship(
        back_populates="hackathon", cascade="all, delete-orphan", order_by="HackathonPhase.order"
    )
    registrations: Mapped[List["HackathonRegistration"]] = relationship(
        back_populates="hackathon", cascade="all, delete-orphan"
    )
    submissions: Mapped[List["HackathonSubmission"]] = relationship(
        back_populates="hackathon", cascade="all, delete-orphan"
    )
    location: Mapped[Optional["HackathonLocation"]] = relationship(
        back_populates="hackathon", cascade="all, delete-orphan", uselist=False
    )
    series: Mapped[Optional["HackathonSeries"]] = relationship(back_populates="hackathons")
    project_links: Mapped[List["HackathonProject"]] = relationship(
        back_populates="hackathon", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Hackathon(name='{self.name}', status='{self.status}')>"


class HackathonPhase(Base):
    """A phase within a hackathon (e.g. 'Ideation', 'Development', 'Submission')."""

    __tablename__ = "hackathon_phases"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    hackathon_id: Mapped[int] = mapped_column(
        ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    submission_deadline: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    max_score: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)

    hackathon: Mapped["Hackathon"] = relationship(back_populates="phases")
    submissions: Mapped[List["HackathonSubmission"]] = relationship(
        back_populates="phase", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<HackathonPhase(name='{self.name}', hackathon_id={self.hackathon_id}, order={self.order})>"


class HackathonRegistration(Base):
    """Intern registration for a hackathon — individual or as part of a team."""

    __tablename__ = "hackathon_registrations"
    __table_args__ = (UniqueConstraint("hackathon_id", "user_id", name="uq_hackathon_registration"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    hackathon_id: Mapped[int] = mapped_column(
        ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    team_id: Mapped[Optional[int]] = mapped_column(ForeignKey("teams.id", ondelete="SET NULL"))
    registered_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    hackathon: Mapped["Hackathon"] = relationship(back_populates="registrations")
    user: Mapped["User"] = relationship("User")
    team: Mapped[Optional["Team"]] = relationship("Team")

    def __repr__(self) -> str:
        return f"<HackathonRegistration(hackathon_id={self.hackathon_id}, user_id={self.user_id})>"


class HackathonSubmission(Base):
    """A participant's submission for a specific hackathon phase."""

    __tablename__ = "hackathon_submissions"
    __table_args__ = (UniqueConstraint("phase_id", "user_id", name="uq_hackathon_phase_submission"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    hackathon_id: Mapped[int] = mapped_column(
        ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    phase_id: Mapped[int] = mapped_column(
        ForeignKey("hackathon_phases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    team_id: Mapped[Optional[int]] = mapped_column(ForeignKey("teams.id", ondelete="SET NULL"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    score: Mapped[Optional[float]] = mapped_column(Float)
    evaluator_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    evaluated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    hackathon: Mapped["Hackathon"] = relationship(back_populates="submissions")
    phase: Mapped["HackathonPhase"] = relationship(back_populates="submissions")
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
    evaluator: Mapped[Optional["User"]] = relationship("User", foreign_keys=[evaluator_id])
    team: Mapped[Optional["Team"]] = relationship("Team")
    files: Mapped[List["HackathonSubmissionFile"]] = relationship(
        back_populates="submission", cascade="all, delete-orphan", order_by="HackathonSubmissionFile.order"
    )

    def __repr__(self) -> str:
        return f"<HackathonSubmission(phase_id={self.phase_id}, user_id={self.user_id}, score={self.score})>"


class HackathonSubmissionFile(Base):
    """A single file attached to a hackathon submission."""

    __tablename__ = "hackathon_submission_files"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    submission_id: Mapped[int] = mapped_column(
        ForeignKey("hackathon_submissions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_url: Mapped[str] = mapped_column(String, nullable=False)
    order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    submission: Mapped["HackathonSubmission"] = relationship(back_populates="files")

    def __repr__(self) -> str:
        return f"<HackathonSubmissionFile(submission_id={self.submission_id}, file_url='{self.file_url}')>"


class HackathonLocation(Base):
    """Physical location of a hackathon — venue, address, and coordinates."""

    __tablename__ = "hackathon_locations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    hackathon_id: Mapped[int] = mapped_column(
        ForeignKey("hackathons.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    venue_name: Mapped[str] = mapped_column(String, nullable=False)
    address: Mapped[Optional[str]] = mapped_column(Text)
    coordinates: Mapped[Optional[str]] = mapped_column(Geography(geometry_type="POINT", srid=4326))

    hackathon: Mapped["Hackathon"] = relationship(back_populates="location")

    def __repr__(self) -> str:
        return f"<HackathonLocation(hackathon_id={self.hackathon_id}, venue='{self.venue_name}')>"


class HackathonSeries(Base):
    """A recurring series of hackathons (e.g. weekly sprints, monthly challenges)."""

    __tablename__ = "hackathon_series"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("batches.id"), nullable=True, index=True)
    frequency: Mapped[str] = mapped_column(String, nullable=False)  # daily / weekly / monthly / custom
    interval: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    custom_dates: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="JSON array of ISO datetime strings for custom frequency."
    )
    start_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    duration_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    max_team_size: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    hackathons: Mapped[List["Hackathon"]] = relationship(back_populates="series")
    batch: Mapped[Optional["Batch"]] = relationship("Batch")

    def __repr__(self) -> str:
        return f"<HackathonSeries(name='{self.name}', frequency='{self.frequency}')>"


class HackathonProject(Base):
    """A GitLab project linked to a hackathon submission, with validated team members."""

    __tablename__ = "hackathon_projects"
    __table_args__ = (UniqueConstraint("submission_id", "gitlab_project_id", name="uq_hackathon_project"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    hackathon_id: Mapped[int] = mapped_column(
        ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    submission_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("hackathon_submissions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    gitlab_project_id: Mapped[int] = mapped_column(Integer, nullable=False)
    project_path: Mapped[str] = mapped_column(String, nullable=False)
    team_members: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="JSON array of GitLab usernames validated as project members."
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    hackathon: Mapped["Hackathon"] = relationship("Hackathon")
    submission: Mapped[Optional["HackathonSubmission"]] = relationship("HackathonSubmission")

    def __repr__(self) -> str:
        return f"<HackathonProject(hackathon_id={self.hackathon_id}, project='{self.project_path}')>"


class Project(Base):
    """
    A GitLab project reference linked to a batch.
    """

    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("batch_id", "gitlab_project_id", name="uq_batch_project"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id", ondelete="CASCADE"), nullable=False, index=True)
    gitlab_project_id: Mapped[int] = mapped_column(Integer, nullable=False)
    path: Mapped[str] = mapped_column(String, nullable=False)
    deployment_url: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    batch: Mapped["Batch"] = relationship(back_populates="projects")

    def __repr__(self) -> str:
        return f"<Project(id={self.gitlab_project_id}, path='{self.path}', batch_id={self.batch_id})>"


# ── Profile Sections (LinkedIn-style) ─────────────────────────────────────────


class Education(Base):
    """Education entry on an intern's profile."""

    __tablename__ = "education"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    institution_name: Mapped[str] = mapped_column(String(255), nullable=False)
    degree: Mapped[Optional[str]] = mapped_column(String(255))
    field_of_study: Mapped[Optional[str]] = mapped_column(String(255))
    start_date: Mapped[Optional[date]] = mapped_column(Date)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    grade: Mapped[Optional[str]] = mapped_column(String(50))
    description: Mapped[Optional[str]] = mapped_column(Text)

    user: Mapped["User"] = relationship(back_populates="education_entries")

    def __repr__(self) -> str:
        return f"<Education(id={self.id}, institution='{self.institution_name}', user_id={self.user_id})>"


class Experience(Base):
    """Experience entry on an intern's profile."""

    __tablename__ = "experience"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    organization: Mapped[str] = mapped_column(String(255), nullable=False)
    employment_type: Mapped[Optional[str]] = mapped_column(String(50))
    location: Mapped[Optional[str]] = mapped_column(String(255))
    start_date: Mapped[Optional[date]] = mapped_column(Date)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    description: Mapped[Optional[str]] = mapped_column(Text)

    user: Mapped["User"] = relationship(back_populates="experiences")

    def __repr__(self) -> str:
        return f"<Experience(id={self.id}, title='{self.title}', organization='{self.organization}')>"


class Certification(Base):
    """Certification entry on an intern's profile."""

    __tablename__ = "certifications"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    issuing_organization: Mapped[str] = mapped_column(String(255), nullable=False)
    issue_date: Mapped[Optional[date]] = mapped_column(Date)
    expiration_date: Mapped[Optional[date]] = mapped_column(Date)
    credential_id: Mapped[Optional[str]] = mapped_column(String(255))
    credential_url: Mapped[Optional[str]] = mapped_column(String(500))

    user: Mapped["User"] = relationship(back_populates="certifications")

    def __repr__(self) -> str:
        return f"<Certification(id={self.id}, name='{self.name}', user_id={self.user_id})>"


class Volunteering(Base):
    """Volunteering entry on an intern's profile."""

    __tablename__ = "volunteering"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    organization: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Optional[str]] = mapped_column(String(255))
    cause: Mapped[Optional[str]] = mapped_column(String(255))
    start_date: Mapped[Optional[date]] = mapped_column(Date)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    description: Mapped[Optional[str]] = mapped_column(Text)

    user: Mapped["User"] = relationship(back_populates="volunteering_entries")

    def __repr__(self) -> str:
        return f"<Volunteering(id={self.id}, organization='{self.organization}', user_id={self.user_id})>"


class Skill(Base):
    """Skill tag on an intern's profile."""

    __tablename__ = "skills"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_skill_user_name"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    proficiency: Mapped[Optional[str]] = mapped_column(String(20))

    user: Mapped["User"] = relationship(back_populates="skills")

    def __repr__(self) -> str:
        return f"<Skill(id={self.id}, name='{self.name}', user_id={self.user_id})>"


class PinnedProject(Base):
    """A project pinned by an intern to display on their profile."""

    __tablename__ = "pinned_projects"
    __table_args__ = (UniqueConstraint("user_id", "project_id", name="uq_pinned_project"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    user: Mapped["User"] = relationship(back_populates="pinned_projects")
    project: Mapped["Project"] = relationship()

    def __repr__(self) -> str:
        return f"<PinnedProject(user_id={self.user_id}, project_id={self.project_id})>"


# ── SupervisorEvaluation ──────────────────────────────────────────────────────


class SupervisorEvaluation(Base):
    """One supervisor evaluation per intern."""

    __tablename__ = "supervisor_evaluations"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    evaluated_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    overall_performance: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    additional_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    user: Mapped["User"] = relationship(back_populates="supervisor_evaluation", foreign_keys=[user_id])
    evaluator: Mapped["User"] = relationship("User", foreign_keys=[evaluated_by])
    ratings: Mapped[List["SupervisorEvaluationRating"]] = relationship(
        back_populates="evaluation", cascade="all, delete-orphan"
    )


class SupervisorEvaluationRating(Base):
    """A rating for one supervisor evaluation parameter."""

    __tablename__ = "supervisor_evaluation_ratings"
    __table_args__ = (
        UniqueConstraint("evaluation_id", "parameter_key", name="uq_supervisor_evaluation_rating_parameter"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(
        ForeignKey("supervisor_evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parameter_key: Mapped[str] = mapped_column(String(50), nullable=False)
    rating: Mapped[str] = mapped_column(String(20), nullable=False)

    evaluation: Mapped["SupervisorEvaluation"] = relationship(back_populates="ratings")
