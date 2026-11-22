"""The one Team draft body OC can apply: an ``oc.team-graph-draft/1`` document.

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
    binding_of: team/ops/inspect/get-role   # bind_tool only: an existing deployed Tool
    description: Review a diff before merge
    instructions: |
      Read the diff, then ...

Pure rules, no I/O. ``None`` means "not a graph draft" (free-form text).
"""

from __future__ import annotations

import re

import yaml

DRAFT_SCHEMA = "oc.team-graph-draft/1"
OPS = frozenset({"add_skill", "update_skill", "add_profile", "update_profile", "bind_tool"})
_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*$")
_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_MAX_TEXT = 64 * 1024


def parse_graph_draft(body: str) -> dict[str, str] | None:
    """The typed graph draft, ``None`` for a free-form draft, or ValueError."""
    try:
        value = yaml.safe_load(body)
    except yaml.YAMLError:
        return None
    if not isinstance(value, dict) or value.get("schema") != DRAFT_SCHEMA:
        return None
    op = value.get("op")
    if op not in OPS:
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



def is_candidate_member(spec: dict[str, str] | None) -> bool:
    """A pending draft that would add a new member is a candidate (「培养中」)."""
    return spec is not None and spec.get("op") == "add_profile"


__all__ = ["DRAFT_SCHEMA", "OPS", "is_candidate_member", "parse_graph_draft"]
