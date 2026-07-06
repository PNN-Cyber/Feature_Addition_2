"""GitLab comment/discussion mining and per-file doc-edit history for the
knowledge_sharing_events signals (issue #110). Net-new: no comment/discussion
fetching or per-file commit history existed in this package before.

Follows the existing sync-wrapper convention (client._get / client._get_paginated
already bridge to the async client internally — see merge_requests.py / issues.py).
"""

from __future__ import annotations

import re
from typing import Any

MENTION_PATTERN = re.compile(r"@([a-zA-Z0-9_][a-zA-Z0-9_.-]*)")

DOC_FILENAMES = ("README.md", "CONTRIBUTING.md")


def extract_mentions(text: str | None) -> list[str]:
    """Extract @username mentions from a comment body, deduped and lowercased."""
    if not text:
        return []
    seen: list[str] = []
    for match in MENTION_PATTERN.findall(text):
        username = match.strip().lower()
        if username and username not in seen:
            seen.append(username)
    return seen


def fetch_project_merge_requests(client, project_id: int, since: str | None, until: str | None) -> list[dict]:
    params: dict[str, Any] = {"state": "all"}
    if since:
        params["updated_after"] = since
    if until:
        params["updated_before"] = until
    return client._get_paginated(f"/projects/{project_id}/merge_requests", params=params, per_page=50, max_pages=10)


def fetch_project_issues(client, project_id: int, since: str | None, until: str | None) -> list[dict]:
    params: dict[str, Any] = {"state": "all"}
    if since:
        params["updated_after"] = since
    if until:
        params["updated_before"] = until
    return client._get_paginated(f"/projects/{project_id}/issues", params=params, per_page=50, max_pages=10)


def _non_author_comments(client, notes_url: str, author_id: Any) -> list[dict[str, Any]]:
    notes = client._get_paginated(notes_url, per_page=50, max_pages=5)
    return [note for note in notes if not note.get("system") and (note.get("author") or {}).get("id") != author_id]


def fetch_mr_comments(client, project_id: int, mr_iid: int) -> list[dict[str, Any]]:
    """Non-system comments on an MR not authored by the MR's own author."""
    mr = client._get(f"/projects/{project_id}/merge_requests/{mr_iid}")
    author_id = (mr.get("author") or {}).get("id")
    return _non_author_comments(client, f"/projects/{project_id}/merge_requests/{mr_iid}/notes", author_id)


def fetch_issue_comments(client, project_id: int, issue_iid: int) -> list[dict[str, Any]]:
    """Non-system comments on an issue not authored by the issue's own author."""
    issue = client._get(f"/projects/{project_id}/issues/{issue_iid}")
    author_id = (issue.get("author") or {}).get("id")
    return _non_author_comments(client, f"/projects/{project_id}/issues/{issue_iid}/notes", author_id)


def fetch_doc_edit_commits(
    client, project_id: int, filename: str, since: str | None, until: str | None
) -> list[dict[str, Any]]:
    """Commits touching `filename` — GitLab's commits API filters by path server-side."""
    params: dict[str, Any] = {"path": filename, "all": "true"}
    if since:
        params["since"] = since
    if until:
        params["until"] = until
    return client._get_paginated(f"/projects/{project_id}/repository/commits", params=params, per_page=50, max_pages=5)
