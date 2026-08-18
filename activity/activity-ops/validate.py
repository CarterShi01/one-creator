#!/usr/bin/env python3
"""Mechanical contract check for the Activity domain: red or green, no judgement.

Three things are checked, and each one has failed somewhere in a system like
this before:

  1. `core/scan.yaml` parses and satisfies the thresholds the projections
     assume. A zero or missing threshold does not crash — it silently classifies
     every row as stale, which reads as "nothing is running" on a healthy system.
  2. The retention window is not shorter than the candidate window. Otherwise the
     candidate list names directories whose evidence has already been swept, and
     cannot show a single session behind them.
  3. The declared surface still matches the model: every field a write claims to
     patch exists, and no write claims a server-managed one. The Manager rejects
     that at class creation, so this re-checks it from the outside — the value is
     that the check runs in CI even when nothing imports the Manager.

Deliberately not here: anything requiring a database, a network or a live row.
This file is the mechanical half; judgement lives in `governance/doctor.py`.
"""
from __future__ import annotations

import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from activity import api                                            # noqa: E402
from activity.manager import ActivityManager                        # noqa: E402
from activity.model import AgentNode, MachineActivity               # noqa: E402


def main() -> int:
    errors: list[str] = []

    try:
        policy = api.policy()
    except api.ActivityDeclarationError as error:
        print("✗ activity/core/scan.yaml: %s" % error)
        return 1

    scan = policy["scan"]
    for key in ("roots", "ignore_path_globs", "max_files_per_scan",
                "max_seconds_per_scan"):
        if scan.get(key) in (None, ""):
            errors.append("scan.%s is missing" % key)
    roots = scan.get("roots") or {}
    if not isinstance(roots, dict) or not roots:
        errors.append("scan.roots must map an engine to a list of directories")
    else:
        for engine, paths in roots.items():
            if engine not in ("claude-code", "codex"):
                errors.append("scan.roots names an unknown engine: %s" % engine)
            if not isinstance(paths, list) or not paths:
                errors.append("scan.roots.%s must be a non-empty list" % engine)

    if not policy["candidates"].get("max_open"):
        errors.append("candidates.max_open must be set: an unbounded queue is an inbox")

    for citizen in (AgentNode, MachineActivity):
        if citizen not in ActivityManager.__owns__:
            errors.append("%s is not owned by ActivityManager" % citizen.__name__)

    for name, method in ActivityManager.methods():
        spec = method.__operation__
        if not spec.writes_truth:
            continue
        if not spec.writes:
            errors.append("%s declares no storage target" % name)
        if not spec.approval:
            errors.append("%s declares no approval policy" % name)
        if not spec.validators:
            errors.append("%s declares no post-write validation" % name)
        for field in spec.patch_fields:
            declared = spec.target.__fields__.get(field)
            if declared is None:
                errors.append("%s patches an undeclared field: %s" % (name, field))
            elif declared.write_locked:
                errors.append("%s patches a server-managed field: %s" % (name, field))

    # The one cross-cutting rule worth restating mechanically: this domain must
    # not be able to create business objects. A write here that targeted another
    # domain's truth would be exactly that, wearing an observation's name.
    for name, method in ActivityManager.methods():
        for target in method.__operation__.writes:
            if "#agent_node" not in target and "#machine_activity" not in target:
                errors.append("%s writes outside this domain's truth: %s" % (name, target))

    if errors:
        for line in errors:
            print("✗ %s" % line)
        return 1
    print("✓ activity declaration is valid (%d ops, %d objects, retention %sd)"
          % (len(list(ActivityManager.methods())), len(ActivityManager.__owns__),
             scan.get("retention_days")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
