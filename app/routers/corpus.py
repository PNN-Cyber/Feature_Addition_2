from __future__ import annotations

import json
from typing import Any

import requests
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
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


def _resolve_language_code(client: CorpusClient, language: str) -> str:
    normalized = language.strip().lower()
    if not normalized:
        raise HTTPException(
            status_code=422,
            detail="Field 'language' is required and must not be blank.",
        )

    try:
        languages = client.fetch_languages()
    except requests.HTTPError as exc:
        raise _proxy_error(exc) from exc

    for item in languages:
        code = str(item.get("code") or "").strip()
        name = str(item.get("name") or "").strip()
        if normalized == code.lower() and code:
            return code
        if normalized == name.lower() and code:
            return code

    raise HTTPException(
        status_code=422,
        detail=f"Unknown language '{language}'.",
    )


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


@router.get("/proxy/api/v1/languages")
def get_languages(
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    client = _corpus_client(corpus_token)
    try:
        return client.fetch_languages()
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


def _parse_form_list(form: Any, key: str) -> list[str]:
    raw_values = form.getlist(key)
    if not raw_values and not key.endswith("[]"):
        raw_values = form.getlist(f"{key}[]")

    parsed_items: list[str] = []
    for val in raw_values:
        val_str = str(val).strip()
        if not val_str:
            continue
        if val_str.startswith("[") and val_str.endswith("]"):
            try:
                decoded = json.loads(val_str)
                if isinstance(decoded, list):
                    for item in decoded:
                        if item is None:
                            continue
                        item_str = str(item).strip()
                        if item_str:
                            parsed_items.append(item_str)
                else:
                    if decoded is not None:
                        decoded_str = str(decoded).strip()
                        if decoded_str:
                            parsed_items.append(decoded_str)
            except json.JSONDecodeError:
                parsed_items.append(val_str)
        else:
            parsed_items.append(val_str)
    return parsed_items


@router.post("/records/upload")
async def finalize_upload(
    request: Request,
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    client = _corpus_client(corpus_token)

    form = await request.form()

    def _require(key: str) -> str:
        val = form.get(key)
        if val is None or str(val).strip() == "":
            raise HTTPException(
                status_code=422,
                detail=f"Field '{key}' is required and must not be blank.",
            )
        return str(val).strip()

    def _parse_required_int(key: str) -> int:
        raw = _require(key)
        try:
            return int(raw)
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=422,
                detail=f"Field '{key}' must be a valid integer.",
            )

    def _parse_optional_float(key: str) -> float | None:
        val = form.get(key)
        if val is None:
            return None
        try:
            return float(str(val))
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=422,
                detail=f"Field '{key}' must be a valid number.",
            )

    upload_uuid = _require("upload_uuid")
    title = _require("title")
    description = _require("description")
    user_id = _require("user_id")
    media_type = _require("media_type")
    total_chunks = _parse_required_int("total_chunks")
    filename = _require("filename")
    release_rights = _require("release_rights")
    language = _require("language")
    latitude = _parse_optional_float("latitude")
    longitude = _parse_optional_float("longitude")
    use_uid_filename = str(form.get("use_uid_filename", "false"))

    try:
        cat_ids = client.resolve_standup_category_ids()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Cannot resolve standup categories: {exc}",
        )

    parsed_tags = _parse_form_list(form, "tags")
    language_code = _resolve_language_code(client, language)

    try:
        resolved_user_id = client._resolve_user_to_uuid(user_id)
    except requests.HTTPError as exc:
        raise _proxy_error(exc) from exc

    try:
        return client.finalize_upload(
            {
                "upload_uuid": upload_uuid,
                "title": title,
                "description": description,
                "category_ids": json.dumps([cat_ids["Internship"], cat_ids["Stand-Up"]]),
                "tagged_usernames": json.dumps(parsed_tags) if parsed_tags else None,
                "user_id": resolved_user_id,
                "media_type": media_type,
                "latitude": latitude,
                "longitude": longitude,
                "use_uid_filename": use_uid_filename,
                "total_chunks": total_chunks,
                "filename": filename,
                "release_rights": release_rights,
                "language": language_code,
            }
        )
    except requests.HTTPError as exc:
        raise _proxy_error(exc) from exc
