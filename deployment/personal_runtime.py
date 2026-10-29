"""Validate the reviewed Personal runtime selection and its release gate."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

RUNTIME_SELECTION_SCHEMA = "contextoctopus.personal-runtime-selection/1"


class RuntimeSelectionError(ValueError):
    """The reviewed Personal service selection is malformed or stale."""


def load_runtime_selection(repository_root: Path) -> dict[str, Any]:
    path = repository_root / "deployment" / "personal-runtime.json"
    try:
        document = json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeSelectionError("personal runtime selection is unreadable") from error
    if not isinstance(document, dict) or set(document) != {
        "schema", "profile", "status", "first_use", "required",
        "deferred_optional", "blockers",
    }:
        raise RuntimeSelectionError("invalid personal runtime selection fields")
    if (
        document["schema"] != RUNTIME_SELECTION_SCHEMA
        or document["profile"] != "personal"
        or document["status"] not in {"blocked", "ready"}
        or document["first_use"] != "one-private-instance-one-external-agent"
    ):
        raise RuntimeSelectionError("invalid personal runtime selection identity")
    required = document["required"]
    if not isinstance(required, list) or not required:
        raise RuntimeSelectionError("personal runtime requires selected services")
    identifiers = []
    for row in required:
        if not isinstance(row, dict) or set(row) != {
            "id", "purpose", "source", "release_shape",
        }:
            raise RuntimeSelectionError("invalid required runtime service")
        identifier = row["id"]
        source = Path(row["source"])
        if (
            not isinstance(identifier, str)
            or not identifier
            or source.is_absolute()
            or ".." in source.parts
            or not (repository_root / source).is_file()
        ):
            raise RuntimeSelectionError("runtime service source is missing or unsafe")
        identifiers.append(identifier)
    if len(identifiers) != len(set(identifiers)):
        raise RuntimeSelectionError("duplicate required runtime service")
    optional = document["deferred_optional"]
    if (
        not isinstance(optional, list)
        or not optional
        or not all(isinstance(item, str) and item for item in optional)
        or set(optional) & set(identifiers)
    ):
        raise RuntimeSelectionError("invalid deferred runtime service")
    if any("hermes" in identifier.lower() for identifier in (*identifiers, *optional)):
        raise RuntimeSelectionError(
            "Hermes belongs to the external Distribution boundary, not Deployment",
        )
    blockers = document["blockers"]
    if not isinstance(blockers, list):
        raise RuntimeSelectionError("invalid personal runtime blockers")
    blocker_ids = []
    for row in blockers:
        if not isinstance(row, dict) or set(row) != {"id", "reason"}:
            raise RuntimeSelectionError("invalid personal runtime blocker")
        if not all(isinstance(row[name], str) and row[name] for name in ("id", "reason")):
            raise RuntimeSelectionError("invalid personal runtime blocker value")
        blocker_ids.append(row["id"])
    if len(blocker_ids) != len(set(blocker_ids)):
        raise RuntimeSelectionError("duplicate personal runtime blocker")
    if (document["status"] == "ready") != (not blockers):
        raise RuntimeSelectionError("runtime status and blockers disagree")
    return document


def runtime_gate(repository_root: Path) -> dict[str, Any]:
    selection = load_runtime_selection(repository_root)
    return {
        "schema": "contextoctopus.personal-runtime-gate/1",
        "status": selection["status"],
        "required": [row["id"] for row in selection["required"]],
        "deferred_optional": selection["deferred_optional"],
        "blockers": [row["id"] for row in selection["blockers"]],
        "release_allowed": selection["status"] == "ready",
    }
