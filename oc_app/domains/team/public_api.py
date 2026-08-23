"""Compatibility read facade over Team's migrated declaration authority.

Brain consumers still use this small module while their host-facing routes are
retired.  It exposes no legacy Manager and keeps all reads on the OC App YAML
repository.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from .infrastructure import TeamYamlRepository
from .models import matches, parse_selector
from .use_cases.queries import resources as query_resources, roster_views
from .use_cases.resolution import normalize_resources, role_view as resolve_role_view


def _repository() -> TeamYamlRepository:
    return TeamYamlRepository()


def connector_operation_ref(connector: str, wire_name: str) -> str:
    def segment(value: str) -> str:
        return str(value).strip().lower().replace("_", "-").replace("/", "-")
    if not connector or not wire_name or any(char in wire_name for char in "*?["):
        raise ValueError(f"connector operation must be an exact name: {connector}:{wire_name}")
    return f"connector://{segment(connector)}/operation/{segment(wire_name)}"


def roster(path=None) -> dict[str, Any]:
    if path is not None:
        return TeamYamlRepository(roster_path=path).roster()
    return _repository().roster()


def role_by_name(roster_data: dict[str, Any], name: str) -> dict[str, Any]:
    for row in roster_data.get("roles") or ():
        if isinstance(row, dict) and row.get("name") == name:
            return row
    raise KeyError(name)


def role_view(role_or_name, roster_data=None) -> dict[str, Any]:
    repository = _repository()
    selected_roster = roster_data or repository.roster()
    row = role_by_name(selected_roster, role_or_name) if isinstance(role_or_name, str) else role_or_name
    return resolve_role_view(row, selected_roster, repository.catalog())


def role_views() -> list[dict[str, Any]]:
    return roster_views(_repository())


def resources_document(path=None, normalize=True) -> dict[str, Any]:
    document = TeamYamlRepository(catalog_path=path).catalog() if path is not None else _repository().catalog()
    if not normalize:
        return document
    return {**document, "resources": normalize_resources(document)}


def resources(path=None, normalize=True) -> list[dict[str, Any]]:
    if path is not None:
        return list(resources_document(path, normalize).get("resources") or ())
    return query_resources(_repository())


def hands() -> list[str]:
    """Declared Hand names for provider materialisation, not runtime presence."""
    declared = _repository().hands().get("hands") or {}
    if isinstance(declared, dict):
        return [str(name) for name in declared if str(name)]
    return [str(item.get("name") or item.get("id") or "")
            for item in declared if isinstance(item, dict)
            if str(item.get("name") or item.get("id") or "")]


def role_body(name: str) -> bytes | None:
    path = _repository().roster_path.parent / "roles" / f"{name}.md"
    try:
        return path.read_bytes()
    except OSError:
        return None


def skill_body(name: str) -> bytes | None:
    path = _repository().roster_path.parent / "skills" / f"{name}.md"
    try:
        return path.read_bytes()
    except OSError:
        return None


def resource(name: str) -> dict[str, Any]:
    return next(item for item in resources() if item.get("name") == name)


def _resolver_role_view(row, roster_data):
    return resolve_role_view(row, roster_data, _repository().catalog())


resolver = SimpleNamespace(
    role_view=_resolver_role_view,
    parse_selector=parse_selector,
    selector_match=matches,
)


__all__ = [
    "connector_operation_ref", "resource", "resources", "resources_document", "resolver",
    "role_by_name", "role_view", "role_views", "roster", "hands", "role_body", "skill_body",
]
