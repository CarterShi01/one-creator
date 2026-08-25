"""Deployment configuration for browser Account sessions."""

from __future__ import annotations

import os


DEFAULT_TTL_SECONDS = 12 * 60 * 60
MAX_TTL_SECONDS = 7 * 24 * 60 * 60


def secret_from_environment() -> str:
    return os.environ.get("OC_ACCOUNT_SESSION_SECRET", "").strip()


def ttl_from_environment() -> int:
    raw = os.environ.get("OC_ACCOUNT_SESSION_TTL_SECONDS", str(DEFAULT_TTL_SECONDS))
    try:
        value = int(raw)
    except ValueError as error:
        raise RuntimeError("OC_ACCOUNT_SESSION_TTL_SECONDS must be an integer") from error
    if value < 60 or value > MAX_TTL_SECONDS:
        raise RuntimeError(
            f"OC_ACCOUNT_SESSION_TTL_SECONDS must be between 60 and {MAX_TTL_SECONDS}"
        )
    return value


__all__ = ["secret_from_environment", "ttl_from_environment"]
