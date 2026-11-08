"""B5: the Runtime surface of the MCP Role Map from the served generation.

Produces the same ``contexture.node-catalog/v1`` shape the offline
``current.v2.json`` Runtime surface uses (view ``model``, detail
``definition``), so the Panel validates and renders it unchanged. The
Architecture surface stays the source-reviewed static one (decision 5).

Instruction templates are rendered for humans: Text parts verbatim, NodeRef
parts as the target's current path. Deployment metadata (extensions) is not
part of this view, matching the offline Runtime surface.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

_SLOT = {"pre_process": "pre_process", "children": "child", "post_process": "post_process",
         "skills": "skill", "tools": "tool"}


def _paths(definition) -> dict[str, str]:
    paths: dict[str, str] = {}
    pending = [(root.node_id, "") for root in definition.roots]
    while pending:
        identity, parent = pending.pop()
        node = definition.nodes[identity]
        ref = parent + "/" + node.name if parent else node.name
        paths[identity] = ref
        if node.members:
            pending.extend((child, ref) for _, _, child in node.members.placements())
    return paths


def _text(node, paths: Mapping[str, str]) -> str:
    template = getattr(node, "instruction_template", None)
    if template is None:
        return str(getattr(node, "instructions", "") or "")
    parts = []
    for part in template.parts:
        target = getattr(part, "target_id", None)
        parts.append(getattr(part, "text", "") if target is None else paths.get(target, target))
    return "".join(parts)


def _presentations(definition, locale: str) -> dict[str, dict]:
    catalogs = {catalog.locale.lower(): catalog for catalog in definition.presentations.catalogs}
    catalog = catalogs.get(locale.lower()) or catalogs.get(definition.presentations.default_locale.lower())
    if catalog is None:
        return {}
    return {entry.node_id: {"description": entry.description, "title": entry.title}
            for entry in catalog.entries}


def runtime_catalog(plan, *, locale: str, name: str) -> dict[str, Any]:
    from contexture.introspection import canonical_digest

    definition = plan.definition
    paths = _paths(definition)
    presentations = _presentations(definition, locale)
    parents: dict[str, tuple[str, int]] = {}
    members: dict[str, list[dict]] = {}
    for identity, node in definition.nodes.items():
        rows = []
        if node.members:
            for index, (slot, _, child) in enumerate(node.members.placements()):
                parents[child] = (identity, index)
                rows.append({"kind": definition.nodes[child].kind, "ref": paths[child], "slot": _SLOT[slot]})
        members[identity] = rows
    root_ids = [root.node_id for root in definition.roots]
    planes = {root.node_id: root.plane for root in definition.roots}
    # Dependents in source preorder, matching the static catalog.
    dependents: dict[str, list[str]] = {identity: [] for identity in definition.nodes}
    for identity in plan.index.preorder:
        for target in definition.nodes[identity].uses:
            dependents.setdefault(target, []).append(paths[identity])

    def plane(identity: str) -> str:
        while identity in parents:
            identity = parents[identity][0]
        return planes.get(identity, "model")

    nodes, counts = [], {"role": 0, "skill": 0, "tool": 0}
    for identity in plan.index.preorder:
        node = definition.nodes[identity]
        counts[node.kind] += 1
        parent = parents.get(identity)
        text = _text(node, paths)
        role = skill = tool = None
        if node.kind == "role":
            pre = node.members.pre_process if node.members else None
            post = node.members.post_process if node.members else None
            role = {"authored_instructions": text, "effective_instructions": text,
                    "post_process_ref": paths[post] if post else None,
                    "pre_process_ref": paths[pre] if pre else None}
        elif node.kind == "skill":
            skill = {"authored_instructions": text, "effective_instructions": text}
        else:
            binding = plan.bindings.get(identity)
            registration = binding.registration if binding is not None else None
            tool = {"execution_available": True,
                    "input_schema": dict(registration.input_schema) if registration else {"type": "object"},
                    "read_only": bool(registration is not None and registration.effect == "read_only")}
        nodes.append({
            "dependents": dependents.get(identity, []), "description": node.description,
            "extensions": {}, "kind": node.kind, "members": members[identity], "name": node.name,
            "ordinal": parent[1] if parent else root_ids.index(identity),
            "parent_ref": paths[parent[0]] if parent else None, "plane": plane(identity),
            "presentation": presentations.get(identity), "ref": paths[identity],
            "role": role, "skill": skill, "tool": tool,
            "uses": [paths[target] for target in node.uses],
        })
    body = {"application": {"detail": "definition", "execution_bound": True, "locale": locale,
                            "mode": "runtime", "name": name, "view": "model"},
            "counts": counts, "nodes": nodes, "roots": [paths[root] for root in root_ids],
            "schema": "contexture.node-catalog/v1"}
    return _thaw({**body, "content_digest": canonical_digest(body)})


def _thaw(value):
    from contexture.core.graph.canonical import thaw_json
    try:
        return thaw_json(value)
    except Exception:
        return value


async def runtime_surface(graph, *, locale: str) -> dict[str, Any]:
    """The served Runtime surface, read through an ordinary pinned request."""
    async with graph.runtime.request() as request:
        snapshot = await request.projection_snapshot()
    catalog = runtime_catalog(snapshot.plan, locale=locale, name=graph.compiled.name)
    tools, prompts = await graph.wire_names()
    return {"schema": "oc.mcp-role-map-surface/1", "generation_id": snapshot.generation_uuid,
            "revision": snapshot.revision,
            "surface": {"id": "runtime", "label": "Runtime MCP", "server_ref": "mcp-server://oc-app",
                        "endpoint": ":8932 /mcp", "execution": "runtime", "gateway_tools": tools,
                        "prompts": prompts, "catalog": catalog}}


__all__ = ["runtime_catalog", "runtime_surface"]
