from __future__ import annotations

from typing import Any

import requests
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel

# pyrefly: ignore [missing-import]
from app.dependencies import get_corpus_token, get_current_user
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Corpus Proxy"])


class LocationVerifyRequest(BaseModel):
    latitude: float
    longitude: float


def _corpus_client(token: str) -> CorpusClient:
    client = CorpusClient()
    client.token = token
    return client


def _proxy_error(exc: requests.HTTPError) -> HTTPException:
    response = exc.response
    if response is None:
        return HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Corpus request failed.",
        )
    detail: Any
    try:
        payload = response.json()
        detail = payload.get("detail", payload)
    except Exception:
        detail = response.text.strip() or f"Corpus request failed: {response.status_code}"
    return HTTPException(status_code=response.status_code, detail=detail)


@router.get("/proxy/api/v1/categories/")
def get_categories(
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    client = _corpus_client(corpus_token)
    try:
        return client.fetch_categories()
    except requests.HTTPError as exc:
        raise _proxy_error(exc) from exc


@router.get("/proxy/api/v1/records/tags/suggest")
def suggest_tags(
    query: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(10, ge=1, le=100),
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    client = _corpus_client(corpus_token)
    try:
        return client.suggest_tags(query=query, limit=limit)
    except requests.HTTPError as exc:
        raise _proxy_error(exc) from exc


@router.post("/location/verify-location")
def verify_location(
    body: LocationVerifyRequest,
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    client = _corpus_client(corpus_token)
    try:
        return client.verify_location(latitude=body.latitude, longitude=body.longitude)
    except requests.HTTPError as exc:
        raise _proxy_error(exc) from exc


@router.post("/records/upload/chunk")
async def upload_chunk(
    chunk: UploadFile = File(...),
    filename: str = Form(...),
    chunk_index: int = Form(...),
    total_chunks: int = Form(...),
    upload_uuid: str = Form(...),
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    client = _corpus_client(corpus_token)
    chunk_bytes = await chunk.read()
    try:
        return client.upload_chunk(
            chunk_bytes=chunk_bytes,
            chunk_filename=chunk.filename or filename,
            filename=filename,
            chunk_index=chunk_index,
            total_chunks=total_chunks,
            upload_uuid=upload_uuid,
        )
    except requests.HTTPError as exc:
        raise _proxy_error(exc) from exc


@router.post("/records/upload")
async def finalize_upload(
    upload_uuid: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    category_ids: str = Form(...),
    tags: str = Form(...),
    user_id: str = Form(...),
    media_type: str = Form(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    use_uid_filename: str = Form(...),
    total_chunks: int = Form(...),
    filename: str = Form(...),
    release_rights: str = Form(...),
    language: str = Form(...),
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    client = _corpus_client(corpus_token)
    try:
        return client.finalize_upload(
            {
                "upload_uuid": upload_uuid,
                "title": title,
                "description": description,
                "category_ids": category_ids,
                "tags": tags,
                "user_id": user_id,
                "media_type": media_type,
                "latitude": latitude,
                "longitude": longitude,
                "use_uid_filename": use_uid_filename,
                "total_chunks": total_chunks,
                "filename": filename,
                "release_rights": release_rights,
                "language": language,
            }
        )
    except requests.HTTPError as exc:
        raise _proxy_error(exc) from exc
