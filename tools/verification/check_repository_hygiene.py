#!/usr/bin/env python3
"""Guard retired post-refactor scaffolding from returning to the live tree."""
from __future__ import annotations

from pathlib import Path


REPO = Path(__file__).resolve().parents[2]

RETIRED_PATHS = (
    ".gen/domain-surfaces.v2.json",
    ".gen/mcp-client-manifest.v1.json",
    ".gen/oc-app-goal-declarations.v1.json",
    ".gen/oc-app-project-declarations.v1.json",
    "cockpit/PLAN.md",
    "cockpit/FIELD-MAP.md",
    "e2e/scenarios",
    "e2e/mock/mock_brain.py",
    "e2e/journeys/cmd-e2e.sh",
    "experiments/cockpit-enterprise-ui-poc",
    "experiments/cockpit-ui-architecture-spike",
    "docs/reference/team-sources/oh-my-hermes",
    "docs/reference/team-sources/product-manager-skills",
    "external/tools/chubbyskills/upstream",
    "oc_app/domains",
    "oc_app/modules/automation/sources/providers/chubbyskills",
    "oc_app/read_models",
    "oc_app/tests/migration",
    "e2e/runner",
    "hands/runner",
    "tools/migration/workitem_fresh_cut.py",
    "tools/migration/reconcile_account_admission.py",
    "oc_app/modules/account/adapters/migration.py",
)

MIGRATION_ALLOWLIST: set[str] = set()


def main() -> int:
    failures = [path for path in RETIRED_PATHS if (REPO / path).exists()]
    migration = REPO / "tools" / "migration"
    unexpected_migration = sorted(
        path.relative_to(migration).as_posix()
        for path in migration.rglob("*")
        if path.is_file() and path.relative_to(migration).as_posix() not in MIGRATION_ALLOWLIST
    ) if migration.is_dir() else []

    if failures or unexpected_migration:
        print("Repository hygiene: FAIL")
        for path in failures:
            print(f"  - retired path exists: {path}")
        for path in unexpected_migration:
            print(f"  - obsolete migration scaffolding exists: tools/migration/{path}")
        return 1
    print(
        "Repository hygiene: retired generators, migration scaffolding, duplicate E2E runners "
        "and legacy package roots are absent"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
