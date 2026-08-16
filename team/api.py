"""Stable, target-neutral public API for Team's business truth.

Team owns business roles, skills, connector/plugin declarations and Hand
applicability.  It does not compile or install an Agent runtime.  Agent Profile
and Distribution consume this read-only boundary.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

TEAM = Path(__file__).resolve().parent
if str(TEAM) not in sys.path:
    sys.path.insert(0, str(TEAM))

import resolver  # noqa: E402

CORE_ROSTER = TEAM / "core" / "roster.yaml"


def connector_operation_ref(connector: str, wire_name: str) -> str:
    """Return Team's stable logical ref for one connector leaf operation.

    Team owns connector declarations and role grants, while Brain owns the wire
    binding.  Both projections call this helper so a wire name never becomes the
    cross-module join key by accident.
    """
    def segment(value: str) -> str:
        return str(value).strip().lower().replace("_", "-").replace("/", "-")

    if not connector or not wire_name or any(ch in wire_name for ch in "*?["):
        raise ValueError(f"connector operation must be an exact name: {connector}:{wire_name}")
    return f"connector://{segment(connector)}/operation/{segment(wire_name)}"


def roster(path=None) -> dict[str, object]:
    """Return the resolved Team roster; ``path`` is only for test fixtures."""
    return resolver.load_roster(str(path or CORE_ROSTER))


def role_by_name(roster_data: dict[str, object], name: str) -> dict[str, object]:
    return resolver.role_by_name(roster_data, name)


def role_view(role_or_name, roster_data=None) -> dict[str, object]:
    """Return one derived business-role view.

    The row+roster form remains accepted while Brain callers move to the simpler
    name form.  Both forms are pure reads of the same Team truth.
    """
    data = roster_data or roster()
    role = (role_by_name(data, role_or_name)
            if isinstance(role_or_name, str) else role_or_name)
    return resolver.role_view(role, data)


def role_views() -> list[dict[str, object]]:
    data = roster()
    return [resolver.role_view(role, data) for role in data.get("roles") or ()]


def resources_document(path=None, normalize=True) -> dict[str, object]:
    """Return Team's resource registry document for compatibility readers."""
    return resolver.load_resources(path, normalize)


def resources(path=None, normalize=True) -> list[dict[str, object]]:
    """Return the target-neutral business resource views."""
    return list(resources_document(path, normalize).get("resources") or ())


def resource(name: str) -> dict[str, object]:
    for item in resources():
        if item.get("name") == name:
            return item
    raise KeyError(name)


def tools_view(registry=None) -> dict[str, object]:
    return resolver.tools_view(registry)


def agents() -> dict[str, object]:
    """Stable RoleRef directory used by WorkItem validation."""
    data = roster()
    return {
        f"agent://{row['name']}": resolver.role_view(row, data)
        for row in data.get("roles") or () if row.get("name")
    }


def hands_document() -> dict[str, object]:
    with (TEAM / "core" / "hands.yaml").open(encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def hands() -> dict[str, object]:
    """Return the target-neutral identity slice of the Hand registry."""
    out: dict[str, object] = {}
    for name, item in (hands_document().get("hands") or {}).items():
        card = item.get("card") or {}
        out[name] = {
            "status": item.get("status"),
            "display": card.get("display") or name,
            "role": card.get("role"),
            "maturity": card.get("maturity"),
            "supports": list((card.get("seat") or {}).get("supports") or ()),
        }
    return out


def role_body(name: str) -> bytes | None:
    path = TEAM / "core" / "roles" / f"{name}.md"
    return path.read_bytes() if path.is_file() else None


def skill_body(name: str) -> bytes | None:
    for path in (TEAM / "core" / "skills" / f"{name}.md",
                 TEAM / "core" / "skills" / name / "SKILL.md"):
        if path.is_file():
            return path.read_bytes()
    return None


__all__ = [
    "agents", "connector_operation_ref", "hands", "hands_document", "resource", "resources", "resources_document", "resolver",
    "role_body", "role_by_name", "role_view", "role_views", "roster",
    "skill_body", "tools_view",
]
