#!/usr/bin/env python3
"""Freeze the pre-refactor Team declaration into a snapshot the translation is checked against.

Run once, before any translation lands.  Everything after Step 0 compares against
this file rather than against a moving legacy implementation.

    python3 oc_app/tests/migration/make_baseline.py

The import goes through a direct file load because ``infrastructure/__init__``
pulls in the jsonschema-backed writer, which this read-only snapshot never needs.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
TEAM = REPO / "oc_app" / "domains" / "team"
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


def _yaml_repository():
    spec = importlib.util.spec_from_file_location(
        "_team_yaml_repository", TEAM / "infrastructure" / "yaml_repository.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.TeamYamlRepository()


def build() -> dict:
    from oc_app.domains.team.use_cases.resolution import role_view

    repository = _yaml_repository()
    roster, catalog = repository.roster(), repository.catalog()
    hands = repository.hands()
    profiles = {}
    for row in roster.get("roles") or ():
        if not isinstance(row, dict) or not row.get("name"):
            continue
        view = role_view(row, roster, catalog)
        profiles[view["name"]] = {
            "description": view["description"],
            "hand": view["hand"],
            "division": view["division"],
            "project": view["project"],
            "model": view["model"],
            "fallback_hands": list(view["execution"]["fallback_hands"]),
            "skills": sorted(view["skills"]),
            "mcp": sorted(view["mcp"]),
            "mcp_grants": {key: sorted(value) if value else None
                           for key, value in sorted((view["mcp_grants"] or {}).items())},
            "plugins": sorted(view["plugins"]),
            "is_orchestrator": view["is_orchestrator"],
        }
    return {
        "source": "oc_app/domains/team/infrastructure/declaration_data/core",
        "profiles": profiles,
        "hands": sorted((hands.get("hands") or {}).keys()),
        "counts": {
            "profiles": len(profiles),
            "resources": len(catalog.get("resources") or ()),
        },
    }


def main() -> int:
    out = pathlib.Path(__file__).parent / "baseline.json"
    body = build()
    out.write_text(json.dumps(body, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(f"✓ {out.relative_to(REPO)}: {body['counts']['profiles']} profiles, "
          f"{body['counts']['resources']} resources, {len(body['hands'])} hands")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
