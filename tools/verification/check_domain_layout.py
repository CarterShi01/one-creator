#!/usr/bin/env python3
"""Enforce the OC App owner-module layout."""
from __future__ import annotations

import subprocess
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / "oc_app" / "modules"
MODULES = frozenset({
    "account", "assistant", "audit", "authorization", "information",
    "distribution", "message", "notebook", "notifications", "operations",
    "plan", "project", "project_adoption", "project_intent", "reconciliation", "resident", "schedule",
    "speech", "team", "work",
})
LAYERS = ("api", "application", "domain", "adapters")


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
             if path.is_dir() and not path.name.startswith("__")
             and (path / "__init__.py").is_file()}
    if found != MODULES:
        errors.append(f"module set mismatch: expected={sorted(MODULES)}, actual={sorted(found)}")
    for module in sorted(MODULES):
        root = ROOT / module
        for layer in LAYERS:
            layer_root = root / layer
            if not layer_root.is_dir():
                errors.append(f"{module} missing {layer}/")
            elif not (layer_root / "__init__.py").is_file():
                errors.append(f"{module}/{layer} missing __init__.py")

    if errors:
        print("Domain layout gate failed:\n- " + "\n- ".join(errors))
        return 1
    print(f"Domain layout gate: {len(MODULES)} owner modules × {len(LAYERS)} layers pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
