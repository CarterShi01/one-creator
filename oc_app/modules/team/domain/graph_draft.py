"""Closed Team graph drafts: legacy /1 or one bounded, version-fenced /2 intent.

A managed Team changes only through an exact, reviewed graph transaction. The
translation from a draft to that transaction is closed and deterministic, so a
draft body must be one typed document (YAML)::

    schema: oc.team-graph-draft/1
    op: add_skill            # add_skill | update_skill | add_profile | update_profile | bind_tool
    profile: dev             # Team member (Profile) name
    skill: review-diff       # add_skill / update_skill only
    hand: claude-code        # add_profile only: the runtime that runs the new member
    project: my-project      # add_profile only (optional)
    tool: read-repo-file     # bind_tool only
    binding_of: team/get-role   # bind_tool only: an existing deployed Tool
    description: Review a diff before merge
    instructions: |
      Read the diff, then ...

Pure rules, no I/O. ``None`` means "not a graph draft" (free-form text).
"""

from __future__ import annotations

import re
from typing import Any

import yaml

DRAFT_SCHEMA = "oc.team-graph-draft/1"
DRAFT_SCHEMA_V2 = "oc.team-graph-draft/2"
OPS = frozenset({"add_skill", "update_skill", "add_profile", "update_profile", "bind_tool"})
ROLE_OPS = frozenset({"add_role", "update_role", "add_skill", "update_skill"})
_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*$")
_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_EXISTING_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_MAX_TEXT = 64 * 1024


def parse_graph_draft(body: str) -> dict[str, Any] | None:
    """The typed graph draft, ``None`` for a free-form draft, or ValueError."""
    if not isinstance(body, str) or len(body.encode("utf-8")) > 256 * 1024:
        raise ValueError("graph draft exceeds the 262144 byte budget")
    try:
        value = yaml.safe_load(body)
    except yaml.YAMLError:
        return None
    if isinstance(value, dict) and value.get("schema") == DRAFT_SCHEMA_V2:
        return _parse_v2(value)
    if not isinstance(value, dict) or value.get("schema") != DRAFT_SCHEMA:
        return None
    op = value.get("op")
    if not isinstance(op, str) or op not in OPS:
        raise ValueError("graph draft op must be one of " + ", ".join(sorted(OPS)))
    required = ({"op", "profile", "description"} | ({"skill"} if "skill" in op else set())
                | ({"hand"} if op == "add_profile" else set())
                | ({"tool", "binding_of"} if op == "bind_tool" else set()))
    allowed = required | {"schema", "instructions"} | ({"project"} if op == "add_profile" else set())
    if not required <= set(value) or not set(value) <= allowed:
        raise ValueError("graph draft fields: " + ", ".join(sorted(allowed)))
    result = {key: value[key] for key in value if key != "schema"}
    for key in ("profile", "skill", "hand", "tool"):
        if key in result and (not isinstance(result[key], str) or not _NAME.fullmatch(result[key])):
            raise ValueError(f"graph draft {key} must be a lowercase name")
    for key in ("description", "instructions"):
        if key in result and (not isinstance(result[key], str) or not result[key].strip()
                              or len(result[key]) > _MAX_TEXT):
            raise ValueError(f"graph draft {key} must be non-empty text")
    if "binding_of" in result and (not isinstance(result["binding_of"], str)
                                   or not _REF.fullmatch(result["binding_of"])):
        raise ValueError("graph draft binding_of must be an existing Tool path")
    if op == "bind_tool" and "instructions" in result:
        raise ValueError("bound Tools take no instructions")
    if "project" in result and not isinstance(result["project"], str):
        raise ValueError("graph draft project must be text")
    if op in {"add_skill", "add_profile"} and "instructions" not in result:
        raise ValueError("new Skills and Profiles need instructions")
    return result


