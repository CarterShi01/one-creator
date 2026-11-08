"""Offline bidirectional source/import-graph isolation; no application imports."""
from __future__ import annotations

import argparse
import ast
import json
import os
from pathlib import Path
import posixpath
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from deployment.product_sources import (
    ProductBoundaryError, forbidden_import, forbidden_path, matches, policy,
)


def ignored(name: str) -> bool:
    return any(p in {".git", ".gen", "node_modules", "__pycache__", ".venv", "dist", "output"}
               for p in Path(name).parts)


def import_edges(name: str, data: bytes) -> list[tuple[int, str]]:
    tree = ast.parse(data, filename=name)
    package = name.removesuffix(".py").split("/")
    package = package[:-1]
    edges = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            edges.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = ".".join(package[:len(package) - node.level + 1] + ([base] if base else []))
            edges.append((node.lineno, base))
            edges.extend((node.lineno, base + "." + alias.name) for alias in node.names)
        elif isinstance(node, ast.Call) and node.args:
            function = node.func
            called = function.id if isinstance(function, ast.Name) else getattr(function, "attr", "")
            if called in {"__import__", "import_module"}:
                value = node.args[0]
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    edge = value.value
                    if edge.startswith("."):
                        level = len(edge) - len(edge.lstrip("."))
                        edge = ".".join(package[:len(package) - level + 1] + [edge.lstrip(".")])
                    edges.append((node.lineno, edge))
    return edges


def ui_graph(root: Path, rules: dict) -> tuple[list[str], int]:
    """Follow production entries AND audit all production modules (including lazy chunks)."""
    config = rules["source_boundary"]
    files = {p.relative_to(root).as_posix() for folder in config["ui_roots"]
             for p in (root / folder).rglob("*") if p.is_file()
             and p.suffix in {".ts", ".tsx", ".js", ".jsx", ".mjs"}
             and not any(part in {"test", "tests"} for part in p.relative_to(root).parts)
             and not any(marker in p.name for marker in (".test.", ".spec.", ".stories."))
             and not ignored(p.relative_to(root).as_posix())}
    queue = list(files | set(config["ui_entries"]))
    visited, errors = set(), []
    pattern = re.compile(r'''(?:\b(?:import|export)\s+(?:[^;'"`]*?\s+from\s*)?|\b(?:import|require)\s*\(\s*)["']([^"']+)["']''')
    aliases = sorted(config["ui_aliases"].items(), key=lambda row: -len(row[0]))
    while queue:
        name = queue.pop()
        if name in visited:
            continue
        visited.add(name)
        path = root / name
        if path.is_symlink() or any(p.is_symlink() for p in path.parents if p != root.parent):
            errors.append(f"production UI symlink boundary: {name}")
            continue
        if forbidden_path(name, rules):
            errors.append(f"production UI reaches dedicated implementation: {name}")
        if not path.is_file():
            errors.append(f"missing production UI module: {name}")
            continue
        text = path.read_text(encoding="utf-8")
        # Ignore comments, not string literals: historical prose is not an edge.
        text = re.sub(r"/\*[\s\S]*?\*/|(?m:^\s*//.*$)", "", text)
        if re.search(r'''(?<![\w.])(?:import|require)\s*\(\s*(?!\s*["'])[^\s]''', text):
            errors.append(f"{name}: unreviewed nonliteral production UI import")
        for specifier in pattern.findall(text):
            if specifier.startswith("."):
                target = posixpath.normpath(posixpath.join(posixpath.dirname(name), specifier))
            else:
                alias = next(((a, value) for a, value in aliases
                              if specifier == a or (a.endswith("/") and specifier.startswith(a))), None)
                if alias:
                    target = alias[1] + specifier[len(alias[0]):]
                elif any(token in specifier.lower() for token in ("hermes", "mock-hermes")):
                    errors.append(f"{name}: dedicated UI package import {specifier}")
                    continue
                else:
                    continue
            target = posixpath.normpath(target)
            if target.startswith("../") or forbidden_path(target, rules):
                errors.append(f"{name}: UI import outside product boundary {specifier}")
                continue
            candidates = [target, *[target + ext for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".json")],
                          *[target + "/index" + ext for ext in (".ts", ".tsx", ".js", ".jsx")]]
            if target.endswith((".js", ".jsx", ".mjs")):
                stem = target.rsplit(".", 1)[0]
                candidates.extend(stem + ext for ext in (".ts", ".tsx", ".mts"))
            resolved = next((p for p in candidates if (root / p).is_file()), None)
            if resolved is None:
                errors.append(f"{name}: unresolved production UI import {specifier}")
            elif Path(resolved).suffix in {".ts", ".tsx", ".js", ".jsx", ".mjs"}:
                queue.append(resolved)
    return errors, len(visited)


def check(root: Path) -> dict:
    rules = policy()
    config = rules["source_boundary"]
    errors, counts = [], {"product_python": 0, "external_python": 0}
    for folder in [*config["product_python_roots"], "hermes"]:
        for path in (root / folder).rglob("*.py"):
            name = path.relative_to(root).as_posix()
            if ignored(name) or "tests" in Path(name).parts or path.name.startswith(("test_", "selftest_")):
                continue
            external = folder == "hermes"
            if external and any(matches(name, p) for p in config["runtime_excluded_paths"]):
                continue
            counts["external_python" if external else "product_python"] += 1
            try:
                edges = import_edges(name, path.read_bytes())
            except (SyntaxError, UnicodeError) as error:
                errors.append(f"{name}: invalid source: {error}")
                continue
            for line, edge in edges:
                if ((external and edge.split(".")[0] in config["runtime_forbidden_import_roots"])
                        or (not external and forbidden_import(edge, rules))):
                    errors.append(f"{name}:L{line}: forbidden source import {edge}")
    for current, directories, files in os.walk(root, followlinks=False):
        directories[:] = [d for d in directories
                          if not ignored((Path(current) / d).relative_to(root).as_posix())
                          and d not in {"vendor", "hermes"}]
        for filename in files:
            name = (Path(current) / filename).relative_to(root).as_posix()
            if any(matches(name, p) for p in config["reviewed_historical_paths"]):
                continue
            if "hermes" in name.lower() or forbidden_path(name, rules):
                errors.append(f"dedicated implementation name outside external root: {name}")
    ui_errors, counts["production_ui_modules"] = ui_graph(root, rules)
    errors.extend(ui_errors)
    if errors:
        raise ProductBoundaryError("\n".join(sorted(set(errors))))
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        print(json.dumps({"ok": True, **check(args.root)}, sort_keys=True))
        return 0
    except (ProductBoundaryError, OSError, SyntaxError, UnicodeError) as error:
        print(str(error))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
