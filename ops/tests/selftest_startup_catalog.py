#!/usr/bin/env python3
"""Require every tracked startup descriptor to have one Operations disposition."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import yaml


ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "ops" / "startup-catalog.yaml"
ENVIRONMENT = ROOT / "ops" / "environments" / "core.yaml"
DISPOSITIONS = {
    "managed-entry", "generated-projection", "managed-fragment", "managed-optional",
    "external-role", "preview", "reference", "deprecated-copy",
}


def tracked_descriptors() -> set[str]:
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.splitlines()
    descriptors: set[str] = set()
    for path in tracked:
        name = Path(path).name
        if (
            name.endswith(".service")
            or name == "compose.yaml"
            or ("docker-compose" in name and name.endswith((".yml", ".yaml")))
            or name.endswith((".compose.yml", ".compose.yaml"))
            or path == "ops/compose/stack.yml"
        ):
            descriptors.add(path)
    return descriptors


def environment_paths() -> set[str]:
    selection = yaml.safe_load(ENVIRONMENT.read_text(encoding="utf-8")) or {}
    paths = {str(unit["fragment"]) for unit in selection.get("units") or []}
    deployment = selection.get("deployment") or {}
    projects = [deployment.get("core_project") or {}, *(deployment.get("required_projects") or [])]
    for feature in (deployment.get("optional_features") or {}).values():
        projects.extend(feature.get("projects") or [])
        paths.update(str(item["file"]) for item in feature.get("core_overlays") or [])
    for project in projects:
        paths.update(str(item) for item in project.get("compose_files") or [])
    paths.add("ops/compose/stack.yml")
    return paths


def main() -> int:
    payload = yaml.safe_load(CATALOG.read_text(encoding="utf-8")) or {}
    assert payload.get("schema_version") == 1
    items = payload.get("items") or []
    ids: set[str] = set()
    paths: set[str] = set()
    by_path: dict[str, dict] = {}
    for item in items:
        item_id = str(item.get("id") or "")
        path = str(item.get("path") or "")
        assert item_id and item_id not in ids, f"missing or duplicate startup id: {item_id!r}"
        assert path and path not in paths, f"missing or duplicate startup path: {path!r}"
        assert (ROOT / path).is_file(), f"startup path is missing: {path}"
        assert item.get("disposition") in DISPOSITIONS, f"invalid disposition for {item_id}"
        assert item.get("host_role") and item.get("managed_by"), f"incomplete catalog item: {item_id}"
        ids.add(item_id)
        paths.add(path)
        by_path[path] = item

    missing = tracked_descriptors() - paths
    assert not missing, "unclassified startup descriptors: " + ", ".join(sorted(missing))
    for path in environment_paths():
        item = by_path.get(path)
        assert item, f"core environment path missing from startup catalog: {path}"
        assert item["disposition"].startswith("managed") or item["disposition"] == "generated-projection"
        assert item["host_role"] == "core"
    print(f"Startup catalog selftest: PASS ({len(items)} items)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
