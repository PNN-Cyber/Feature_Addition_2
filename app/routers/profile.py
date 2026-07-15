from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.profile import (
    CertificationPayload,
    CertificationRecord,
    CertificationUpdatePayload,
    EducationPayload,
    EducationRecord,
    EducationUpdatePayload,
    ExperiencePayload,
    ExperienceRecord,
    ExperienceUpdatePayload,
    FullProfileRecord,
    ProfileProjectPayload,
    ProfileProjectRecord,
    ProfileProjectUpdatePayload,
    SkillPayload,
    SkillRecord,
    SkillUpdatePayload,
    VolunteeringPayload,
    VolunteeringRecord,
    VolunteeringUpdatePayload,
)
from internship_activity_tracker.application import profile_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Profile"])

_401 = {401: {"description": "Corpus login required."}}


# ── Education ─────────────────────────────────────────────────────────────────


@router.get(
    "/education",
    response_model=list[EducationRecord],
    summary="List Education",
    description="Returns all education entries for the authenticated user.",
    response_description="List of education entries.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_education(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [EducationRecord(**e) for e in profile_service.list_education(db, current_user)]


@router.post(
    "/education",
    response_model=EducationRecord,
    summary="Create Education Entry",
    description="Add a new education entry to your profile.",
    response_description="The created education entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def create_education(
    payload: EducationPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return EducationRecord(**profile_service.create_education(db, current_user, payload.model_dump(exclude_unset=True)))


@router.patch(
    "/education/{entry_id}",
    response_model=EducationRecord,
    summary="Update Education Entry",
    description="Update an existing education entry. Only the owner can edit.",
    response_description="The updated education entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def update_education(
    entry_id: int,
    payload: EducationUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return EducationRecord(
        **profile_service.update_education(db, current_user, entry_id, payload.model_dump(exclude_unset=True))
    )


@router.delete(
    "/education/{entry_id}",
    summary="Delete Education Entry",
    description="Delete an education entry. Only the owner can delete.",
    response_description="Status ok.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def delete_education(entry_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    profile_service.delete_education(db, current_user, entry_id)
    return {"status": "ok"}


# ── Experience ────────────────────────────────────────────────────────────────


@router.get(
    "/experience",
    response_model=list[ExperienceRecord],
    summary="List Experience",
    description="Returns all experience entries for the authenticated user.",
    response_description="List of experience entries.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_experience(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [ExperienceRecord(**e) for e in profile_service.list_experience(db, current_user)]


@router.post(
    "/experience",
    response_model=ExperienceRecord,
    summary="Create Experience Entry",
    description="Add a new experience entry to your profile.",
    response_description="The created experience entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def create_experience(
    payload: ExperiencePayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return ExperienceRecord(
        **profile_service.create_experience(db, current_user, payload.model_dump(exclude_unset=True))
    )


@router.patch(
    "/experience/{entry_id}",
    response_model=ExperienceRecord,
    summary="Update Experience Entry",
    description="Update an existing experience entry. Only the owner can edit.",
    response_description="The updated experience entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def update_experience(
    entry_id: int,
    payload: ExperienceUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ExperienceRecord(
        **profile_service.update_experience(db, current_user, entry_id, payload.model_dump(exclude_unset=True))
    )


@router.delete(
    "/experience/{entry_id}",
    summary="Delete Experience Entry",
    description="Delete an experience entry. Only the owner can delete.",
    response_description="Status ok.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def delete_experience(entry_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    profile_service.delete_experience(db, current_user, entry_id)
    return {"status": "ok"}


# ── Certification ─────────────────────────────────────────────────────────────


@router.get(
    "/certifications",
    response_model=list[CertificationRecord],
    summary="List Certifications",
    description="Returns all certification entries for the authenticated user.",
    response_description="List of certification entries.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_certifications(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [CertificationRecord(**c) for c in profile_service.list_certifications(db, current_user)]


@router.post(
    "/certifications",
    response_model=CertificationRecord,
    summary="Create Certification Entry",
    description="Add a new certification entry to your profile.",
    response_description="The created certification entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def create_certification(
    payload: CertificationPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return CertificationRecord(
        **profile_service.create_certification(db, current_user, payload.model_dump(exclude_unset=True))
    )


@router.patch(
    "/certifications/{entry_id}",
    response_model=CertificationRecord,
    summary="Update Certification Entry",
    description="Update an existing certification entry. Only the owner can edit.",
    response_description="The updated certification entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def update_certification(
    entry_id: int,
    payload: CertificationUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return CertificationRecord(
        **profile_service.update_certification(db, current_user, entry_id, payload.model_dump(exclude_unset=True))
    )


@router.delete(
    "/certifications/{entry_id}",
    summary="Delete Certification Entry",
    description="Delete a certification entry. Only the owner can delete.",
    response_description="Status ok.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def delete_certification(entry_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    profile_service.delete_certification(db, current_user, entry_id)
    return {"status": "ok"}


# ── Projects ──────────────────────────────────────────────────────────────────


@router.get(
    "/projects",
    response_model=list[ProfileProjectRecord],
    summary="List Profile Projects",
    description="Returns all project entries for the authenticated user.",
    response_description="List of project entries.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_projects(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [ProfileProjectRecord(**p) for p in profile_service.list_projects(db, current_user)]


@router.post(
    "/projects",
    response_model=ProfileProjectRecord,
    summary="Create Profile Project Entry",
    description="Add a new project entry to your profile.",
    response_description="The created project entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def create_project(
    payload: ProfileProjectPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return ProfileProjectRecord(
        **profile_service.create_project(db, current_user, payload.model_dump(exclude_unset=True))
    )


@router.patch(
    "/projects/{entry_id}",
    response_model=ProfileProjectRecord,
    summary="Update Profile Project Entry",
    description="Update an existing project entry. Only the owner can edit.",
    response_description="The updated project entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def update_project(
    entry_id: int,
    payload: ProfileProjectUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ProfileProjectRecord(
        **profile_service.update_project(db, current_user, entry_id, payload.model_dump(exclude_unset=True))
    )


@router.delete(
    "/projects/{entry_id}",
    summary="Delete Profile Project Entry",
    description="Delete a project entry. Only the owner can delete.",
    response_description="Status ok.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def delete_project(entry_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    profile_service.delete_project(db, current_user, entry_id)
    return {"status": "ok"}


# ── Volunteering ──────────────────────────────────────────────────────────────


@router.get(
    "/volunteering",
    response_model=list[VolunteeringRecord],
    summary="List Volunteering",
    description="Returns all volunteering entries for the authenticated user.",
    response_description="List of volunteering entries.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_volunteering(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [VolunteeringRecord(**v) for v in profile_service.list_volunteering(db, current_user)]


@router.post(
    "/volunteering",
    response_model=VolunteeringRecord,
    summary="Create Volunteering Entry",
    description="Add a new volunteering entry to your profile.",
    response_description="The created volunteering entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def create_volunteering(
    payload: VolunteeringPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return VolunteeringRecord(
        **profile_service.create_volunteering(db, current_user, payload.model_dump(exclude_unset=True))
    )


@router.patch(
    "/volunteering/{entry_id}",
    response_model=VolunteeringRecord,
    summary="Update Volunteering Entry",
    description="Update an existing volunteering entry. Only the owner can edit.",
    response_description="The updated volunteering entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def update_volunteering(
    entry_id: int,
    payload: VolunteeringUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return VolunteeringRecord(
        **profile_service.update_volunteering(db, current_user, entry_id, payload.model_dump(exclude_unset=True))
    )


@router.delete(
    "/volunteering/{entry_id}",
    summary="Delete Volunteering Entry",
    description="Delete a volunteering entry. Only the owner can delete.",
    response_description="Status ok.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def delete_volunteering(entry_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    profile_service.delete_volunteering(db, current_user, entry_id)
    return {"status": "ok"}


# ── Skills ────────────────────────────────────────────────────────────────────


@router.get(
    "/skills",
    response_model=list[SkillRecord],
    summary="List Skills",
    description="Returns all skill entries for the authenticated user.",
    response_description="List of skill entries.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_skills(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [SkillRecord(**s) for s in profile_service.list_skills(db, current_user)]


@router.post(
    "/skills",
    response_model=SkillRecord,
    summary="Add Skill",
    description="Add a new skill to your profile. Skill names are case-insensitive and unique per user.",
    response_description="The created skill entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def create_skill(payload: SkillPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return SkillRecord(**profile_service.create_skill(db, current_user, payload.model_dump(exclude_unset=True)))


@router.patch(
    "/skills/{entry_id}",
    response_model=SkillRecord,
    summary="Update Skill",
    description="Update an existing skill entry. Only the owner can edit.",
    response_description="The updated skill entry.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def update_skill(
    entry_id: int,
    payload: SkillUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return SkillRecord(
        **profile_service.update_skill(db, current_user, entry_id, payload.model_dump(exclude_unset=True))
    )


@router.delete(
    "/skills/{entry_id}",
    summary="Delete Skill",
    description="Remove a skill from your profile.",
    response_description="Status ok.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def delete_skill(entry_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    profile_service.delete_skill(db, current_user, entry_id)
    return {"status": "ok"}


# ── Full Profile ──────────────────────────────────────────────────────────────


@router.get(
    "/full",
    response_model=FullProfileRecord,
    summary="Get My Full Profile",
    description="Returns all profile sections (education, experience, certifications, projects, volunteering, skills) for the authenticated user.",
    response_description="Full profile with all sections.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_my_full_profile(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return FullProfileRecord(**profile_service.get_full_profile(db, current_user))


@router.get(
    "/users/{user_id}/full",
    response_model=FullProfileRecord,
    summary="Get User Full Profile",
    description="Returns all profile sections for a specific user. Mentors can view interns in their batch; admins can view anyone.",
    response_description="Full profile with all sections.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, 403: {"description": "Access denied."}, 404: {"description": "User not found."}},
)
def get_user_full_profile(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from internship_activity_tracker.application.user_service import get_user

    get_user(db, current_user, user_id)
    return FullProfileRecord(**profile_service.get_full_profile(db, current_user, target_user_id=user_id))
