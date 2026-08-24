#!/usr/bin/env python3
"""Enforce the Contexture-native OC App domain layout."""
from __future__ import annotations

import subprocess
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / "oc_app" / "domains"
NATIVE_DOMAINS = frozenset({"account", "activity", "architecture", "audit", "conversation", "desk", "goal", "infra",
                            "memory", "notebook", "project", "project_intent", "schedule",
                            "team", "work_execution", "workitem"})
FACADE_DOMAINS = frozenset({"distribution", "runner"})


def tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files"], cwd=REPO, check=True, text=True, capture_output=True
    )
    return result.stdout.splitlines()


def main() -> int:
    errors: list[str] = []
    tracked = tracked_files()

    materialize = sorted(path for path in tracked if "/materialize/" in f"/{path}/")
    if materialize:
        errors.append("tracked materialize paths:\n  " + "\n  ".join(materialize))

    found = {path.name for path in ROOT.iterdir()
             if path.is_dir() and not path.name.startswith("__")}
    expected = NATIVE_DOMAINS | FACADE_DOMAINS
    if found != expected:
        errors.append(f"domain set mismatch: expected={sorted(expected)}, actual={sorted(found)}")
    for citizen in sorted(NATIVE_DOMAINS):
        root = ROOT / citizen
        for component in ("controllers", "infrastructure"):
            if not (root / component).is_dir():
                errors.append(f"{citizen} missing {component}/")
        if (root / "materialize").exists():
            errors.append(f"{citizen} retains retired materialize/")
    for citizen in sorted(FACADE_DOMAINS):
        if not (ROOT / citizen / "http.py").is_file():
            errors.append(f"{citizen} missing OC App HTTP facade")

    if errors:
        print("Domain layout gate failed:\n- " + "\n- ".join(errors))
        return 1
    print(f"Domain layout gate: {len(NATIVE_DOMAINS)} Contexture-native + {len(FACADE_DOMAINS)} facade domains pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
