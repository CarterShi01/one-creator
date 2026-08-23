"""The read projection other packages consume, now over the classes.

Distribution and the capability manifest need Team's declarations as plain data
— they build releases and manifests, not disclosure trees. This module answers
them from `ROSTER` instead of from the retired YAML, so there is one declaration
and this is a view of it rather than a second copy.

It stays deliberately import-light: nothing here needs the Contexture runtime
beyond the node classes themselves, so a consumer wanting only the roster does
not pay for a server.
"""
from __future__ import annotations

from functools import cache
from typing import Any

from . import bodies
from .hands import HANDS
from .profiles import ROSTER


def connector_operation_ref(connector: str, wire_name: str) -> str:
    """The stable logical name of one operation on one external connector."""

    def segment(value: str) -> str:
        return str(value).strip().lower().replace("_", "-").replace("/", "-")

    if not connector or not wire_name or any(char in wire_name for char in "*?["):
        raise ValueError(f"connector operation must be an exact name: {connector}:{wire_name}")
    return f"connector://{segment(connector)}/operation/{segment(wire_name)}"


@cache
def role_views() -> list[dict[str, Any]]:
    """One resolved view per profile, in the shape its consumers already read."""
    views = []
    for factory in ROSTER:
        profile = factory()
        declared = type(profile)
        views.append({
            "name": profile.name,
            "hand": declared.hand.name,
            "project": declared.project,
            "division": declared.division,
            "model": declared.model,
            "description": profile.description,
            "execution": {"fallback_hands": [h.name for h in declared.fallback_hands]},
            "skills": sorted(skill.name for skill in profile.skills),
            "mcp": sorted(declared.connectors),
            # Per-operation grants are expressed by which Tools the profile
            # holds. A connector served on the hand rather than through the
            # gateway has no Tool here and therefore no grant to report.
            "mcp_grants": {name: None for name in sorted(declared.connectors)},
            "oc_app_grants": [],
            "plugins": sorted(declared.plugins),
            "toolsets": [],
            "is_orchestrator": any(skill.name == "kanban-orchestrator"
                                   for skill in profile.skills),
        })
    return views


def role_by_name(views: list[dict[str, Any]], name: str) -> dict[str, Any]:
    for row in views:
        if row["name"] == name:
            return row
    raise KeyError(name)


def role_view(name: str) -> dict[str, Any]:
    return role_by_name(role_views(), name)


def roster() -> dict[str, Any]:
    """The whole roster in one document, for a consumer that wants it flat."""
    return {"team": "oc", "roles": role_views()}


@cache
def resources() -> list[dict[str, Any]]:
    """Every capability the roster reaches, deduplicated across profiles.

    Skills and connectors both appear: a release has to be self-contained, and
    a consumer asking what Team declares should not have to visit two doors.
    """
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for factory in ROSTER:
        profile = factory()
        for skill in profile.skills:
            seen.setdefault(("skill", skill.name), {
                "name": skill.name, "kind": "skill",
                "description": skill.description,
                "labels": {"kind": "skill", "hand": "*", "project": "*"},
            })
        for connector in type(profile).connectors:
            seen.setdefault(("mcp", connector), {
                "name": connector, "kind": "mcp", "description": "",
                "labels": {"kind": "mcp", "hand": "*", "project": "*"},
            })
        for plugin in type(profile).plugins:
            seen.setdefault(("cc-plugin", plugin), {
                "name": plugin, "kind": "cc-plugin", "description": "",
                "labels": {"kind": "cc-plugin", "hand": "claude-code", "project": "*"},
            })
    return [seen[key] for key in sorted(seen)]


def resources_document(*_args: object, **_kwargs: object) -> dict[str, Any]:
    return {"resources": resources()}


def hands() -> list[str]:
    """Declared Hand names, for provider materialisation rather than presence."""
    return [hand.name for hand in HANDS]


def role_body(name: str) -> bytes | None:
    try:
        return bodies.profile(name).encode("utf-8")
    except FileNotFoundError:
        return None


def skill_body(name: str) -> bytes | None:
    try:
        return bodies.skill(name).encode("utf-8")
    except FileNotFoundError:
        return None


def resource(name: str) -> dict[str, Any]:
    return next(item for item in resources() if item["name"] == name)


__all__ = [
    "connector_operation_ref", "hands", "resource", "resources",
    "resources_document", "role_body", "role_by_name", "role_view",
    "role_views", "roster", "skill_body",
]
