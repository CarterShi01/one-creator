#!/usr/bin/env python3
"""Reflux producer: fixed Workflow fanout, stable retry, rotate-last semantics."""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import reflux_adapter as R  # noqa: E402


checks = []


def check(label, condition, got=None):
    print(("  ✓ " if condition else "  ✗ ") + label +
          ("" if condition else " | got=%r" % (got,)))
    checks.append(bool(condition))


class Pending:
    def __init__(self, groups):
        self.groups = groups
        self.rotations = 0

    def build_digest_by_role(self):
        return dict(self.groups)

    def _rotate_pending(self):
        self.rotations += 1
        return "shipped/week.md"


pending = Pending({"general": "one", "dev": "two"})
calls = []


def instantiate(name, run_id, inputs, principal):
    calls.append((name, run_id, inputs, principal))
    return {"ok": True, "workflow": name, "workitem_id": "wi-%d" % len(calls),
            "workitem_ref": "workitem://one-creator/wi-%d" % len(calls),
            "deduped": len(calls) > 2, "request_id": "req-%d" % len(calls)}


out = R.start("oc-reflux-reflect-weekly:2026-W33", "founder",
              reflux_module=pending, instantiate_fn=instantiate)
check("one fixed Workflow per sorted source role",
      [call[2]["source_role"] for call in calls] == ["dev", "general"]
      and all(call[0] == R.WORKFLOW for call in calls), calls)
check("child identities are stable, bounded and role-distinct",
      calls[0][1] != calls[1][1]
      and all(call[1].startswith("oc-reflux-reflect-weekly:2026-W33:") for call in calls), calls)
check("authenticated principal owns every Workflow instance",
      all(call[3] == "founder" for call in calls), calls)
check("pending rotates once only after every graph is durable",
      pending.rotations == 1 and out["groups"] == 2 and out["rotated_to"], out)

empty = Pending({})
skipped = R.start("week", "founder", reflux_module=empty, instantiate_fn=instantiate)
check("empty pending is a healthy no-op", skipped.get("skipped") and empty.rotations == 0, skipped)

failed = Pending({"dev": "ok", "qa": "boom"})


def fail_second(name, run_id, inputs, principal):
    if inputs["source_role"] == "qa":
        raise RuntimeError("injected")
    return {"ok": True, "workflow": name, "workitem_id": "wi-ok", "request_id": "req-ok"}


try:
    R.start("week", "founder", reflux_module=failed, instantiate_fn=fail_second)
except RuntimeError:
    pass
check("partial Workflow failure never archives pending", failed.rotations == 0, failed.rotations)

print("\n== selftest_reflux_producer %s ==" % ("PASS" if all(checks) else "FAIL"))
sys.exit(0 if all(checks) else 1)
