"""Request-time Storage Health adapter: receipt read only, never Doctor."""
from __future__ import annotations

import os

import _repo
import egress as W

_repo.storage_api()  # make the repository-backed Storage package importable
from storage.health import DEFAULT_MAX_AGE_SECONDS, read_receipt


def read():
    raw = os.environ.get("OC_STORAGE_HEALTH_MAX_AGE_SECONDS")
    max_age = int(raw) if raw else DEFAULT_MAX_AGE_SECONDS
    return W.storage_health(read_receipt(max_age_seconds=max_age))
