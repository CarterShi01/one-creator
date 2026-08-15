"""Agent Profile logical reference helpers."""
from __future__ import annotations

import re


def kebab(value: str) -> str:
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", str(value))
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    if not value or not value[0].isalpha():
        raise ValueError(f"invalid logical id: {value!r}")
    return value


def profile_ref(kind: str, name: str) -> str:
    if kind not in ("system", "business"):
        raise ValueError(f"invalid profile kind: {kind}")
    return f"profile://{kind}/{kebab(name)}"


def skill_ref(owner: str, name: str) -> str:
    return f"skill://{kebab(owner)}/{kebab(name)}"


def team_resource_ref(name: str) -> str:
    return f"team://resource/{kebab(name)}"


def content_ref(owner: str, kind: str, name: str) -> str:
    return f"content://{kebab(owner)}/{kebab(kind)}/{kebab(name)}"


__all__ = ["content_ref", "kebab", "profile_ref", "skill_ref", "team_resource_ref"]
