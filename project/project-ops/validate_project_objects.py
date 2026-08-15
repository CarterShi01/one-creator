#!/usr/bin/env python3
"""Validate Project objects and their Goal references in the center Object DB."""

import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BRAIN = os.path.join(REPO, "brain-mcp")
# Keep this entry point self-contained.  ``object_repository`` lives in the
# kernel directory while the storage facade it imports lives at
# ``brain-mcp/_repo.py``; both roots are part of the declared validator's
# runtime contract and cannot be supplied by an accidental PYTHONPATH.
for path in (BRAIN, os.path.join(BRAIN, "kernel"), REPO):
    if path not in sys.path:
        sys.path.insert(0, path)

from object_repository import ObjectRows  # noqa: E402
from goal.model import Area, Goal  # noqa: E402
from project.model import Project  # noqa: E402


def main():
    Area.__store__.bind(ObjectRows("area"))
    Goal.__store__.bind(ObjectRows("goal"))
    Project.__store__.bind(ObjectRows("project"))
    errors = Project.check_all()
    for error in errors:
        print("ERROR " + error)
    if not errors:
        print("PASS Project Object DB (%d projects)" % len(Project.rows()))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
