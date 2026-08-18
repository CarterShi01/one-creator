#!/usr/bin/env python3
"""Enforce the terminal first-class-citizen layout after materialize retirement."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from domain.compiler.discover import domain_dir  # noqa: E402

# Each citizen's mechanical-contract directory, named relative to the citizen's
# own home rather than to the repo root: where that home is, is the compiler's
# declaration to make, not a second copy of it kept here.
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
        root = domain_dir(REPO, citizen)
        expected = root / ops
        if not expected.is_dir():
            errors.append("missing mechanical contract directory: "
                          f"{expected.relative_to(REPO).as_posix()}")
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
