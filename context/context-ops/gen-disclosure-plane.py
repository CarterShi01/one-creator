#!/usr/bin/env python3
"""Compile the progressive disclosure view from the Capability Catalog."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
CATALOG = REPO / ".gen" / "domain-capabilities.v1.json"
OUT = REPO / ".gen" / "disclosure-plane.v1.json"


def _load_catalog(path=CATALOG):
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream)


def compile_disclosure(catalog=None) -> dict:
    catalog = catalog or _load_catalog()
    command_index = (catalog.get("indexes") or {}).get("commands_by_name") or {}
    domains = []
    command_bundles = {}
    for domain in catalog.get("domains") or []:
        name = domain.get("domain")
        manager = domain.get("manager") or {}
        domains.append({
            "domain": name,
            "title": domain.get("title"),
            "summary": domain.get("summary"),
            "refs": list(domain.get("refs") or []),
            "commands": [item.get("name") for item in domain.get("commands") or []
                         if item.get("status") == "implemented"],
            "manager": manager.get("profile"),
            "manager_status": manager.get("status"),
        })
        disclosure = domain.get("disclosure") or {}
        l2 = disclosure.get("l2") or {}
        l3 = disclosure.get("l3") or {}
        for command in domain.get("commands") or []:
            if command.get("status") != "implemented":
                continue
            command_meta = command_index.get(command["name"]) or {}
            command_bundles[command["name"]] = {
                "domain": name,
                "purpose": command_meta.get("purpose") or command.get("purpose"),
                "description": command_meta.get("description"),
                "argument_hint": command_meta.get("argument_hint"),
                "command_file": command_meta.get("command_file"),
                "phases": list(command_meta.get("phases") or command.get("phases") or []),
                "resources": list(l2.get("resources") or []),
                "tools": list(l3.get("tools") or []),
            }
    return {
        "schema_version": 1,
        "generated_by": "context/context-ops/gen-disclosure-plane.py",
        "source": {
            "path": ".gen/domain-capabilities.v1.json",
            "sha256": catalog.get("source_sha256"),
        },
        "l0": {
            "domains": sorted(domains, key=lambda item: item["domain"]),
        },
        "l1": {
            "command_bundles": dict(sorted(command_bundles.items())),
        },
    }


def _render(document: dict) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()

    rendered = _render(compile_disclosure())
    out = Path(args.out)
    if args.check:
        try:
            current = out.read_text(encoding="utf-8")
        except OSError:
            print("✗ Disclosure Plane catalog missing: %s" % out.relative_to(REPO))
            return 1
        if current != rendered:
            print("✗ Disclosure Plane catalog is stale: %s" % out.relative_to(REPO))
            return 1
        print("✓ Disclosure Plane catalog is up to date: %s" % out.relative_to(REPO))
        return 0

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rendered, encoding="utf-8")
    print("✓ wrote %s" % out.relative_to(REPO))
    return 0


if __name__ == "__main__":
    sys.exit(main())
