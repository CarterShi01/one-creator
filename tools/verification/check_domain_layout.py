#!/usr/bin/env python3
"""Enforce the terminal first-class-citizen layout after materialize retirement."""
from __future__ import annotations

import subprocess
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
CITIZENS = {
    "architecture": "architecture-ops",
    "goal": "goal-ops",
    "infra": "infra-ops",
    "project": "project-ops",
    "project-intent": "project-intent-ops",
    "team": "team-ops",
    "workitem": "workitem-ops",
}
RETIRED_DIRECTORIES = (
    "team/ops",
    "infra/ops",
    "domain/surface_compile",
    "domain/compile",
)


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

    for citizen, ops in CITIZENS.items():
        root = REPO / citizen
        expected = root / ops
        if not expected.is_dir():
            errors.append(f"missing mechanical contract directory: {citizen}/{ops}")
        live_materialize = root / "materialize"
        if live_materialize.exists():
            errors.append(f"retired directory still exists: {live_materialize.relative_to(REPO)}")

    for relative in RETIRED_DIRECTORIES:
        if (REPO / relative).exists():
            errors.append(f"retired compatibility directory still exists: {relative}")

    if errors:
        print("Domain layout gate failed:\n- " + "\n- ".join(errors))
        return 1
    print("Domain layout gate: 7 citizens use owner-qualified ops; materialize aliases absent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
