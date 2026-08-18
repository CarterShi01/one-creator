#!/usr/bin/env python3
"""Red/green example for presence: staleness, kind isolation, and the invariants.

Offline and free: an in-memory row implementation stands in for the database, so
this file asserts the *domain's* rules rather than SQLite's behaviour. The store
implementation is exercised separately by `selftest_store.py`, which is the only
one that needs a real file.

The negative cases are the point of this file. Each one has a specific failure it
prevents:

  · a stale row read as "offline" would justify acting on a seat we simply have
    not heard from
  · an interactive seat with capacity would let unattended dispatch land on a
    session a person is sitting in
  · a Runner reporting a current project would create a second answer to "what
    is it working on", contradicting the lease
"""
from __future__ import annotations

import datetime as DT
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from activity import api                                            # noqa: E402
from activity.manager import ActivityManager, configure_ports       # noqa: E402
from activity.model import AgentNode, MachineActivity               # noqa: E402
from domain import InvariantError                                   # noqa: E402

PASSED = FAILED = 0


def check(label, condition, got=None):
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print("  ✓ %s" % label)
    else:
        FAILED += 1
        print("  ✗ %s%s" % (label, "" if got is None else " — got %r" % (got,)))


class MemoryRows:
    """The InjectedStore contract, in a dict. Last writer wins, as in production."""

    def __init__(self, key):
        self.key = key
        self.label = "memory://%s" % key
        self.data = {}

    def rows(self):
        return [dict(value, **{self.key: name}) for name, value in sorted(self.data.items())]

    def get_row(self, name):
        row = self.data.get(name)
        return dict(row, **{self.key: name}) if row is not None else None

    def put_row(self, name, entry, expected=None):
        del expected
        created = name not in self.data
        if entry is None:
            self.data.pop(name, None)
            return False
        row = dict(entry)
        row.pop(self.key, None)
        self.data[name] = row
        return created


def stamp(seconds_ago):
    return api.iso(api.now_utc() - DT.timedelta(seconds=seconds_ago))


def main():
    clock = {"now": api.iso()}
    configure_ports(node_store=MemoryRows("node_id"),
                    machine_store=MemoryRows("machine"),
                    clock=lambda: clock["now"],
                    seats=lambda: [
                        {"hand_ref": "hand://cc-core", "machine_ref": "machine://core-host",
                         "engine": "claude-code", "title": "Claude Code on Core Host"},
                        {"hand_ref": "hand://codex-windows-dev",
                         "machine_ref": "machine://windows-dev", "engine": "codex",
                         "title": "Codex on Windows"},
                    ],
                    work=lambda: [{"node_id": "core-host:runner", "card_ref": "card://x/1",
                                   "project": "one-creator", "role": "dev"}],
                    roles=lambda role: ["codex-core"] if role == "dev" else [])
    manager = ActivityManager()
    policy = api.policy()

    # ── Writes ───────────────────────────────────────────────────────────
    manager.invoke("activity_beat", "core-host:runner", kind="runner", driver="codex",
                   executor="codex-exec", hand_ref="hand://codex-core",
                   machine_ref="machine://core-host", projects=["one-creator"],
                   capacity=2, active=1, health="ok")
    manager.invoke("activity_beat", "windows-dev:claude-code:s1", kind="interactive",
                   hand_ref="hand://codex-windows-dev",
                   machine_ref="machine://windows-dev", project="monge-ai", capacity=0)
    rows = [row for row in AgentNode.rows()]
    check("two seats reported", len(rows) == 2, len(rows))
    check("server stamps last_seen", all(row.get("last_seen") for row in rows))

    # ── Freshness ────────────────────────────────────────────────────────
    fresh = api.presence(rows, policy_document=policy)
    check("a just-written row is fresh", all(row["freshness"] == api.FRESH for row in fresh))

    aged = [dict(rows[0], last_seen=stamp(120)), dict(rows[1], last_seen=stamp(120))]
    projected = {row["node_id"]: row for row in api.presence(aged, policy_document=policy)}
    check("a runner is stale after 90s",
          projected["core-host:runner"]["freshness"] == api.STALE)
    check("an interactive seat is still fresh at 120s (300s threshold)",
          projected["windows-dev:claude-code:s1"]["freshness"] == api.FRESH)
    check("stale never reports as known",
          projected["core-host:runner"]["known"] is False)
    check("stale is not called offline",
          "offline" not in str(projected["core-host:runner"]).lower())

    unparseable = api.presence([dict(rows[0], last_seen="not-a-date")],
                               policy_document=policy)
    check("an unreadable clock is unknown, not fresh",
          unparseable[0]["freshness"] == api.UNKNOWN and not unparseable[0]["known"])

    # ── Schedulability ───────────────────────────────────────────────────
    schedulable = api.schedulable(rows, policy_document=policy)
    check("only the runner is schedulable",
          [row["node_id"] for row in schedulable] == ["core-host:runner"], schedulable)
    check("a full runner is not schedulable",
          api.schedulable([dict(rows[0], capacity=1, active=1)],
                          policy_document=policy) == [])
    check("a stale runner is not schedulable",
          api.schedulable([dict(rows[0], last_seen=stamp(600))],
                          policy_document=policy) == [])
    check("an unhealthy runner is not schedulable",
          api.schedulable([dict(rows[0], health="blocked")], policy_document=policy) == [])

    # ── Invariants ───────────────────────────────────────────────────────
    try:
        manager.invoke("activity_beat", "windows-dev:claude-code:s2", kind="interactive",
                       capacity=4)
        check("an interactive seat cannot claim capacity", False)
    except InvariantError:
        check("an interactive seat cannot claim capacity", True)

    try:
        manager.invoke("activity_beat", "core-host:runner2", kind="runner",
                       project="one-creator")
        check("a runner cannot claim a current project", False)
    except InvariantError:
        check("a runner cannot claim a current project", True)

    # ── Panorama ─────────────────────────────────────────────────────────
    view = manager.invoke("activity_query", view="panorama")
    seats = {row["hand_ref"]: row for row in view["seats"]}
    check("a declared seat with no presence still appears",
          seats["hand://cc-core"]["freshness"] == api.UNKNOWN, seats.get("hand://cc-core"))
    check("presence from an undeclared seat is reported, not dropped",
          any(row["undeclared"] for row in view["seats"]))
    check("current work is attached to its node",
          any(row["doing"] for row in view["seats"]))
    check("role placement is joined in",
          any(item.get("placements") for row in view["seats"] for item in row["doing"]))

    overview = manager.invoke("activity_query")
    check("the overview counts only rows that persisted",
          overview["seats"]["total"] == 2, overview["seats"])
    check("a rejected beat leaves no row behind",
          {row["node_id"] for row in AgentNode.rows()}
          == {"core-host:runner", "windows-dev:claude-code:s1"})
    check("no machine has reported yet", MachineActivity.rows() == [])
    print("\nactivity presence selftest: %d passed · %d failed" % (PASSED, FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
