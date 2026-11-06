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
    "external-role", "preview", "reference", "deprecated-copy",
}
DEPRECATED_COPY_OWNERS = {
    "ops/deploy/omnigent-beijing-reverse-tunnel.service":
        "hands/providers/omnigent/operations/omnigent-beijing-reverse-tunnel.service",
    "ops/deploy/omnigent-singapore-reverse-tunnel.service":
        "hands/providers/omnigent/operations/omnigent-singapore-reverse-tunnel.service",
}


def tracked_files() -> set[str]:
    return set(subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, check=True, capture_output=True, text=True,
    ).stdout.splitlines())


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


def normalized_unit(path: Path) -> list[tuple[str, str, str]]:
    """Compare unit semantics while ignoring comments and directive ordering."""
    section = ""
    entries: list[tuple[str, str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line
            continue
        key, separator, value = line.partition("=")
        assert separator, f"invalid systemd directive in {path}: {line}"
        if key in {"After", "Before", "Requires", "Wants"}:
            value = " ".join(sorted(value.split()))
        entries.append((section, key, value))
    return sorted(entries)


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
    deprecated = {
        path for path, item in by_path.items()
        if item["disposition"] == "deprecated-copy"
    }
    unknown_deprecated = deprecated - DEPRECATED_COPY_OWNERS.keys()
    assert not unknown_deprecated, (
        "unapproved deprecated startup copies: " + ", ".join(sorted(unknown_deprecated))
    )
    for path in deprecated:
        owner = DEPRECATED_COPY_OWNERS[path]
        assert owner in by_path, f"deprecated copy owner is not catalogued: {owner}"
        assert by_path[path]["managed_by"] == "owner-copy", (
            f"deprecated copy must be managed by owner-copy: {path}"
        )
        assert normalized_unit(ROOT / path) == normalized_unit(ROOT / owner), (
            f"deprecated copy drifted from owner: {path} != {owner}"
        )
    for path in environment_paths():
        item = by_path.get(path)
        assert item, f"core environment path missing from startup catalog: {path}"
        assert item["disposition"].startswith("managed") or item["disposition"] == "generated-projection"
        assert item["host_role"] == "core"
    provider = by_path["storage/providers/openviking/compose.yaml"]
    assert provider["disposition"] == "managed-required"
    personal = by_path["deployment/personal/compose.yaml"]
    assert personal == {
        "id": "contextoctopus-personal",
        "path": "deployment/personal/compose.yaml",
        "kind": "compose-project",
        "host_role": "personal-instance",
        "disposition": "managed-entry",
        "managed_by": "deployment/personal",
    }
    assert personal["path"] not in environment_paths()
    marketplace_units = {
        path: by_path[path]
        for path in {
            "deployment/marketplace/digitalocean/files/etc/systemd/system/contextoctopus-caddy.service",
            "deployment/marketplace/digitalocean/files/etc/systemd/system/certbot.service",
            "deployment/marketplace/digitalocean/files/etc/systemd/system/certbot.timer",
        }
    }
    assert all(item["host_role"] == "personal-instance" for item in marketplace_units.values())
    assert all(item["disposition"] == "managed-fragment" for item in marketplace_units.values())
    assert all(
        item["managed_by"] == "deployment/marketplace/digitalocean"
        for item in marketplace_units.values()
    )
    deployment = yaml.safe_load(ENVIRONMENT.read_text(encoding="utf-8"))["deployment"]
    assert "openviking" not in deployment.get("optional_features", {})
    assert any(project["id"] == "openviking" for project in deployment["required_projects"])
    print(f"Startup catalog selftest: PASS ({len(items)} items)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
