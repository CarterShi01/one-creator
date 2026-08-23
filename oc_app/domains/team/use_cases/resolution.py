"""Team Role/Resource resolution over their distinct YAML authorities."""

from __future__ import annotations

from typing import Any

from ..models import matches, parse_selector, specificity


_KINDS = ("skill", "mcp", "cc-plugin")


def effective_labels(role: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
    values = dict(defaults.get("labels") or {}); values.update(role.get("labels") or {}); values.setdefault("project", "*"); return values


def normalize_resources(catalog: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for raw in catalog.get("resources") or []:
        if not isinstance(raw, dict): continue
        row = dict(raw); kind = (row.get("labels") or {}).get("kind")
        if kind:
            row["kind"] = kind
            if isinstance(row.get(kind), dict):
                for key, value in row[kind].items(): row.setdefault(key, value)
        out.append(row)
    return out


def resolve_resources(role: dict[str, Any], roster: dict[str, Any], catalog: dict[str, Any]) -> dict[str, list[str]]:
    registry, defaults = normalize_resources(catalog), roster.get("defaults") or {}
    context = effective_labels(role, defaults) | {"name": role.get("name")}
    applications: list[tuple[tuple[int, int, int], bool, list[tuple[str, str]]]] = []
    for binding in roster.get("bindings") or []:
        selector = parse_selector(binding["select"])
        if matches(selector, context): applications.append((specificity(selector), bool(binding.get("remove")), _refs(binding.get("give"), registry)))
    for binding in role.get("bind") or []: applications.append(((1, 99, 9999), False, _refs(binding, registry)))
    have: set[tuple[str, str]] = set()
    for _rank, remove, refs in sorted(applications, key=lambda item: item[0]):
        have = have - set(refs) if remove else have | set(refs)
    return {kind: sorted(name for candidate, name in have if candidate == kind) for kind in _KINDS}


def role_view(role: dict[str, Any], roster: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any]:
    defaults, labels, resolved = roster.get("defaults") or {}, effective_labels(role, roster.get("defaults") or {}), resolve_resources(role, roster, catalog)
    execution = role.get("execution") if isinstance(role.get("execution"), dict) else {}
    grants = {name: None for name in resolved["mcp"]}
    for binding in role.get("bind") or []:
        if isinstance(binding, dict) and binding.get("mcp") in grants:
            grants[binding["mcp"]] = sorted(binding["allow"]) if isinstance(binding.get("allow"), list) else None
    metadata = role.get("metadata") if isinstance(role.get("metadata"), dict) else {}
    native_grants = metadata.get("oc_app_grants") if isinstance(metadata.get("oc_app_grants"), list) else []
    return {"name": role.get("name"), "hand": labels.get("hand"), "project": labels.get("project"), "division": labels.get("division"),
            "model": role.get("model") or defaults.get("model"), "description": str(role.get("description") or "").strip(),
            "execution": {"fallback_hands": list(execution.get("fallback_hands") or [])}, "skills": resolved["skill"], "mcp": resolved["mcp"],
            "mcp_grants": grants, "oc_app_grants": sorted(str(ref) for ref in native_grants),
            "plugins": resolved["cc-plugin"], "toolsets": [], "is_orchestrator": "kanban-orchestrator" in resolved["skill"]}


def _refs(give: Any, registry: list[dict[str, Any]]) -> list[tuple[str, str]]:
    output = []
    for item in give if isinstance(give, list) else [give]:
        if isinstance(item, dict) and "select" in item:
            selector = parse_selector(item["select"])
            for row in registry:
                context = dict(row.get("labels") or {}) | {"name": row.get("name"), "kind": row.get("kind")}
                context.setdefault("project", "*"); context.setdefault("hand", "*")
                if row.get("kind") in _KINDS and matches(selector, context): output.append((row["kind"], row["name"]))
            continue
        if isinstance(item, dict):
            output.extend((kind, item[kind]) for kind in _KINDS if kind in item)
    return output
