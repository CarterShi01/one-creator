#!/usr/bin/env python3
"""Keep the new domain layers directional while legacy code still coexists.

This intentionally checks imports rather than filenames: a moved helper is not
an architectural migration if an HTTP/MCP controller can still reach SQLite or
Storage directly.
"""

from __future__ import annotations

import ast
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
APP = REPO / "oc_app"


def imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add("." * node.level + node.module)
    return found


def forbidden(path: Path, prefixes: tuple[str, ...]) -> list[str]:
    """Return prefix matches, including relative imports.

    Leading dots are preserved by the AST, so matching module components also
    prevents ``from ..infrastructure`` from bypassing an absolute-name rule.
    """

    bad: list[str] = []
    for name in imports(path):
        normalized = name.lstrip(".")
        if normalized.startswith(prefixes) or any(prefix in normalized.split(".") for prefix in prefixes):
            bad.append(name)
    return sorted(bad)


def main() -> int:
    violations: list[str] = []
    for path in APP.glob("domains/*/models/**/*.py"):
        bad = forbidden(path, ("contexture", "storage", "sqlite3", "persistence", "infrastructure", "controllers", "use_cases"))
        if bad:
            violations.append(f"{path.relative_to(REPO)} model imports runtime/infrastructure: {sorted(bad)}")
    for path in APP.glob("domains/*/use_cases/**/*.py"):
        bad = forbidden(path, ("contexture", "storage", "sqlite3", "persistence", "infrastructure", "controllers"))
        if bad:
            violations.append(f"{path.relative_to(REPO)} use case imports adapter/runtime: {sorted(bad)}")
    for path in APP.glob("domains/*/controllers/**/*.py"):
        bad = forbidden(path, ("storage", "sqlite3", "persistence", "infrastructure"))
        if bad:
            violations.append(f"{path.relative_to(REPO)} controller bypasses use case/repository boundary: {sorted(bad)}")
    if violations:
        print("oc_app layering: FAILED")
        print("\n".join(f"- {line}" for line in violations))
        return 1
    print("oc_app layering: models → use_cases → controllers boundary holds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
