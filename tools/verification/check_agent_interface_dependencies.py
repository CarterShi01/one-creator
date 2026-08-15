#!/usr/bin/env python3
"""Static dependency gate for the Agent interface compilation architecture."""
from __future__ import annotations

import ast
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKIP_PARTS = {".gen", ".git", "__pycache__", "tests", "reference", "archive"}


def imports(paths: list[Path], banned: set[str]) -> list[str]:
    failures: list[str] = []
    for root in paths:
        candidates = [root] if root.is_file() else sorted(root.rglob("*.py"))
        for path in candidates:
            if not path.is_file() or SKIP_PARTS.intersection(path.parts):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                names: list[str] = []
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".", 1)[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module.split(".", 1)[0]]
                for name in names:
                    if name.replace("_", "-") in banned:
                        failures.append(f"{path.relative_to(REPO)}:{node.lineno}: import {name}")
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
    rules = {
        "Domain kernel has no upward imports": imports(
            [REPO / "domain"], {"team", "brain-mcp", "agent-profile", "distribution"}),
        "Team source does not import projection/distribution": imports(
            [REPO / "team" / "api.py", REPO / "team" / "manager.py",
             REPO / "team" / "model.py", REPO / "team" / "resolver.py",
             REPO / "team" / "catalog_api.py", REPO / "team" / "usage.py",
             REPO / "team" / "ops"], {"agent-profile", "distribution", "brain-mcp"}),
        "Brain does not consume Agent Profile or Distribution": imports(
            [REPO / "brain-mcp"], {"agent-profile", "distribution"}),
        "Agent Profile does not consume Brain or Distribution": imports(
            [REPO / "agent-profile"], {"brain-mcp", "distribution"}),
        "Distribution compilers do not consume Domain/Team/Brain source": imports(
            [REPO / "distribution" / "model", REPO / "distribution" / "resolve",
             REPO / "distribution" / "render", REPO / "distribution" / "package",
             REPO / "distribution" / "apply"], {"domain", "team", "brain-mcp"}),
        "Runtime target payload has no source compiler invocation": text_refs(
            [REPO / "distribution" / "lifecycle"], {
                "runtime invokes source compiler": re.compile(
                    r"(?:agent-profile|domain|brain-mcp|distribution)/(?:ops|package|surface_compile)/")}),
        "Temporary rollout flags are retired": text_refs(
            [REPO / "domain", REPO / "brain-mcp", REPO / "agent-profile",
             REPO / "distribution", REPO / "team"], {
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
