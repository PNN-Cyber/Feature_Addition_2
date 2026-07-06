from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.infrastructure.models import ProfileProject


def create_project(session: Session, user_id: int, data: dict) -> ProfileProject:
    project = ProfileProject(
        user_id=user_id,
        title=data["title"],
        description=data.get("description"),
        tech_stack=data.get("tech_stack"),
        project_url=data.get("project_url"),
        repo_url=data.get("repo_url"),
        gitlab_project_path=data.get("gitlab_project_path"),
        start_date=data.get("start_date"),
        end_date=data.get("end_date"),
    )
    session.add(project)
    session.flush()
    return project


def get_project(session: Session, project_id: int) -> ProfileProject | None:
    return session.get(ProfileProject, project_id)


def list_projects_by_user_id(session: Session, user_id: int) -> list[ProfileProject]:
    return list(
        session.scalars(
            select(ProfileProject)
            .where(ProfileProject.user_id == user_id)
            .order_by(ProfileProject.start_date.desc(), ProfileProject.id.desc())
        ).all()
    )


def update_project(session: Session, project: ProfileProject, data: dict) -> ProfileProject:
    for field in (
        "title",
        "description",
        "tech_stack",
        "project_url",
        "repo_url",
        "gitlab_project_path",
        "start_date",
        "end_date",
    ):
        if field in data:
            setattr(project, field, data[field])
    session.flush()
    return project


def delete_project(session: Session, project: ProfileProject) -> None:
    session.delete(project)
    session.flush()
