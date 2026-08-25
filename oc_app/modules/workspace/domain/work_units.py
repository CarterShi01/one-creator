"""Stable identities and document rules for execution workspaces."""

from __future__ import annotations

import re
from dataclasses import dataclass


_PROJECT = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
_UNIT = re.compile(r"^wi_[a-z0-9][a-z0-9._-]{0,126}$")
_DOCUMENT = re.compile(r"^[^/\\\x00]+(?:/[^/\\\x00]+)*\.(?:md|yaml)$")


@dataclass(frozen=True)
class WorkUnitRef:
    project: str
    unit: str
    path: str = ""

    @property
    def uri(self) -> str:
        return f"work://{self.project}/{self.unit}" + (f"/{self.path}" if self.path else "")


def validate_project(project: object) -> str:
    value = str(project or "")
    if not _PROJECT.fullmatch(value):
        raise ValueError("invalid workspace project")
    return value


def validate_unit(unit: object) -> str:
    value = str(unit or "")
    if not _UNIT.fullmatch(value):
        raise ValueError("invalid workspace unit")
    return value


def parse_work_unit_ref(value: object, *, require_document: bool = False) -> WorkUnitRef:
    text = str(value or "").strip()
    if not text.startswith("work://") or "?" in text or "#" in text:
        raise ValueError("invalid workspace ref")
    parts = text[len("work://"):].split("/")
    if len(parts) < 2 or any(part in {"", ".", ".."} for part in parts):
        raise ValueError("invalid workspace ref")
    project, unit, path = validate_project(parts[0]), validate_unit(parts[1]), "/".join(parts[2:])
    if path and (not _DOCUMENT.fullmatch(path) or any(part in {"", ".", ".."} for part in path.split("/"))):
        raise ValueError("invalid workspace document path")
    if require_document and not path:
        raise ValueError("workspace ref must name a .md or .yaml document")
    return WorkUnitRef(project, unit, path)


def validate_frontmatter(*, doc: object, tier: object, owner: object,
                         workitem_ref: object) -> dict:
    if not isinstance(doc, str) or not doc.strip():
        raise ValueError("doc is required")
    if tier not in (1, 3):
        raise ValueError("tier must be one of (1, 3)")
    if not isinstance(owner, str) or not owner.strip():
        raise ValueError("owner is required")
    if tier == 1 and (not isinstance(workitem_ref, str) or not workitem_ref.startswith("workitem://")):
        raise ValueError("tier 1 requires workitem_ref")
    if tier == 3 and workitem_ref is not None and (not isinstance(workitem_ref, str) or not workitem_ref.startswith("workitem://")):
        raise ValueError("workitem_ref must be a workitem ref when present")
    return {"doc": doc, "tier": tier, "owner": owner, "workitem_ref": workitem_ref}
