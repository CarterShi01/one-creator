#!/usr/bin/env python3
"""OC-owned AST boundary gate. No imports of scanned code, no live data access.

Reviewable exceptions bind path, lexical symbol, rule and exact AST expression;
new calls in an approved function are NOT approved. Counts and stale exceptions
are checked. This is a code-review gate, not a Python sandbox or whole-program
dataflow proof. Dynamic dispatch must still be reviewed.
"""
from __future__ import annotations

import ast
from collections import Counter
import json
from pathlib import Path
import re
import sys

REPO = Path(__file__).resolve().parents[2]
POLICY = Path(__file__).with_name("owned-boundary-exceptions.json")
ROOTS = ("storage", "oc_app", "automation", "hands/control", "hands/task_sessions", "ops/recovery")
# Ownership exclusions, not violation allowlists. Never enter upstream/provider
# trees, generated artifacts or test directories. Inline fixtures are reviewed
# with the same expression-level exceptions as ordinary code.
EXCLUDED_PARTS = {"providers", "vendor", "upstream", "tests", "__pycache__", ".gen"}
LEGACY = {
    "oc_app.platform.persistence.atomic_file": {"file_lock", "write_text"},
    "oc_app.platform.persistence.object_db": {"connect", "transaction", "ensure_schema"},
    "hands.control.adapters.persistence": {"connect", "transaction", "ensure_schema"},
    "storage.paths": {"platform_path", "team_path", "ledger_path", "project_path"},
    "oc_app.platform.persistence": {"file_lock", "write_text"},
}
SQL = re.compile(r"\b(?:PRAGMA|CREATE\s+(?:TEMP(?:ORARY)?\s+)?(?:TABLE|INDEX|TRIGGER|VIEW)|ALTER\s+TABLE|DROP\s+(?:TABLE|INDEX|TRIGGER|VIEW))\b", re.I)


def source_paths(root=REPO):
    for name in ROOTS:
        base = root / name
        if not base.exists():
            continue
        # Prune before reading, including provider source and personal state.
        import os
        for directory, dirs, files in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_PARTS and not d.startswith("."))
            for filename in sorted(files):
                path = Path(directory) / filename
                harness = path.parent == root / "storage/storage-ops" and (
                    filename.startswith(("selftest_", "verify_")) or filename == "check_owned_boundary.py")
                if filename.endswith(".py") and not harness:
                    yield path


