"""Canonical opaque references for Resident provider projections."""

from __future__ import annotations

import re
from urllib.parse import quote, unquote


_PROVIDER_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_SCHEMES = frozenset({
    "resident-provider", "resident-automation", "resident-run", "resident-connection",
})


def _provider(value: str) -> str:
    provider_id = str(value or "").strip().lower()
    if not _PROVIDER_ID.fullmatch(provider_id):
        raise ValueError("invalid Resident provider id")
    return provider_id


def _component(value: str, label: str) -> str:
    raw = str(value or "").strip()
    if not raw or len(raw.encode("utf-8")) > 1024 or any(ord(char) < 32 for char in raw):
        raise ValueError(f"invalid Resident {label}")
    return quote(raw, safe="-._~")


def provider_ref(provider_id: str) -> str:
    return f"resident-provider://{_provider(provider_id)}"


def automation_ref(provider_id: str, external_id: str) -> str:
    return f"resident-automation://{_provider(provider_id)}/{_component(external_id, 'automation id')}"


def run_ref(provider_id: str, automation_external_id: str, run_external_id: str) -> str:
    return (
        f"resident-run://{_provider(provider_id)}/"
        f"{_component(automation_external_id, 'automation id')}/"
        f"{_component(run_external_id, 'run id')}"
    )


def connection_ref(provider_id: str, external_id: str) -> str:
    return f"resident-connection://{_provider(provider_id)}/{_component(external_id, 'connection id')}"


def parse_ref(value: str, *, expected: str) -> tuple[str, ...]:
    """Parse a canonical ref and reject non-canonical aliases."""

    ref = str(value or "").strip()
    scheme = str(expected or "").strip()
    if scheme not in _SCHEMES or not ref.startswith(scheme + "://"):
        raise ValueError(f"expected {scheme} ref")
    remainder = ref[len(scheme) + 3:]
    parts = remainder.split("/")
    wanted = 1 if scheme == "resident-provider" else 3 if scheme == "resident-run" else 2
    if len(parts) != wanted:
        raise ValueError(f"invalid {scheme} ref")
    provider_id = _provider(parts[0])
    decoded: list[str] = [provider_id]
    for raw in parts[1:]:
        value = unquote(raw)
        if _component(value, "ref component") != raw:
            raise ValueError(f"non-canonical {scheme} ref")
        decoded.append(value)
    return tuple(decoded)


__all__ = [
    "automation_ref", "connection_ref", "parse_ref", "provider_ref", "run_ref",
]