def _parse_v2(value: dict) -> dict[str, Any]:
    if set(value) != {"schema", "base_revision", "operations"}:
        raise ValueError("graph draft /2 requires schema, base_revision and operations")
    revision = value["base_revision"]
    if (not isinstance(revision, str) or not re.fullmatch(r"[1-9][0-9]{0,15}", revision)
            or int(revision) > 2**53 - 1):
        raise ValueError("graph draft base_revision must be a nonzero native revision string")
    operations = value["operations"]
    if not isinstance(operations, list) or not 1 <= len(operations) <= 10:
        raise ValueError("graph draft /2 requires between 1 and 10 operations")
    result = []
    added_roles: set[str] = set()
    targets: set[tuple[str, str, str]] = set()
    for operation in operations:
        if not isinstance(operation, dict) or any(not isinstance(key, str) for key in operation):
            raise ValueError("graph draft operations must be closed objects")
        op = operation.get("op")
        if not isinstance(op, str) or op not in ROLE_OPS:
            raise ValueError("graph draft /2 op must be add_role, update_role, add_skill or update_skill")
        required = {"op", "role", "description"}
        allowed = required | {"instructions", "title"}
        if op in {"add_role", "add_skill"}:
            required |= {"instructions"}
        if op in {"update_role", "update_skill"}:
            required |= {"node_id"}
        if op == "add_skill":
            required |= {"skill"}
        if op == "update_skill":
            allowed |= {"skill"}
        if op == "add_skill":
            allowed |= {"role_node_id"}
        if op == "add_role":
            allowed |= {"project", "tags", "compatible_harnesses"}
        allowed |= required
        if not required <= operation.keys() or operation.keys() - allowed:
            raise ValueError("graph draft /2 operation fields: " + ", ".join(sorted(allowed)))
        for key in ("role", "skill"):
            pattern = _NAME if key == "skill" or op == "add_role" else _EXISTING_KEY
            if key in operation and (not isinstance(operation[key], str) or not pattern.fullmatch(operation[key])):
                raise ValueError(f"graph draft {key} must be a valid stable business key")
        for key in ("node_id", "role_node_id"):
            if key in operation and (not isinstance(operation[key], str) or not operation[key]
                                     or len(operation[key].encode("utf-8")) > 256):
                raise ValueError(f"graph draft {key} must be an exact native node ID")
        for key in ("description", "instructions", "title"):
            if key in operation and (not isinstance(operation[key], str) or not operation[key].strip()
                                     or len(operation[key]) > (_MAX_TEXT if key != "title" else 256)):
                raise ValueError(f"graph draft {key} must be bounded non-empty text")
        if "project" in operation and (not isinstance(operation["project"], str)
                                       or not operation["project"].strip() or len(operation["project"]) > 128):
            raise ValueError("graph draft project must be bounded non-empty text")
        for key in ("tags", "compatible_harnesses"):
            if key not in operation:
                continue
            items = operation[key]
            if (not isinstance(items, list) or len(items) > 32
                    or any(not isinstance(item, str) or not item or len(item) > 128 for item in items)
                    or len(set(items)) != len(items)):
                raise ValueError(f"graph draft {key} must be a bounded unique text list")
        role = operation["role"]
        if op == "add_skill" and role not in added_roles and "role_node_id" not in operation:
            raise ValueError("adding a method to an existing Role requires role_node_id")
        target = ("role" if op.endswith("role") else "skill", role,
                  operation.get("node_id", operation.get("skill", "")))
        if target in targets:
            raise ValueError("graph draft cannot write the same business target twice")
        targets.add(target)
        if op == "add_role":
            added_roles.add(role)
        result.append(dict(operation))
    return {"schema": DRAFT_SCHEMA_V2, "base_revision": revision, "operations": result}


def graph_draft_operations(spec: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    if spec.get("schema") == DRAFT_SCHEMA_V2:
        return tuple(spec["operations"])
    return (spec,)


def is_candidate_member(spec: dict[str, Any] | None) -> bool:
    """A pending draft that would add a new member is a candidate (「培养中」)."""
    return spec is not None and any(operation.get("op") in {"add_profile", "add_role"}
                                    for operation in graph_draft_operations(spec))


__all__ = ["DRAFT_SCHEMA", "DRAFT_SCHEMA_V2", "OPS", "ROLE_OPS", "graph_draft_operations",
           "is_candidate_member", "parse_graph_draft"]
