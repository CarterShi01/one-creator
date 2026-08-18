#!/usr/bin/env python3
"""Red/green example for the observation's own health check.

`findings()` is pure, so every case here is a literal — no database, no Infra
read, no clock dependence beyond what is passed in.

The case that matters most is the first one: **a declared seat that never
reported must be a finding**. Nothing else in the system notices that state — the
seat still exists on paper and the panorama just shows a quiet row — so if this
check does not raise it, "installed and then silently broken" is invisible
forever.
"""
from __future__ import annotations

import datetime as DT
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from activity import api                                            # noqa: E402
from activity.governance import doctor                              # noqa: E402

PASSED = FAILED = 0


def check(label, condition, got=None):
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print("  ✓ %s" % label)
    else:
        FAILED += 1
        print("  ✗ %s%s" % (label, "" if got is None else " — got %r" % (got,)))


def ago(**kw):
    return api.iso(api.now_utc() - DT.timedelta(**kw))


def kinds(report):
    return {item["kind"] for item in report}


def main():
    policy = api.policy()
    seats = [{"hand_ref": "hand://cc-core", "title": "CC on core"},
             {"hand_ref": "hand://codex-core", "title": "Codex on core"}]

    live = [{"node_id": "core:codex", "kind": "runner", "hand_ref": "hand://codex-core",
             "last_seen": ago(seconds=10), "health": "ok", "capacity": 1, "active": 0}]
    machines = [{"machine": "core", "scanned_at": ago(hours=2),
                 "sightings": [], "dismissals": []}]

    report = doctor.findings(live, machines, policy_document=policy, seats=seats)
    check("a declared seat that never reported is raised",
          "declared-seat-never-reported" in kinds(report), report)
    check("and the seat that did report is not",
          sum(1 for item in report
              if item["kind"] == "declared-seat-never-reported") == 1, report)

    quiet = [dict(live[0], last_seen=ago(hours=5))]
    report = doctor.findings(quiet, machines, policy_document=policy, seats=seats)
    check("a seat that reported once but has gone quiet is NOT re-raised as never seen",
          sum(1 for item in report
              if item["kind"] == "declared-seat-never-reported") == 1, report)

    stranger = live + [{"node_id": "laptop:cc", "kind": "interactive",
                        "hand_ref": "hand://laptop-cc", "last_seen": ago(seconds=5),
                        "health": "ok", "capacity": 0, "active": 0}]
    report = doctor.findings(stranger, machines, policy_document=policy, seats=seats)
    check("presence from a seat Infra never declared is reported, not hidden",
          "undeclared-seat-reporting" in kinds(report), report)

    anonymous = [{"node_id": "who:cc", "kind": "interactive", "hand_ref": "",
                  "last_seen": ago(seconds=5), "health": "ok"}]
    report = doctor.findings(anonymous, machines, policy_document=policy, seats=seats)
    check("a seat reporting without a hand_ref is called out",
          "seat-without-hand-ref" in kinds(report), report)

    old = [{"machine": "core", "scanned_at": ago(days=9), "sightings": [], "dismissals": []}]
    report = doctor.findings(live, old, policy_document=policy, seats=seats)
    check("a machine whose scan has gone stale is raised",
          "scan-stale" in kinds(report), report)
    check("and the finding is a warning, not a note",
          any(item["kind"] == "scan-stale" and item["severity"] == "warn"
              for item in report), report)

    never = [{"machine": "core", "scanned_at": "", "sightings": [], "dismissals": []}]
    report = doctor.findings(live, never, policy_document=policy, seats=seats)
    check("a machine that has never scanned is noted",
          "machine-never-scanned" in kinds(report), report)

    piled = [{"machine": "core", "scanned_at": ago(hours=1), "dismissals": [], "sightings": [
        {"session_id": "s%d" % i, "engine": "codex", "cwd": "/w/d%d" % i,
         "repo_root": "/w/d%d" % i, "first_at": ago(days=3), "last_at": ago(days=1),
         "turns": 40, "size_bytes": 10} for i in range(doctor.CANDIDATE_BACKLOG + 2)]}]
    report = doctor.findings(live, piled, policy_document=policy, seats=seats)
    check("a candidate backlog behind the capped queue is surfaced",
          "candidate-backlog" in kinds(report), report)

    report = doctor.findings(live, machines, policy_document=policy, seats=None)
    check("an unreadable Infra is a finding, never a silent pass",
          "infra-unreadable" in kinds(report), report)

    healthy = doctor.findings(
        [dict(live[0]), {"node_id": "core:cc", "kind": "interactive",
                         "hand_ref": "hand://cc-core", "last_seen": ago(seconds=5),
                         "health": "ok", "capacity": 0, "active": 0}],
        machines, policy_document=policy, seats=seats)
    check("a fully healthy fleet produces no findings at all", healthy == [], healthy)

    print("\nactivity doctor selftest: %d passed · %d failed" % (PASSED, FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
