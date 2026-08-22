#!/usr/bin/env python3
"""Inventory non-catalog application boundaries for the oc_app migration.

The DomainSurface catalog accounts for declarative domain operations/resources,
not the hand-written Brain MCP facade, Cockpit, Runner, cron, application use
cases, or CLI
surface.  This tool makes that second account reproducible.  It intentionally
records entrypoint files rather than pretending a path-level grep proves a
business capability has migrated; each record must later be decomposed into
its actual public operations and consumers before cutover.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

import yaml


REPO = Path(__file__).resolve().parents[2]
LEDGER = REPO / "docs" / "work" / "contexture-oc-app-migration" / "all-application.yaml"
REQUIRED = ("legacy_id", "legacy_kind", "entrypoint", "owner", "classification", "target", "status", "evidence")
STATES = {"discovered", "characterized", "target-approved", "implemented", "cutover-ready", "cutover",
          "production-observed", "consumers-migrated", "legacy-deleted", "complete"}


def _files() -> list[tuple[Path, str, str, str]]:
    """Return every non-catalog boundary source under the named hosts."""

    collected: dict[Path, tuple[str, str, str]] = {}

    def add(root: Path, pattern: str, kind: str, owner: str, classification: str) -> None:
        if not root.is_dir():
            return
        for path in root.rglob(pattern):
            if {"__pycache__", "tests", "node_modules", "dist", "e2e"} & set(path.parts):
                continue
            collected[path] = (kind, owner, classification)

    add(REPO / "brain-mcp" / "app", "*_api.py", "handwritten-tool", "brain-mcp", "host-facade")
    add(REPO / "brain-mcp" / "domains", "*_api.py", "handwritten-tool", "brain-mcp", "host-facade")
    # Not every manually registered Brain MCP capability followed the historic
    # ``*_api.py`` filename convention (`team_read.py` is the important
    # example).  Discover the actual registration primitive as well, otherwise
    # the migration account can claim coverage while omitting a live tool host.
    for root in (REPO / "brain-mcp" / "app", REPO / "brain-mcp" / "domains"):
        if not root.is_dir():
            continue
        for path in root.rglob("*.py"):
            if {"__pycache__", "tests"} & set(path.parts):
                continue
            try:
                source = path.read_text(encoding="utf-8")
            except OSError:
                continue
            if "@mcp.tool" in source or "mcp.tool()" in source:
                collected.setdefault(path, ("handwritten-tool", "brain-mcp", "host-facade"))
    # ADR-0072 retired the Git bus.  These files are application use cases; a
    # few are still reached by the private tunnel ingress, which is not a bus.
    add(REPO / "brain-mcp" / "usecases", "*.py", "application-use-case", "brain-mcp", "cross-domain-flow")
    add(REPO / "brain-mcp" / "domains" / "schedule", "*.py", "cron", "brain-mcp", "scheduler")
    for extension in ("*.py", "*.js", "*.ts", "*.tsx"):
        add(REPO / "cockpit", extension, "http", "cockpit", "view-host")
    add(REPO / "runner", "*.py", "runner", "runner", "runner-host")
    add(REPO / "oc-runner-home", "*.py", "runner", "runner", "runner-host")
    add(REPO / "tools", "*.py", "cli", "tools", "operator-cli")
    server = REPO / "brain-mcp" / "server.py"
    if server.is_file():
        collected[server] = ("handwritten-tool", "brain-mcp", "mcp-composition-root")
    return [(path, *collected[path]) for path in sorted(collected)]


def initial_ledger() -> dict[str, Any]:
    items = []
    for path, kind, owner, classification in _files():
        relative = path.relative_to(REPO).as_posix()
        items.append({"legacy_id": f"entrypoint://{relative}", "legacy_kind": kind, "entrypoint": relative,
                      "owner": owner, "classification": classification, "target": None,
                      "status": "discovered", "evidence": []})
    return {"schema": "oc-app-migration/all-application/1", "inventory": "static boundary source scan",
            "items": items}


def _write_atomic(path: Path, document: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(yaml.safe_dump(document, allow_unicode=True, sort_keys=False), encoding="utf-8")
    os.replace(temporary, path)


def refreshed_ledger(path: Path) -> dict[str, Any]:
    """Refresh discovery while retaining decisions already recorded by humans."""

    fresh = initial_ledger()
    old = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    previous = {item.get("legacy_id"): item for item in old.get("items", []) if isinstance(item, dict)}
    fresh["items"] = [{**item, **{key: value for key, value in previous.get(item["legacy_id"], {}).items()
                                  if key not in {"legacy_id", "legacy_kind", "entrypoint", "owner", "classification"}}}
                      for item in fresh["items"]]
    return fresh


def validate(document: dict[str, Any]) -> list[str]:
    items = document.get("items")
    if not isinstance(items, list):
        return ["all-application ledger.items must be a list"]
    expected = {item["legacy_id"] for item in initial_ledger()["items"]}
    actual = {item.get("legacy_id") for item in items if isinstance(item, dict)}
    errors = []
    if expected != actual:
        errors.append(f"boundary inventory drift: missing={sorted(expected - actual)}, extra={sorted(actual - expected)}")
    for item in items:
        if not isinstance(item, dict):
            errors.append("all-application entry must be a map")
            continue
        missing = [field for field in REQUIRED if field not in item]
        if missing:
            errors.append(f"{item.get('legacy_id', '<missing>')}: missing {missing}")
        if item.get("status") not in STATES:
            errors.append(f"{item.get('legacy_id', '<missing>')}: invalid state {item.get('status')!r}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--initialize", action="store_true")
    parser.add_argument("--refresh", action="store_true", help="refresh source discovery and retain existing decisions")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--path", type=Path, default=LEDGER)
    args = parser.parse_args()
    if args.initialize:
        if args.path.exists():
            print(f"ledger already exists: {args.path.relative_to(REPO)}")
            return 1
        document = initial_ledger()
        _write_atomic(args.path, document)
        print(f"wrote {args.path.relative_to(REPO)} with {len(document['items'])} all-application boundaries")
        return 0
    if args.refresh:
        if not args.path.is_file():
            print(f"missing all-application ledger: {args.path.relative_to(REPO)}")
            return 1
        document = refreshed_ledger(args.path)
        _write_atomic(args.path, document)
        print(f"refreshed {args.path.relative_to(REPO)} with {len(document['items'])} all-application boundaries")
        return 0
    if not args.path.is_file():
        print(f"missing all-application ledger: {args.path.relative_to(REPO)}")
        return 1
    errors = validate(yaml.safe_load(args.path.read_text(encoding="utf-8")) or {})
    if errors:
        print("oc_app all-application ledger: FAILED")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print(f"oc_app all-application ledger: {len(initial_ledger()['items'])} boundaries covered")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
