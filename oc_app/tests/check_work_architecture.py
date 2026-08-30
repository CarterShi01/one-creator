"""The replacement work path must stay independent of legacy orchestration."""

from __future__ import annotations

import ast
from pathlib import Path

from oc_app.platform.persistence.object_db import AUTOMATION_ATTEMPT_SCHEMA_SQL


ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN = (
    "oc_app.modules.workitem", "oc_app.modules.work_plan",
    "oc_app.modules.execution", "hands.runner",
)


def check() -> None:
    roots = (
        ROOT / "automation", ROOT / "hands/task_sessions",
        ROOT / "oc_app/modules/work", ROOT / "oc_app/capabilities/work",
    )
    violations = []
    for root in roots:
        for path in root.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                for name in names:
                    if any(name == prefix or name.startswith(prefix + ".") for prefix in FORBIDDEN):
                        violations.append(f"{path.relative_to(ROOT)} imports {name}")
    assert not violations, violations

    schema = AUTOMATION_ATTEMPT_SCHEMA_SQL.lower()
    for forbidden_column in (" status ", " state ", " retry", " result ", " transcript"):
        assert forbidden_column not in schema, forbidden_column


def main() -> int:
    check()
    print("Work architecture: replacement path has no legacy imports or copied runtime state")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
