"""OC business identity and curated packages in Contexture's native directory."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from contexture.core.graph.canonical import thaw_json

from .graph_team import (
    BUSINESS_ROLE_EXTENSION, PROFILE_EXTENSION, TEAM_EXTENSION, _ROLE_VALIDATOR, _VALIDATOR, team_root_path,
)


def business_identity(node) -> str | None:
    profile, role = node.extensions.get(PROFILE_EXTENSION), node.extensions.get(BUSINESS_ROLE_EXTENSION)
    if profile is not None and role is not None:
        raise ValueError("share_team_conflicting_business_identity")
    raw = profile if profile is not None else role
    if raw is None:
        return None
    value = thaw_json(raw)
    validator = _VALIDATOR if profile is not None else _ROLE_VALIDATOR
    if (node.kind != "role" or not validator.is_valid(value)
            or (role is not None and (TEAM_EXTENSION in node.extensions or node.role_variant != "ordinary"))):
        raise ValueError("share_team_business_metadata_invalid")
    return value["profile_id" if profile is not None else "role_id"]


def template_member(graph, entry: Mapping[str, Any], hand: str | None = None) -> dict[str, bytes]:
    from contexture.core.graph.directory import (
        DIRECTORY_SCHEMA, MANIFEST, ROLE_FILE, encode_directory, render_front_matter,
    )
    from .graph_team_drafts import _paths

    with graph.policy.deployment("read Team parent identity for a curated package"):
        head = graph.owner.read(graph.graph_id)
    paths = _paths(head.definition)
    parent_id = paths[team_root_path(head.definition, paths)]
    parent_files = encode_directory(head.definition, node_ids=[parent_id])
    parent_file = next(path for path in parent_files if path.endswith("/" + ROLE_FILE))
    parent_path = parent_file.removesuffix("/" + ROLE_FILE)
    name = str(entry["id"])
    role_id = ("oc.rt.profile.market." if hand else "oc.rt.role.market.") + name
    skill_id = "oc.rt.skill.market." + name
    prefix = f"{parent_path}/roles/{name}"
    if hand:
        extension = PROFILE_EXTENSION
        metadata = {
            "schema": "oc.profile-metadata/v1", "profile_id": name, "hand": hand,
            "project": "*", "division": "market", "model": "", "fallback_hands": [],
            "connectors": [], "mcp_bindings": [], "plugins": [], "is_orchestrator": False,
            "compatible_harnesses": list(entry["harnesses"]),
        }
    else:
        extension = BUSINESS_ROLE_EXTENSION
        metadata = {
            "schema": "oc.business-role-metadata/v1", "role_id": name, "project": "*",
            "tags": [str(entry["scenario"])], "compatible_harnesses": list(entry["harnesses"]),
            "origin": "market",
        }
    manifest = {
        "schema": DIRECTORY_SCHEMA, "graph_id": head.definition.graph_id,
        "nodes": [role_id, skill_id], "placeholders": {parent_path: parent_id},
    }
    return {
        MANIFEST: (json.dumps(manifest, sort_keys=True) + "\n").encode(),
        f"{prefix}/ROLE.md": render_front_matter(
            {"id": role_id, "name": entry["name"], "description": entry["description"],
             "mutable": True, "template": True, "extensions": {extension: metadata}},
            str(entry["instructions"]),
        ),
        f"{prefix}/skills/guide/SKILL.md": render_front_matter(
            {"id": skill_id, "name": "guide", "description": entry["description"], "template": True},
            str(entry["instructions"]),
        ),
    }


__all__ = ["business_identity", "template_member"]
