from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.dependencies import get_corpus_token, get_current_user, get_db
from app.schemas.standup import StandupResponse
from app.session_store import get_session
from internship_activity_tracker.application import standup_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Standup"])


@router.get("", response_model=StandupResponse)
def get_standup_overview(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return StandupResponse(data=standup_service.standup_overview(db, current_user))


@router.get("/users/search", response_model=dict[str, Any])
def search_standup_users(
    query: str = Query("", min_length=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return standup_service.search_standup_users(db, current_user, query)


@router.get("/verify/interns/{corpus_username}", response_model=dict[str, Any])
def verify_standup_intern(
    corpus_username: str,
    request: Request,
    date: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    return standup_service.verify_user_standup(
        db,
        current_user,
        corpus_token,
        corpus_username,
        date,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )


@router.get("/status/daily", response_model=dict[str, Any])
def get_standup_daily_status(
    request: Request,
    date: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    return standup_service.get_daily_team_status(
        db,
        current_user,
        corpus_token,
        date,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )


@router.get("/status/weekly", response_model=dict[str, Any])
def get_standup_weekly_status(
    request: Request,
    date: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    return standup_service.get_weekly_team_status(
        db,
        current_user,
        corpus_token,
        date,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )


@router.get("/analytics", response_model=dict[str, Any])
def get_standup_analytics(
    request: Request,
    start: str = Query(...),
    end: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    return standup_service.get_standup_analytics(
        db,
        current_user,
        corpus_token,
        start,
        end,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )


@router.post("/refresh", response_model=dict[str, Any])
def refresh_standup_snapshot(
    request: Request,
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    browser_session = get_session(request)
    if browser_session is None:
        return {"status": "ok", "invalidated": False}
    with browser_session.standup_snapshot_lock:
        browser_session.standup_snapshot.clear()
    return {"status": "ok", "invalidated": True}


@router.get('/users/{corpus_username}/audios', response_model=list[dict[str, Any]])
def get_standup_user_audios(
    corpus_username: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    return standup_service.get_user_audios(
        db,
        current_user,
        corpus_token,
        corpus_username,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )


@router.get('/records/{record_id}/url', response_model=dict[str, Any])
def get_standup_record_url(
    record_id: str,
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    return standup_service.get_record_url(corpus_token, record_id)
