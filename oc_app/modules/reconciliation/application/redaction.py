"""Remove obvious secrets from text an Agent or person hands to OC."""

from __future__ import annotations

import re

_PRIVATE_KEY = re.compile(
    r"-----BEGIN [^-\n]*PRIVATE KEY-----.*?-----END [^-\n]*PRIVATE KEY-----",
    re.IGNORECASE | re.DOTALL,
)
_BEARER = re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{12,}")
_ASSIGNED_SECRET = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|password|secret)"
    r"(\s*[:=]\s*[\"']?)[^\s\"',;]{8,}",
)
_PROVIDER_TOKEN = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9_-]{12,}|"
    r"github_pat_[A-Za-z0-9_-]{12,})\b"
)


def redact_sensitive_text(value: str) -> str:
    value = _PRIVATE_KEY.sub("[REDACTED PRIVATE KEY]", value)
    value = _BEARER.sub(r"\1[REDACTED]", value)
    value = _ASSIGNED_SECRET.sub(r"\1\2[REDACTED]", value)
    return _PROVIDER_TOKEN.sub("[REDACTED TOKEN]", value)


__all__ = ["redact_sensitive_text"]
