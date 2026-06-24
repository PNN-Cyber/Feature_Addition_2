from __future__ import annotations

import json
import logging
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
    form_logger = logging.getLogger("raw_form")
    form_logger.info("=== ALL FORM FIELDS ===")
    for key in form:
        vals = form.getlist(key)
        form_logger.info("  %s = %s", key, vals if len(vals) > 1 else vals[0])
    form_logger.info("=== END FORM FIELDS ===")

    def _get_first(key: str, default: str = "") -> str:
        return str(form.get(key, default))

    def _get_float_optional(key: str) -> float | None:
        val = form.get(key)
        if val is None:
            return None
        try:
            return float(str(val))
        except (ValueError, TypeError):
            return None

    upload_uuid = _get_first("upload_uuid")
    title = _get_first("title")
    description = _get_first("description")
    user_id = _get_first("user_id")
    media_type = _get_first("media_type")
    latitude = _get_float_optional("latitude")
    longitude = _get_float_optional("longitude")
    use_uid_filename = _get_first("use_uid_filename", "false")
    total_chunks = int(_get_first("total_chunks", "1"))
    filename = _get_first("filename")
    release_rights = _get_first("release_rights")
    language = _get_first("language")

    parsed_category_ids = _parse_form_list(form, "category_ids")
    parsed_tags = _parse_form_list(form, "tags")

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
                "category_ids": json.dumps(parsed_category_ids),
                "tags": json.dumps(parsed_tags) if parsed_tags else None,
                "user_id": resolved_user_id,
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
