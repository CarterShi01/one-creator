#!/usr/bin/env python3
"""Red/green example for the Activity row store against a real SQLite file.

Separate from `selftest_presence.py` because it asserts something different: not
what the domain believes, but that the repository honours the contract the domain
was written against. Three properties matter, and all three are the *opposite* of
what the declaration tables do:

  · repeated writes succeed without a revision — a beat is not a CAS write
  · owner scoping holds on both read and write — the day a second principal
    exists, a missing predicate here is a cross-tenant read
  · a list-valued field survives the round trip through `doc` intact

Free and offline: it pins `OC_OBJECT_DB_PATH` at a temporary file, so nothing
touches the real object database.
"""
from __future__ import annotations

import os
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_TEMP = tempfile.mkdtemp(prefix="oc-activity-store-")
os.environ["OC_OBJECT_DB_PATH"] = os.path.join(_TEMP, "oc.db")

for path in (REPO, os.path.join(REPO, "brain-mcp"), os.path.join(REPO, "brain-mcp", "kernel")):
    if path not in sys.path:
        sys.path.insert(0, path)

from activity import api                                            # noqa: E402
from activity.manager import ActivityManager, configure_ports       # noqa: E402
from activity.model import AgentNode, MachineActivity               # noqa: E402
from activity_rows import ActivityRows                              # noqa: E402

PASSED = FAILED = 0


def check(label, condition, got=None):
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print("  ✓ %s" % label)
    else:
        FAILED += 1
        print("  ✗ %s%s" % (label, "" if got is None else " — got %r" % (got,)))


def main():
    founder = ActivityRows("agent_node", owner_ref="founder")
    other = ActivityRows("agent_node", owner_ref="partner")
    machines = ActivityRows("machine_activity", owner_ref="founder")
    configure_ports(node_store=founder, machine_store=machines,
                    clock=api.iso, seats=lambda: [], work=lambda: [],
                    roles=lambda role: [])
    manager = ActivityManager()

    manager.invoke("activity_beat", "core-host:runner", kind="runner",
                   machine_ref="machine://core-host", projects=["one-creator", "monge-ai"],
                   capacity=2, active=0, health="ok")
    check("the first beat inserts", len(founder.rows()) == 1, founder.rows())

    for _ in range(3):
        manager.invoke("activity_beat", "core-host:runner", kind="runner",
                       capacity=2, active=1, health="ok")
    rows = founder.rows()
    check("repeated beats never conflict and never duplicate", len(rows) == 1, len(rows))
    check("the newest beat wins", rows[0]["active"] == 1, rows[0])
    # Normalized, not merely stored: the beat sorts and dedupes its project list,
    # so two seats reporting the same set produce the same row regardless of the
    # order their config happened to be written in.
    check("a list field survives the round trip, normalized",
          rows[0]["projects"] == ["monge-ai", "one-creator"], rows[0].get("projects"))
    check("an untouched field keeps its value",
          rows[0]["machine_ref"] == "machine://core-host", rows[0])

    check("another principal sees nothing", other.rows() == [], other.rows())
    check("another principal cannot read the row by key",
          other.get_row("core-host:runner") is None)

    # Sightings: the wholesale replacement contract.
    manager.invoke("activity_scan", "core-host", machine_ref="machine://core-host",
                   sightings=[
                       {"session_id": "s1", "engine": "claude-code", "cwd": "/w/a",
                        "repo_root": "/w/a", "first_at": api.iso(), "last_at": api.iso(),
                        "turns": 12, "size_bytes": 100},
                       {"session_id": "s2", "engine": "codex", "cwd": "/w/b",
                        "repo_root": "/w/b", "first_at": api.iso(), "last_at": api.iso(),
                        "turns": 3, "size_bytes": 50},
                   ])
    stored = MachineActivity.get("core-host")
    check("a scan stores every sighting", len(stored.sightings) == 2, stored.sightings)

    manager.invoke("activity_scan", "core-host", machine_ref="machine://core-host",
                   sightings=[{"session_id": "s1", "engine": "claude-code", "cwd": "/w/a",
                               "repo_root": "/w/a", "first_at": api.iso(),
                               "last_at": api.iso(), "turns": 20, "size_bytes": 120}])
    stored = MachineActivity.get("core-host")
    check("a later scan replaces the inventory rather than merging",
          [row["session_id"] for row in stored.sightings] == ["s1"], stored.sightings)
    check("a replaced sighting carries the newer counts",
          stored.sightings[0]["turns"] == 20)

    # Dismissals: a person's ledger, untouched by the machine's scans.
    manager.invoke("activity_dismiss", "core-host",
                   [{"repo_root": "/w/b", "reason": "scratch"}])
    manager.invoke("activity_dismiss", "core-host",
                   [{"repo_root": "/w/b", "reason": "again"}])
    stored = MachineActivity.get("core-host")
    check("dismissals dedupe by directory", len(stored.dismissals) == 1, stored.dismissals)
    check("the server stamps the dismissal clock", bool(stored.dismissals[0].get("at")))

    manager.invoke("activity_scan", "core-host", machine_ref="machine://core-host",
                   sightings=[{"session_id": "s3", "engine": "codex", "cwd": "/w/c",
                               "repo_root": "/w/c", "first_at": api.iso(),
                               "last_at": api.iso(), "turns": 1, "size_bytes": 10}])
    stored = MachineActivity.get("core-host")
    check("a machine's scan never erases a person's dismissals",
          len(stored.dismissals) == 1, stored.dismissals)

    print("\nactivity store selftest: %d passed · %d failed" % (PASSED, FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