def scan_text(path, text):
    tree = ast.parse(text, filename=path)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    aliases = {}
    values = {}
    module = path.removesuffix(".py").replace("/", ".")
    package = module if module.endswith(".__init__") else module.rsplit(".", 1)[0]
    package = package.removesuffix(".__init__")

    def imported(node):
        if not node.level:
            return node.module or ""
        parts = package.split(".")
        return ".".join(parts[:len(parts) - node.level + 1] + ([node.module] if node.module else []))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                aliases[item.asname or item.name.split(".")[0]] = item.name if item.asname else item.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            for item in node.names:
                aliases[item.asname or item.name] = imported(node) + "." + item.name
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    values.setdefault(target.id, []).append(node.value)

    def qualified(node):
        if isinstance(node, ast.Name):
            return aliases.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            return qualified(node.value) + "." + node.attr
        return ast.unparse(node)

    def strings(node, seen=frozenset()):
        if len(seen) > 3:
            return ""
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name) and node.id not in seen:
            return " ".join(strings(v, seen | {node.id}) for v in values.get(node.id, ()))
        return " ".join(strings(c, seen) for c in ast.iter_child_nodes(node))

    findings = []

    def report(rule, node):
        symbols = []
        parent = node
        while parent in parents:
            parent = parents[parent]
            if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                symbols.insert(0, parent.name)
        expression = ast.unparse(node)
        findings.append(dict(path=path, symbol=".".join(symbols), rule=rule,
                             expression=expression, line=node.lineno))

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [imported(node) + "." + a.name for a in node.names])
            if path.startswith("storage/") and "/storage-ops/" not in path:
                if any(n.split(".")[0] in {"oc_app", "automation", "hands", "ops", "hermes", "team"} for n in names):
                    report("storage-reverse-import", node)
            for base, members in LEGACY.items():
                if any(n == base + "." + member for n in names for member in members | {"*"}):
                    report("legacy-mechanics", node)
        if not isinstance(node, ast.Call):
            continue
        name = qualified(node.func)
        if name in {"sqlite3.connect", "sqlite3.dbapi2.connect"}:
            report("sqlite-connect", node)
        if name.endswith((".execute", ".executemany", ".executescript")) and node.args:
            if SQL.search(strings(node.args[0])):
                report("runtime-sql-mechanics", node)
        if name in {"__import__", "importlib.import_module"} and node.args:
            target = strings(node.args[0])
            if path.startswith("storage/") and "/storage-ops/" not in path and target.split(".")[0] in {"oc_app", "hands", "automation", "ops"}:
                report("storage-reverse-import", node)
        if any(name == base + "." + member for base, members in LEGACY.items() for member in members):
            report("legacy-mechanics", node)
        # Ban ambient central-root reads outside the reviewed configuration seam.
        if name in {"os.getenv", "os.environ.get", "os.environ.__getitem__"} and "OC_STORAGE_ROOT" in strings(node):
            report("ambient-storage-root", node)
        raw_write = name in {"json.dump", "io.open", "builtins.open", "open"} and name == "json.dump"
        raw_write |= name.endswith((".write_text", ".write_bytes"))
        if name in {"open", "builtins.open", "io.open"} or name.endswith(".open"):
            mode = node.args[1] if len(node.args) > 1 else None
            if name.endswith(".open") and name not in {"io.open", "builtins.open", "os.open"}:
                mode = node.args[0] if node.args else None
            mode = next((k.value for k in node.keywords if k.arg == "mode"), mode)
            if mode is not None and isinstance(mode, ast.Constant) and isinstance(mode.value, str):
                raw_write |= bool(set(mode.value) & set("wax+"))
        if raw_write:
            report("raw-file-write", node)
    # Subscript form is not a Call.
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and qualified(node.value) == "os.environ" and strings(node.slice) == "OC_STORAGE_ROOT":
            report("ambient-storage-root", node)
    return findings


def identity(row):
    return tuple(row[k] for k in ("path", "symbol", "rule", "expression"))


def check(root=REPO, policy=POLICY):
    findings = []
    paths = list(source_paths(root))
    for path in paths:
        findings.extend(scan_text(path.relative_to(root).as_posix(), path.read_text(encoding="utf-8")))
    approved = []
    for group in json.loads(policy.read_text(encoding="utf-8"))["exceptions"]:
        for expression in group["expressions"]:
            approved.append({**group, "expression": expression, "count": group.get("count", 1)})
    observed = Counter(identity(row) for row in findings)
    exceptions = {}
    errors = []
    for row in approved:
        key = identity(row)
        if key in exceptions or not row.get("reason") or not row.get("owner") or row.get("count", 0) < 1:
            errors.append({"rule": "invalid-exception", "path": row.get("path")})
        exceptions[key] = row["count"]
        if observed[key] != row["count"]:
            errors.append({"rule": "stale-or-expanded-exception", "path": row["path"], "symbol": row["symbol"]})
    errors.extend(row for row in findings if identity(row) not in exceptions)
    return {"ok": not errors, "scanned": len(paths), "exceptions": len(approved), "errors": errors}


def main():
    if "--findings" in sys.argv:
        print(json.dumps([f for p in source_paths() for f in scan_text(p.relative_to(REPO).as_posix(), p.read_text(encoding="utf-8"))], indent=2))
        return 0
    result = check()
    print(json.dumps(result, indent=2))
    return int(not result["ok"])


if __name__ == "__main__":
    raise SystemExit(main())