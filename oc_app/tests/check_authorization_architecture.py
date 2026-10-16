"""Static ownership and dependency rules for the Authorization boundary."""

from __future__ import annotations

import ast
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
ACCOUNT = REPO / "oc_app" / "modules" / "account"
AUTHORIZATION = REPO / "oc_app" / "modules" / "authorization"
MODULES = REPO / "oc_app" / "modules"


def imports(path: Path) -> tuple[str, ...]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return tuple(names)


def check() -> None:
    errors: list[str] = []
    for path in ACCOUNT.rglob("*.py"):
        if any("authorization" in name for name in imports(path)):
            errors.append(f"Account imports Authorization: {path.relative_to(REPO)}")
    for path in AUTHORIZATION.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if "oc_account_" in source:
            errors.append(f"Authorization reads Account private tables: {path.relative_to(REPO)}")
        if path.parent.name == "domain" and any(
            ".application" in name or ".adapters" in name for name in imports(path)
        ):
            errors.append(f"Authorization Domain depends inward incorrectly: {path.relative_to(REPO)}")
    for module in MODULES.iterdir():
        if not module.is_dir() or module.name == "authorization":
            continue
        for path in module.rglob("*.py"):
            if "oc_authorization_" in path.read_text(encoding="utf-8"):
                errors.append(f"Module reads Authorization private tables: {path.relative_to(REPO)}")
    expected = {
        "oc_authorization_authority", "oc_tenant", "oc_resource_scope",
        "oc_scope_membership", "oc_capability_assignment", "oc_access_revision",
        "oc_authorization_import",
    }
    schema_source = (AUTHORIZATION / "adapters" / "sql_repository.py").read_text(encoding="utf-8")
    missing = sorted(table for table in expected if f"CREATE TABLE {table}" not in schema_source)
    if missing:
        errors.append("Authorization schema tables missing: " + ", ".join(missing))
    if errors:
        raise AssertionError("\n".join(errors))


def main() -> int:
    check()
    print("oc_app Authorization architecture: AuthN/AuthZ ownership boundary passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
