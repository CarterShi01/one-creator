"""Read-only public API for Team's business truth.

Consumers use this module instead of importing ``team/materialize`` internals.
During migration it delegates to the proven resolver; Wave 5 can replace that
implementation without changing Agent Profile or Brain callers.
"""
from __future__ import annotations

import sys
from pathlib import Path

TEAM = Path(__file__).resolve().parent
if str(TEAM) not in sys.path:
    sys.path.insert(0, str(TEAM))
from materialize import api as _legacy  # noqa: E402


def role_views() -> list[dict[str, object]]:
    roster = _legacy.roster()
    return [_legacy.role_view(role, roster) for role in roster.get("roles") or ()]


def role_view(name: str) -> dict[str, object]:
    roster = _legacy.roster()
    return _legacy.role_view(_legacy.role_by_name(roster, name), roster)


def resources() -> list[dict[str, object]]:
    return list((_legacy.resolver.load_resources(normalize=True).get("resources") or ()))


def resource(name: str) -> dict[str, object]:
    for item in resources():
        if item.get("name") == name:
            return item
    raise KeyError(name)


def hands() -> dict[str, object]:
    """Target-neutral identity slice of the Hand registry.

    Adapter paths, invocation commands, credential locations and native file
    slots belong to Distribution and are intentionally excluded.
    """
    out = {}
    for name, item in (_legacy.hands().get("hands") or {}).items():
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


__all__ = ["hand", "hands", "resource", "resources", "role_body", "role_view",
           "role_views", "skill_body"]
