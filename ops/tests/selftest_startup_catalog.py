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
    "managed-entry", "generated-projection", "managed-fragment", "managed-optional", "managed-required",
    "external-role", "preview", "reference",
}


def tracked_files() -> set[str]:
    return {path for path in subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, check=True, capture_output=True, text=True,
    ).stdout.splitlines() if (ROOT / path).exists()}


def tracked_descriptors(tracked: set[str]) -> set[str]:
    descriptors: set[str] = set()
    for path in tracked:
        if path.startswith("hermes/"):
            continue
        name = Path(path).name
        if (
            name.endswith((".service", ".timer"))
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
    tracked = tracked_files()
    items = payload.get("items") or []
    assert all(not str(item.get("path") or "").startswith("hermes/") for item in items), (
        "independent Agent descriptors belong to their owner-local startup catalog"
    )
    ids: set[str] = set()
    paths: set[str] = set()
    by_path: dict[str, dict] = {}
    for item in items:
        item_id = str(item.get("id") or "")
        path = str(item.get("path") or "")
        assert item_id and item_id not in ids, f"missing or duplicate startup id: {item_id!r}"
        assert path and path not in paths, f"missing or duplicate startup path: {path!r}"
        assert (ROOT / path).is_file(), f"startup path is missing: {path}"
        assert path in tracked, f"startup path is not tracked: {path}"
        assert item.get("disposition") in DISPOSITIONS, f"invalid disposition for {item_id}"
        assert item.get("host_role") and item.get("managed_by"), f"incomplete catalog item: {item_id}"
        ids.add(item_id)
        paths.add(path)
        by_path[path] = item

    missing = tracked_descriptors(tracked) - paths
    assert not missing, "unclassified startup descriptors: " + ", ".join(sorted(missing))
    for path in environment_paths():
        item = by_path.get(path)
        assert item, f"core environment path missing from startup catalog: {path}"
        assert item["disposition"].startswith("managed") or item["disposition"] == "generated-projection"
        assert item["host_role"] == "core"
    provider = by_path["storage/providers/openviking/compose.yaml"]
    assert provider["disposition"] == "managed-required"
    # The Personal center is not a repository startup unit any more: its
    # systemd unit is generated on the server by deployment/native/server.py.
    assert not any(item["host_role"] == "personal-instance" for item in by_path.values())
    deployment = yaml.safe_load(ENVIRONMENT.read_text(encoding="utf-8"))["deployment"]
    assert "openviking" not in deployment.get("optional_features", {})
    assert any(project["id"] == "openviking" for project in deployment["required_projects"])
    print(f"Startup catalog selftest: PASS ({len(items)} items)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
