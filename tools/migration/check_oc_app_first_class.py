#!/usr/bin/env python3
"""Acceptance gate for the eleven OC App first-class citizens.

This deliberately tests the terminal application rather than the old Brain
facades.  If it passes, the migrated application can keep its core behaviour
after the legacy domain implementations are removed.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
APP = REPO / "oc_app"
TEST_MODULES = (
    "check_application_root",
    "check_activity_domain",
    "check_architecture_domain",
    "check_desk_domain",
    "check_goal_domain",
    "check_infra_domain",
    "check_memory_append_domain",
    "check_memory_work_unit_domain",
    "check_notebook_domain",
    "check_project_domain",
    "check_project_intent_domain",
    "check_team_domain",
    "check_team_write_domain",
    "check_workitem_domain",
)
LEGACY_ROOTS = frozenset((
    "activity", "architecture", "desk", "domain", "goal", "infra", "memory",
    "notebook", "project", "team",
))


def legacy_imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found.append(node.module)
    return sorted({name for name in found if name.split(".", 1)[0] in LEGACY_ROOTS})


def main() -> int:
    failures: list[str] = []
    for module in TEST_MODULES:
        result = subprocess.run(
            [sys.executable, "-m", f"oc_app.tests.{module}"], cwd=REPO,
            capture_output=True, text=True,
        )
        if result.returncode:
            details = (result.stdout + result.stderr).strip().replace("\n", " | ")
            failures.append(f"{module}: {details}")

    # Assets and runtime support are preserved source material, not imported by
    # the OC App.  They may intentionally retain historical import paths so
    # their provenance remains readable.  The retirement gate applies to the
    # executable application packages only.
    for path in sorted((APP / "domains").rglob("*.py")):
        relative = path.relative_to(APP)
        if {"assets", "runtime_support", "vault", "__pycache__"} & set(relative.parts):
            continue
        imports = legacy_imports(path)
        if imports:
            failures.append(f"{path.relative_to(REPO)} imports legacy roots: {imports}")

    if failures:
        print("oc_app first-class migration: FAILED")
        print("\n".join(f"- {failure}" for failure in failures))
        return 1
    print("oc_app first-class migration: 11 Role contracts pass without legacy domain imports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
