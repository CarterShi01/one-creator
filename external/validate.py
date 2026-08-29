#!/usr/bin/env python3
"""Fail-closed catalog gate for active external runtimes."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
FIELDS = {
    "schema_version", "id", "status", "kind", "upstream", "version",
    "deploy", "health", "state", "secrets", "consumers", "owner",
}
KINDS = {"gateway", "inference", "execution", "tool", "notebook", "connector", "automation"}
TOP_LEVEL = {"gateway", "inference", "execution", "tools", "notebook", "connectors"}
ID = re.compile(r"^[a-z][a-z0-9-]*$")


def load(path: Path) -> dict:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise AssertionError(f"{path.relative_to(REPO)} must be a mapping")
    return value


def validate_runtime(path: Path) -> str:
    value = load(path)
    missing, extra = FIELDS - value.keys(), value.keys() - FIELDS
    assert not missing and not extra, f"{path}: missing={sorted(missing)} extra={sorted(extra)}"
    assert value["schema_version"] == 1
    assert ID.fullmatch(str(value["id"])), f"{path}: invalid id"
    assert value["status"] in {"required", "optional"}, f"{path}: planned is forbidden"
    assert value["kind"] in KINDS
    version = str(value["version"]).strip()
    assert version and version.lower() not in {"latest", "main", "master", "head"}, f"{path}: unpinned"
    for key in ("upstream", "deploy", "health", "state", "owner"):
        assert len(str(value[key]).strip()) >= 3, f"{path}: empty {key}"
    for key in ("secrets", "consumers"):
        assert isinstance(value[key], list) and len(value[key]) == len(set(map(str, value[key])))
    assert value["consumers"], f"{path}: no real consumer"
    deploy_path = str(value["deploy"]).split("#", 1)[0]
    assert (REPO / deploy_path).exists(), f"{path}: deploy path missing: {deploy_path}"
    return str(value["id"])


def main() -> int:
    catalog = load(ROOT / "catalog.yaml")
    assert catalog.get("schema_version") == 1
    entries = catalog.get("runtimes")
    assert isinstance(entries, list) and entries
    assert len(entries) == len(set(map(str, entries))), "duplicate catalog path"
    discovered = sorted(path.relative_to(ROOT).as_posix() for path in ROOT.rglob("runtime.yaml"))
    assert sorted(map(str, entries)) == discovered, (sorted(map(str, entries)), discovered)
    ids = [validate_runtime(ROOT / str(item)) for item in entries]
    assert len(ids) == len(set(ids)), "duplicate external runtime id"
    tracked = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "external"], cwd=REPO, check=True,
        capture_output=True, text=True,
    ).stdout.splitlines()
    tracked = [path for path in tracked if (REPO / path).exists()]
    tracked_top = {Path(path).parts[1] for path in tracked if len(Path(path).parts) > 1}
    metadata = {
        "README.md",
        "catalog.yaml",
        "capability_interface.py",
        "runtime.schema.json",
        "validate.py",
    }
    tracked_top -= metadata
    assert tracked_top == TOP_LEVEL, f"unexpected tracked external categories: {sorted(tracked_top ^ TOP_LEVEL)}"
    # Only repository-owned files are subject to this boundary. A pinned external
    # runtime may be a gitlink whose checked-out vendor tree contains files such
    # as ``extract.py``; walking the worktree would mistake that upstream payload
    # (and unrelated local files) for OC-owned policy code.
    forbidden = [
        path for path in tracked
        if Path(path).name in {"policy.yaml", "policy.example.yaml", "router.py", "extract.py"}
    ]
    assert not forbidden, f"first-party policy/business code in external: {forbidden}"
    print(f"PASS external catalog ({len(ids)} active runtimes; required/optional only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
