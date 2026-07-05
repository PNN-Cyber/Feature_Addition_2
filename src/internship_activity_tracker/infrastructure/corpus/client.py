"""Compatibility wrapper for the reusable Corpus client."""

from lib.corpus.client import *  # noqa: F403

# Private shared caches are imported for backwards-compatible tests/usages.
from lib.corpus.client import (  # noqa: F401
    _CATEGORY_CACHE,
    _CONTRIBUTIONS_CACHE,
    _RECORDS_CACHE,
    _UUID_CACHE,
)
