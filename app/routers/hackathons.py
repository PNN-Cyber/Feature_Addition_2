# app/routers/hackathons.py

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional, List
from datetime import date, datetime
from sqlalchemy.orm import Session
from pydantic import BaseModel

from src.internship_activity_tracker.infrastructure.database import get_session
from src.internship_activity_tracker.infrastructure.models import Hackathon, HackathonSubmission, HackathonTeam
from app.dependencies import get_current_user
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(prefix="/api/hackathons", tags=["hackathons"])

# ── Schemas ──────────────────────────────────────────────────────────────────

class HackathonBase(BaseModel):
    name: str
    description: Optional[str] = None
    start_date: str  # ISO date
    end_date: str    # ISO date
    max_teams: Optional[int] = None
    max_participants: Optional[int] = None

class HackathonCreate(HackathonBase):
    pass

class HackathonResponse(HackathonBase):
    id: int
    status: str
    teams_count: int = 0
    submissions_count: int = 0
    created_at: str
    updated_at: str
    
    class Config:
        from_attributes = True

# ── Routes ──────────────────────────────────────────────────────────────────

@router.get("/", response_model=List[HackathonResponse])
async def list_hackathons(
    status: Optional[str] = Query(None, pattern="^(upcoming|ongoing|completed)$"),
    search: Optional[str] = None,  # ← ADD THIS LINE
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user)
):
    """List all hackathons with filters."""
    query = session.query(Hackathon)
    
    # Filter by status (auto-calculate)
    if status:
        hackathons = query.all()
        if status == "upcoming":
            hackathons = [h for h in hackathons if h.status == "upcoming"]
        elif status == "ongoing":
            hackathons = [h for h in hackathons if h.status == "ongoing"]
        elif status == "completed":
            hackathons = [h for h in hackathons if h.status == "completed"]
    else:
        hackathons = query.all()
    
    # Search by name
    if search:
        hackathons = [h for h in hackathons if search.lower() in h.name.lower()]
    
    # Date range filter
    if from_date:
        hackathons = [h for h in hackathons if h.end_date >= from_date]
    if to_date:
        hackathons = [h for h in hackathons if h.start_date <= to_date]
    
    # Pagination
    total = len(hackathons)
    hackathons = hackathons[skip:skip + limit]
    
    # Build response with counts
    result = []
    for h in hackathons:
        teams_count = session.query(HackathonTeam).filter(
            HackathonTeam.hackathon_id == h.id
        ).count()
        
        submissions_count = session.query(HackathonSubmission).filter(
            HackathonSubmission.hackathon_id == h.id
        ).count()
        
        result.append({
            "id": h.id,
            "name": h.name,
            "description": h.description,
            "start_date": h.start_date,
            "end_date": h.end_date,
            "max_teams": h.max_teams,
            "max_participants": h.max_participants,
            "status": h.status,
            "teams_count": teams_count,
            "submissions_count": submissions_count,
            "created_at": h.created_at,
            "updated_at": h.updated_at,
        })
    
    return result
@router.get("/{hackathon_id}", response_model=HackathonResponse)
async def get_hackathon(
    hackathon_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user)
):
    """Get a single hackathon with details."""
    hackathon = session.query(Hackathon).filter(Hackathon.id == hackathon_id).first()
    if not hackathon:
        raise HTTPException(404, "Hackathon not found")
    
    teams_count = session.query(HackathonTeam).filter(
        HackathonTeam.hackathon_id == hackathon.id
    ).count()
    
    submissions_count = session.query(HackathonSubmission).filter(
        HackathonSubmission.hackathon_id == hackathon.id
    ).count()
    
    return {
        "id": hackathon.id,
        "name": hackathon.name,
        "description": hackathon.description,
        "start_date": hackathon.start_date,
        "end_date": hackathon.end_date,
        "max_teams": hackathon.max_teams,
        "max_participants": hackathon.max_participants,
        "status": hackathon.status,
        "teams_count": teams_count,
        "submissions_count": submissions_count,
        "created_at": hackathon.created_at,
        "updated_at": hackathon.updated_at,
    }

@router.post("/", response_model=HackathonResponse)
async def create_hackathon(
    hackathon: HackathonCreate,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user)
):
    """Create a new hackathon (admin only)."""
    if user.role != "admin":
        raise HTTPException(403, "Only admins can create hackathons")
    
    now = datetime.now().isoformat()
    
    new_hackathon = Hackathon(
        name=hackathon.name,
        description=hackathon.description,
        start_date=hackathon.start_date,
        end_date=hackathon.end_date,
        max_teams=hackathon.max_teams,
        max_participants=hackathon.max_participants,
        created_at=now,
        updated_at=now,
        created_by=user.id,
    )
    
    session.add(new_hackathon)
    session.commit()
    session.refresh(new_hackathon)
    
    return {
        "id": new_hackathon.id,
        "name": new_hackathon.name,
        "description": new_hackathon.description,
        "start_date": new_hackathon.start_date,
        "end_date": new_hackathon.end_date,
        "max_teams": new_hackathon.max_teams,
        "max_participants": new_hackathon.max_participants,
        "status": new_hackathon.status,
        "teams_count": 0,
        "submissions_count": 0,
        "created_at": new_hackathon.created_at,
        "updated_at": new_hackathon.updated_at,
    }