"""Strict UTC timestamps shared by deployment state and receipts."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

_UTC_RFC3339 = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z",
)


def validate_utc_timestamp(value: object, label: str) -> str:
    """Return one RFC3339 UTC value or reject look-alike strings such as `textZ`."""
    if not isinstance(value, str) or not _UTC_RFC3339.fullmatch(value):
        raise ValueError(f"{label} must be UTC RFC3339")
    try:
        parsed = datetime.fromisoformat(value.removesuffix("Z") + "+00:00")
    except ValueError as error:
        raise ValueError(f"{label} must be UTC RFC3339") from error
    if parsed.utcoffset() != timedelta(0):
        raise ValueError(f"{label} must be UTC RFC3339")
    return value
