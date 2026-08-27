"""Fail-closed filtering before historical evidence enters Agent context."""

from __future__ import annotations

import re


_SECRETS = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    r"\b(?:sk|pk)-(?:live|test|proj)-[A-Za-z0-9_-]{12,}\b",
    r"\bgh[opsu]_[A-Za-z0-9]{20,}\b",
    r"\bAKIA[0-9A-Z]{16}\b",
    r"\b(?:password|passwd|api[_-]?key|access[_-]?token)\s*[:=]\s*\S+",
    r"\bBearer\s+[A-Za-z0-9._~+/-]{12,}=*",
))


def safe_text(value: object, *, limit: int = 12_000) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.replace("\x00", "").strip()
    if not text or any(pattern.search(text) for pattern in _SECRETS):
        return None
    return text[:limit]


__all__ = ["safe_text"]
