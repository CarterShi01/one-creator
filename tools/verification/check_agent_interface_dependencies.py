#!/usr/bin/env python3
"""Static dependency gate for the Agent interface compilation architecture."""
from __future__ import annotations

import ast
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKIP_PARTS = {".gen", ".git", "__pycache__", "tests", "reference", "archive"}


def imports(
    paths: list[Path], banned: set[str], *, allowed_modules: set[str] = frozenset()
) -> list[str]:
    failures: list[str] = []
    for root in paths:
        candidates = [root] if root.is_file() else sorted(root.rglob("*.py"))
        for path in candidates:
            if not path.is_file() or SKIP_PARTS.intersection(path.parts):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                names: list[tuple[str, str]] = []
                if isinstance(node, ast.Import):
                    names = [
                        (alias.name.split(".", 1)[0], alias.name)
                        for alias in node.names
                    ]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [(node.module.split(".", 1)[0], node.module)]
                for name, module in names:
                    if name.replace("_", "-") in banned and module not in allowed_modules:
                        failures.append(f"{path.relative_to(REPO)}:{node.lineno}: import {module}")
    return failures


def text_refs(paths: list[Path], patterns: dict[str, re.Pattern[str]]) -> list[str]:
    failures: list[str] = []
    for root in paths:
        candidates = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in candidates:
            if (not path.is_file() or SKIP_PARTS.intersection(path.parts)
                    or path.suffix not in {".py", ".sh", ".yaml", ".yml"}):
                continue
            body = path.read_text(encoding="utf-8", errors="replace")
            for label, pattern in patterns.items():
                for match in pattern.finditer(body):
                    line = body.count("\n", 0, match.start()) + 1
                    failures.append(f"{path.relative_to(REPO)}:{line}: {label}")
    return failures


def main() -> int:
    retired_host = "brain" + "-mcp"
    retired_profile = "agent" + "-profile"
    rules = {
        "Retired architecture roots are absent": [name for name in
            (retired_host, retired_profile, "domain") if (REPO / name).exists()],
        "OC App domains do not import hosts or providers": imports(
            [path for path in (REPO / "oc_app" / "modules").glob("*/domain")],
            {"contexture", "cockpit", "runner", retired_host, retired_profile}),
        "OC App consumes only Cockpit/Runner Contexture declarations": imports(
            [REPO / "oc_app"], {"cockpit", "runner", retired_host, retired_profile},
            allowed_modules={"cockpit.capability_interface", "runner.capability_interface"},
        ),
        "Distribution compilers do not consume mutable Team source": imports(
            [REPO / "distribution" / "model", REPO / "distribution" / "resolve",
             REPO / "distribution" / "render", REPO / "distribution" / "package",
             REPO / "distribution" / "apply"], {"domain", "team", retired_host}),
        "Runtime target payload has no source compiler invocation": text_refs(
            [REPO / "distribution" / "lifecycle"], {
                "runtime invokes source compiler": re.compile(
                    rf"(?:{retired_profile}|domain|{retired_host}|distribution)/(?:ops|package|compiler)/")}),
        "Temporary rollout flags are retired": text_refs(
            [REPO / "oc_app", REPO / "distribution"], {
                "retired rollout flag": re.compile(
                    r"OC_(?:DOMAIN_SURFACE_MODE|BRAIN_REGISTRY_MODE|DISTRIBUTION_ENGINE)\b")}),
    }
    failed = False
    for label, leaks in rules.items():
        if leaks:
            failed = True
            print(f"✗ {label}")
            for leak in leaks[:20]:
                print(f"    {leak}")
        else:
            print(f"✓ {label}")
    if failed:
        return 1
    print("Agent interface dependency gate: all green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
