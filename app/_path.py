from __future__ import annotations

import os
import sys

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SRC_DIR = os.path.join(_BACKEND_DIR, "src")
for _path in (_BACKEND_DIR, _SRC_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import socket

# Monkey-patch socket.getaddrinfo to force IPv4 and prevent IPv6 connection errors
# on systems/networks where IPv6 routing to the internet is not configured.
orig_getaddrinfo = socket.getaddrinfo

def patched_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    if family == 0 or family == socket.AF_UNSPEC:
        family = socket.AF_INET
    return orig_getaddrinfo(host, port, family, type, proto, flags)

socket.getaddrinfo = patched_getaddrinfo

# Monkey-patch aiohttp's TCPConnector to use ThreadedResolver (bypassing buggy aiodns)
# and force IPv4 (family=socket.AF_INET) to prevent connection errors.
try:
    import aiohttp
    orig_connector_init = aiohttp.TCPConnector.__init__

    def patched_connector_init(self, *args, **kwargs):
        kwargs['resolver'] = aiohttp.ThreadedResolver()
        kwargs['family'] = socket.AF_INET
        orig_connector_init(self, *args, **kwargs)

    aiohttp.TCPConnector.__init__ = patched_connector_init
except ImportError:
    pass

from dotenv import load_dotenv
load_dotenv(os.path.join(_BACKEND_DIR, ".env"), override=True)


# Monkey-patch glabflow's Client.paginate to handle GitLab issues order_by limitation and status 400
try:
    import glabflow
    import stamina
    import time
    import asyncio
    import aiohttp
    import msgspec
    from glabflow._errors import LabflowError, PaginationError, TransientError, ServerError
    from glabflow._client import (
        _decompress_if_zstd,
        _parse_link_header,
        _JSON_LIST_DECODER,
    )

    async def patched_paginate(
        self,
        endpoint: str,
        *,
        parallel_pages: int | None = None,
        ordered: bool = True,
        **params,
    ):
        if not self._safe_mode and parallel_pages != 0:
            async for data in self._paginate_turbo(endpoint, params, ordered=ordered):
                yield data
            return

        if parallel_pages is None:
            parallel_pages = self._parallel_pages

        client = self._require_session()
        semaphore = self._require_semaphore()
        url = f"{self._base_url}{endpoint.lstrip('/')}"

        default_order_by = "created_at" if "issues" in endpoint else "id"
        order_by_val = params.get("order_by") or default_order_by
        sort_val = params.get("sort") or "asc"

        if parallel_pages > 0:
            keyset_params = {
                "pagination": "keyset",
                "per_page": self._per_page,
                "order_by": order_by_val,
                "sort": sort_val,
                **{k: v for k, v in params.items() if k not in ("order_by", "sort")},
            }
            async for data in self._paginate_parallel(
                url, keyset_params, params, parallel_pages
            ):
                yield data
            return

        if parallel_pages == -1:
            async for data in self._paginate_all_at_once(endpoint, params):
                yield data
            return

        if parallel_pages == -2:
            async for data in self._paginate_fire_until_empty(endpoint, params):
                yield data
            return

        @stamina.retry(
            on=(TransientError, ServerError, aiohttp.ClientError),
            attempts=3,
            wait_initial=0.5,
            wait_max=10.0,
        )
        async def _fetch(
            fetch_url: str, fetch_params: dict | None = None
        ) -> tuple[bytes, str | None]:
            start = time.time()
            _exc = None
            _data = b""
            _next = None
            async with semaphore:
                async with client.get(
                    fetch_url, params=fetch_params, ssl=self._ssl
                ) as resp:
                    try:
                        await self._raise_for_status(resp)
                        _data = await resp.read()
                        if self._enable_compression:
                            _data = _decompress_if_zstd(
                                _data, resp.headers.get("Content-Encoding")
                            )
                        _next = _parse_link_header(resp.headers.get("Link", "")).get(
                            "next"
                        )
                    except BaseException as exc:
                        _exc = exc
            if _exc is None and self._adaptive:
                self._adaptive.record_response((time.time() - start) * 1000)
            if _exc is not None:
                raise _exc
            return _data, _next

        keyset_params = {
            "pagination": "keyset",
            "per_page": self._per_page,
            "order_by": order_by_val,
            "sort": sort_val,
            **{k: v for k, v in params.items() if k not in ("order_by", "sort")},
        }

        use_keyset = True
        try:
            data, next_url = await _fetch(url, keyset_params)
        except LabflowError as exc:
            if exc.status_code not in (422, 400):
                raise
            use_keyset = False
            data, next_url = await _fetch(
                url, dict(params, per_page=self._per_page, page=1)
            )

        if not data or data in (b"[]", b"[ ]"):
            return

        if not data.lstrip().startswith(b"["):
            if not use_keyset:
                raise PaginationError("Failed to decode pagination response", url=url)
            return

        next_task = None
        page = 2

        if use_keyset and next_url is not None:
            next_task = asyncio.create_task(_fetch(next_url))
        elif not use_keyset:
            next_task = asyncio.create_task(
                _fetch(url, dict(params, per_page=self._per_page, page=page))
            )
            page += 1

        try:
            yield data

            while True:
                try:
                    if next_task is not None:
                        data, next_url = await next_task
                        next_task = None
                    elif use_keyset:
                        if next_url is None:
                            break
                        data, next_url = await _fetch(next_url)
                    else:
                        data, _ = await _fetch(
                            url, {**params, "per_page": self._per_page, "page": page}
                        )
                        page += 1
                except LabflowError as exc:
                    if exc.status_code == 422 and use_keyset:
                        use_keyset = False
                        next_task = asyncio.create_task(
                            _fetch(
                                url, dict(params, per_page=self._per_page, page=page)
                            )
                        )
                        page += 1
                        continue
                    elif exc.status_code == 422:
                        break
                    raise

                if not data or data in (b"[]", b"[ ]"):
                    break

                try:
                    items = _JSON_LIST_DECODER.decode(data)
                except Exception:
                    raise PaginationError(
                        "Failed to decode pagination response", url=url
                    )
                if not items:
                    break

                if use_keyset and next_url is not None:
                    next_task = asyncio.create_task(_fetch(next_url))
                elif not use_keyset:
                    next_task = asyncio.create_task(
                        _fetch(
                            url,
                            dict(params, per_page=self._per_page, page=page),
                        )
                    )
                    page += 1

                yield data

                if use_keyset and next_url is None and next_task is None:
                    break
        finally:
            if next_task is not None:
                next_task.cancel()
                try:
                    await next_task
                except (asyncio.CancelledError, Exception):
                    pass

    glabflow.Client.paginate = patched_paginate
except ImportError:
    pass
