#!/usr/bin/env python3
"""Validate Goal-domain objects in the center Object DB."""

import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BRAIN = os.path.join(REPO, "brain-mcp")
# ``object_repository`` is intentionally importable as a standalone kernel
# module, but its storage port resolves the repository facade from
# ``brain-mcp/_repo.py``.  Add both public roots explicitly so this validator
# behaves the same when called directly, from Domain ops.validate, or in CI;
# it must not rely on an ambient PYTHONPATH.
for path in (BRAIN, os.path.join(BRAIN, "kernel"), REPO):
    if path not in sys.path:
        sys.path.insert(0, path)

from object_repository import ObjectRows  # noqa: E402
from goal.model import Area, Focus, Goal  # noqa: E402


def _seed_isolated_authority(rows):
    """Create the smallest valid authority for the CI-only Object DB.

    A production authority must already contain its singleton Focus and a valid
    Area budget allocation.  The Domain validation runner marks only its
    ephemeral database as isolated; never repair or seed a live database here.
    """
    if os.environ.get("OC_DOMAIN_VALIDATION_ISOLATED") != "1":
        return
    if rows["area"].get_row("validation") is None:
        rows["area"].restore_row("validation", {
            "slug": "validation",
            "title": "Validation",
            "why": "Exercise the Goal domain invariants in an isolated authority.",
            "budget": 100,
            "standard": "All declared invariants pass.",
            "status": "active",
            "objects": ["Note"],
        })
    if rows["focus"].get_row("current") is None:
        rows["focus"].restore_row("current", {
            "id": "current",
            "main_thread": "Validate the Goal domain contract",
            "week_top": [],
            "not_doing": [],
        })


def main():
    rows = {name: ObjectRows(name) for name in ("area", "goal", "focus")}
    _seed_isolated_authority(rows)
    Area.__store__.bind(rows["area"])
    Goal.__store__.bind(rows["goal"])
    Focus.__store__.bind(rows["focus"])
    errors = []
    for target in (Area, Goal, Focus):
        errors.extend(target.check_all())
    for error in errors:
        print("ERROR " + error)
    if not errors:
        print("PASS Goal Object DB (%d areas, %d goals)" %
              (len(Area.rows()), len(Goal.rows())))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
