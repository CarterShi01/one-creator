"""Project an immutable ExpertNet Blueprint into OC's existing Team DTO port.

Only the one-time import (``graph_admin import-expertcompose``) reads a
Blueprint; ExpertCompose is never a live Team authority or writer.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..api.types import HandDescriptor, McpBindingDescriptor, ProfileDescriptor


class ExpertNetProfileCatalog:
    """Compatibility adapter; it does not import ExpertCompose or Contexture."""

    def __init__(
        self,
        *,
        blueprint: Callable[[], dict[str, Any]],
        hands: Callable[[], tuple[HandDescriptor, ...]],
    ) -> None:
        self._blueprint = blueprint
        self._hands = hands

    def profiles(self) -> tuple[ProfileDescriptor, ...]:
        profiles, _profile_bodies, _skill_bodies = self._projection()
        return profiles

    def hands(self) -> tuple[HandDescriptor, ...]:
        return self._hands()

    def profile_body(self, name: str) -> bytes | None:
        _profiles, bodies, _skill_bodies = self._projection()
        value = bodies.get(name)
        return value.encode("utf-8") if value is not None else None

    def skill_body(self, name: str) -> bytes | None:
        _profiles, _profile_bodies, bodies = self._projection()
        value = bodies.get(name)
        return value.encode("utf-8") if value is not None else None

    def _projection(
        self,
    ) -> tuple[tuple[ProfileDescriptor, ...], dict[str, str], dict[str, str]]:
        value = self._blueprint()
        if value.get("schema_version") != 1 or not isinstance(value.get("roots"), list):
            raise ValueError("ExpertCompose Blueprint schema_version 1 is required")
        team = next(
            (row for row in value["roots"] if isinstance(row, dict) and row.get("name") == "team"),
            None,
        )
        if team is None:
            raise ValueError("ExpertNet Blueprint does not contain the team root")
        profiles: list[ProfileDescriptor] = []
        profile_bodies: dict[str, str] = {}
        skill_bodies: dict[str, str] = {}
        for role in _roles(team):
            annotations = role.get("annotations") or {}
            if not isinstance(annotations, dict) or "oc.profile_name" not in annotations:
                continue
            name = _text(annotations, "oc.profile_name")
            skills = role.get("skills") or []
            if not isinstance(skills, list):
                raise ValueError(f"ExpertNet Role {name!r} has invalid Skills")
            skill_names = []
            for skill in skills:
                if not isinstance(skill, dict):
                    raise ValueError(f"ExpertNet Role {name!r} has invalid Skill content")
                skill_name = str(skill.get("name") or "")
                instructions = str(skill.get("instructions") or "")
                if not skill_name or not instructions:
                    raise ValueError(f"ExpertNet Role {name!r} has an incomplete Skill")
                skill_names.append(skill_name)
                previous = skill_bodies.setdefault(skill_name, instructions)
                if previous != instructions:
                    raise ValueError(f"ExpertNet Skill {skill_name!r} has conflicting bodies")
            bindings = tuple(
                McpBindingDescriptor(
                    binding_id=_text(item, "binding_id"),
                    target=_text(item, "target"),
                    route=_text(item, "route"),
                    role_ref=_text(item, "role_ref"),
                    contract_digest=_text(item, "contract_digest"),
                    tool_count=_integer(item, "tool_count"),
                    exposure=_text(item, "exposure"),
                    required=bool(item.get("required", False)),
                )
                for item in _dict_list(annotations, "oc.mcp_bindings")
            )
            instructions = str(role.get("instructions") or "")
            if not instructions:
                raise ValueError(f"ExpertNet Role {name!r} has no instructions")
            profile_bodies[name] = instructions
            profiles.append(ProfileDescriptor(
                name=name,
                hand=_text(annotations, "oc.hand"),
                project=_text(annotations, "oc.project", "*"),
                division=_text(annotations, "oc.division", ""),
                model=_text(annotations, "oc.model", ""),
                description=str(role.get("description") or ""),
                fallback_hands=_strings(annotations, "oc.fallback_hands"),
                skills=tuple(skill_names),
                connectors=_strings(annotations, "oc.connectors"),
                mcp_bindings=bindings,
                plugins=_strings(annotations, "oc.plugins"),
                is_orchestrator=bool(annotations.get("oc.is_orchestrator", False)),
                compatible_harnesses=_strings(annotations, "oc.compatible_harnesses"),
            ))
        if not profiles:
            raise ValueError("ExpertNet Blueprint contains no OC Profile projections")
        return tuple(profiles), profile_bodies, skill_bodies


def _roles(root: dict[str, Any]):
    children = root.get("children") or []
    if not isinstance(children, list):
        raise ValueError("ExpertNet Role children must be a list")
    for child in children:
        if not isinstance(child, dict):
            raise ValueError("ExpertNet child Role must be an object")
        yield child
        yield from _roles(child)


def _text(value: dict[str, Any], key: str, default: str | None = None) -> str:
    item = value.get(key, default)
    if not isinstance(item, str) or (default is None and not item):
        raise ValueError(f"ExpertNet annotation {key!r} must be a non-empty string")
    return item


def _strings(value: dict[str, Any], key: str) -> tuple[str, ...]:
    rows = value.get(key, [])
    if not isinstance(rows, list) or any(not isinstance(item, str) for item in rows):
        raise ValueError(f"ExpertNet annotation {key!r} must be a string list")
    return tuple(rows)


def _dict_list(value: dict[str, Any], key: str) -> tuple[dict[str, Any], ...]:
    rows = value.get(key, [])
    if not isinstance(rows, list) or any(not isinstance(item, dict) for item in rows):
        raise ValueError(f"ExpertNet annotation {key!r} must be an object list")
    return tuple(rows)


def _integer(value: dict[str, Any], key: str) -> int:
    item = value.get(key)
    if type(item) is not int:
        raise ValueError(f"ExpertNet annotation {key!r} must be an integer")
    return item


__all__ = ["ExpertNetProfileCatalog"]
