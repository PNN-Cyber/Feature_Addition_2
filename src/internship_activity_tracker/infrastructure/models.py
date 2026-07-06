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

from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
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
    institution_id: Mapped[Optional[str]] = mapped_column(String, index=True)
    institution_name: Mapped[Optional[str]] = mapped_column(String)

    # ── User-provided ─────────────────────────────────────────────────────────
    gitlab_username: Mapped[Optional[str]] = mapped_column(String, unique=True, index=True)
    global_username: Mapped[Optional[str]] = mapped_column(String, index=True)
    global_email: Mapped[Optional[str]] = mapped_column(String, index=True)
    date_of_joining: Mapped[Optional[str]] = mapped_column(String)

    # ── Role ──────────────────────────────────────────────────────────────────
    role: Mapped[str] = mapped_column(String, nullable=False, default="intern")

    # ── Assignments ───────────────────────────────────────────────────────────
    batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("batches.id"))
    team_id: Mapped[Optional[int]] = mapped_column(ForeignKey("teams.id"))  # current team only

    batch: Mapped[Optional["Batch"]] = relationship(back_populates="users")
    team: Mapped[Optional["Team"]] = relationship(
        back_populates="members",
        foreign_keys=[team_id],
    )
    memberships: Mapped[List["TeamMembership"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    mentor_batches: Mapped[List["MentorBatch"]] = relationship(back_populates="mentor", cascade="all, delete-orphan")
    skills: Mapped[List["Skill"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    skill_assessments: Mapped[List["SkillAssessment"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    allotment_preferences: Mapped[List["AllotmentPreference"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    allotment_result: Mapped[Optional["AllotmentResult"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        uselist=False,
        foreign_keys="[AllotmentResult.user_id]",
    )
    student_coordinators: Mapped[List["StudentCoordinator"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        foreign_keys="[StudentCoordinator.user_id]",
    )

    def __repr__(self) -> str:
        return f"<User(corpus_username='{self.corpus_username}', role='{self.role}')>"

    def __str__(self) -> str:
        return f"{self.name} (@{self.corpus_username})"


class Skill(Base):
    """Skill tag added by an intern to their profile."""

    __tablename__ = "skills"

    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_skill_user_name"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)

    proficiency: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
    )

    user: Mapped["User"] = relationship(
        back_populates="skills",
    )

    def __repr__(self) -> str:
        return f"<Skill(user_id={self.user_id}, name='{self.name}')>"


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


# ── Skill Assessment (from #104) ──────────────────────────────────────────────


class SkillAssessment(Base):
    """Baseline/final skill assessment for an intern."""

    __tablename__ = "skill_assessments"
    __table_args__ = (UniqueConstraint("user_id", "skill_name", "phase", name="uq_skill_assessment_user_name_phase"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_name: Mapped[str] = mapped_column(String(100), nullable=False)
    proficiency: Mapped[str] = mapped_column(String(20), nullable=False)
    phase: Mapped[str] = mapped_column(String(10), nullable=False)
    assessed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    user: Mapped["User"] = relationship(back_populates="skill_assessments")

    def __repr__(self) -> str:
        return f"<SkillAssessment(user_id={self.user_id}, skill_name='{self.skill_name}', phase='{self.phase}')>"


# ── Project/Opening Bank Allotment Models (from #119) ─────────────────────────


class ProjectOpening(Base):
    """A project opening for merit/preference-based allotment."""

    __tablename__ = "project_openings"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    required_skills: Mapped[Optional[dict | list]] = mapped_column(JSON, nullable=True)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Relationships
    batch: Mapped["Batch"] = relationship()
    creator: Mapped[Optional["User"]] = relationship(foreign_keys=[created_by])
    preferences: Mapped[List["AllotmentPreference"]] = relationship(
        back_populates="opening", cascade="all, delete-orphan"
    )
    results: Mapped[List["AllotmentResult"]] = relationship(back_populates="opening")

    def __repr__(self) -> str:
        return f"<ProjectOpening(id={self.id}, title='{self.title}', capacity={self.capacity})>"


class AllotmentPreference(Base):
    """Intern's preference rank for project openings."""

    __tablename__ = "allotment_preferences"
    __table_args__ = (UniqueConstraint("user_id", "opening_id", name="uq_allotment_preference_user_opening"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    opening_id: Mapped[int] = mapped_column(
        ForeignKey("project_openings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    user: Mapped["User"] = relationship(back_populates="allotment_preferences")
    opening: Mapped["ProjectOpening"] = relationship(back_populates="preferences")

    def __repr__(self) -> str:
        return f"<AllotmentPreference(user_id={self.user_id}, opening_id={self.opening_id}, rank={self.rank})>"


class AllotmentResult(Base):
    """Final allotment result for an intern."""

    __tablename__ = "allotment_results"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    opening_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("project_openings.id"),
        nullable=True,
    )
    matched_preference_rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    skill_fit_score: Mapped[Optional[float]] = mapped_column(Numeric(5, 2), nullable=True)
    finalized_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    finalized_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    user: Mapped["User"] = relationship(back_populates="allotment_result", foreign_keys=[user_id])
    opening: Mapped[Optional["ProjectOpening"]] = relationship(back_populates="results", foreign_keys=[opening_id])
    finalizer: Mapped[Optional["User"]] = relationship(foreign_keys=[finalized_by])

    def __repr__(self) -> str:
        return f"<AllotmentResult(user_id={self.user_id}, opening_id={self.opening_id})>"


# ── Student Coordinator Designation (from #120) ──────────────────────────────


class StudentCoordinator(Base):
    """Batch-wide student representative (intern)."""

    __tablename__ = "student_coordinators"
    __table_args__ = (UniqueConstraint("user_id", "batch_id", name="uq_student_coordinator_user_batch"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assigned_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship(back_populates="student_coordinators", foreign_keys=[user_id])
    batch: Mapped["Batch"] = relationship()
    assigner: Mapped[Optional["User"]] = relationship(foreign_keys=[assigned_by])

    def __repr__(self) -> str:
        status = "active" if self.revoked_at is None else f"revoked {self.revoked_at}"
        return f"<StudentCoordinator(user_id={self.user_id}, batch_id={self.batch_id}, {status})>"
