import asyncio

import pytest

from internship_activity_tracker.application.exceptions import GitLabInstanceUnavailableException
from internship_activity_tracker.infrastructure.gitlab import client as client_module


class HttpFailureError(Exception):
    def __init__(self, status_code: int):
        self.status_code = status_code
        super().__init__(f"HTTP {status_code}")


def _client_with_rest_client(monkeypatch, rest_client):
    gitlab_client = client_module.GitLabClient("https://gitlab.example", "token")
    gitlab_client._sem = asyncio.Semaphore(1)

    async def ensure_rest_client():
        return rest_client

    monkeypatch.setattr(gitlab_client, "_ensure_rest_client", ensure_rest_client)
    return gitlab_client


def test_get_retries_rate_limit_and_server_error_with_exponential_backoff(monkeypatch):
    class FlakyRestClient:
        calls = 0

        async def get(self, _path, request_timeout=None):
            self.calls += 1
            if self.calls == 1:
                raise HttpFailureError(429)
            if self.calls == 2:
                raise HttpFailureError(503)
            return {"status": "ok"}

    rest_client = FlakyRestClient()
    gitlab_client = _client_with_rest_client(monkeypatch, rest_client)
    delays: list[float] = []

    async def fake_sleep(delay: float):
        delays.append(delay)

    monkeypatch.setattr(client_module.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(client_module.random, "uniform", lambda _start, _end: 0)

    result = asyncio.run(gitlab_client._async_get("/projects"))

    assert result == {"status": "ok"}
    assert rest_client.calls == 3
    assert delays == [0.5, 1.0]


def test_get_raises_domain_exception_after_three_network_failures(monkeypatch):
    class OfflineRestClient:
        calls = 0

        async def get(self, _path, request_timeout=None):
            self.calls += 1
            raise OSError("network unavailable")

    rest_client = OfflineRestClient()
    gitlab_client = _client_with_rest_client(monkeypatch, rest_client)

    async def no_wait(_delay: float):
        return None

    monkeypatch.setattr(client_module.asyncio, "sleep", no_wait)
    monkeypatch.setattr(client_module.random, "uniform", lambda _start, _end: 0)

    with pytest.raises(GitLabInstanceUnavailableException, match="after 3 attempt"):
        asyncio.run(gitlab_client._async_get("/projects"))

    assert rest_client.calls == 3


def test_circuit_breaker_fails_fast_after_three_exhausted_requests(monkeypatch):
    class OfflineRestClient:
        calls = 0

        async def get(self, _path, request_timeout=None):
            self.calls += 1
            raise OSError("network unavailable")

    rest_client = OfflineRestClient()
    gitlab_client = _client_with_rest_client(monkeypatch, rest_client)

    async def no_wait(_delay: float):
        return None

    monkeypatch.setattr(client_module.asyncio, "sleep", no_wait)
    monkeypatch.setattr(client_module.random, "uniform", lambda _start, _end: 0)

    for _ in range(3):
        with pytest.raises(GitLabInstanceUnavailableException):
            asyncio.run(gitlab_client._async_get("/projects"))

    with pytest.raises(GitLabInstanceUnavailableException, match="circuit breaker is open"):
        asyncio.run(gitlab_client._async_get("/projects"))

    assert rest_client.calls == 9
