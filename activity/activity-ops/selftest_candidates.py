#!/usr/bin/env python3
"""Red/green example for sightings and the candidate difference.

The cases here are the ones real data forced. Two of them were found by running
the scanner against a live machine rather than by reasoning:

  · one session legitimately spans several files (12 of 280 on one machine), so a
    repeated id must be reconciled, never rejected — rejecting made every real
    scan fail outright
  · OC's own per-card execution copies were ~90% of everything observed, so the
    ignore list is not tidiness, it is what keeps real directories from being
    crowded out of a bounded document

Offline and free: rows are literals, no disk scan and no Brain.
"""
from __future__ import annotations

import datetime as DT
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from activity import api                                            # noqa: E402

PASSED = FAILED = 0


def check(label, condition, got=None):
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print("  ✓ %s" % label)
    else:
        FAILED += 1
        print("  ✗ %s%s" % (label, "" if got is None else " — got %r" % (got,)))


def ago(days):
    return api.iso(api.now_utc() - DT.timedelta(days=days))


def sighting(**kw):
    row = {"session_id": "s", "engine": "claude-code", "cwd": "/w/a", "repo_root": "/w/a",
           "first_at": ago(2), "last_at": ago(1), "turns": 20, "size_bytes": 100}
    row.update(kw)
    return row


def main():
    policy = api.policy()

    # ── Merging what the format actually produces ────────────────────────
    # Stamps captured once: `ago()` is wall-clock, and re-deriving the same
    # "five days ago" for the assertion produces a value microseconds apart.
    old_start, old_end, new_start, new_end = ago(5), ago(4), ago(2), ago(1)
    merged = api.merge_sightings([
        sighting(session_id="dup", turns=3, first_at=old_start, last_at=old_end, cwd="/w/old"),
        sighting(session_id="dup", turns=4, first_at=new_start, last_at=new_end, cwd="/w/new"),
    ])
    check("one session reported twice becomes one row", len(merged) == 1, merged)
    check("its turns add up", merged[0]["turns"] == 7, merged[0])
    check("its window spans both files",
          merged[0]["first_at"] == old_start and merged[0]["last_at"] == new_end, merged[0])
    check("the newest file decides where it happened",
          merged[0]["cwd"] == "/w/new", merged[0])
    check("two engines with the same id stay separate",
          len(api.merge_sightings([sighting(session_id="x", engine="codex"),
                                   sighting(session_id="x", engine="claude-code")])) == 2)

    # ── The ignore list ──────────────────────────────────────────────────
    check("OC's own per-card execution copies are ignored",
          api.ignored("/home/me/.oc/workspaces/codex/exec_abc-TASK-1", policy))
    check("agent worktrees are ignored",
          api.ignored("/home/me/.claude/worktrees/wt-12", policy))
    check("a real working directory is not ignored",
          not api.ignored("/home/me/workspace/crawler", policy))

    # ── The difference ───────────────────────────────────────────────────
    machines = [{
        "machine": "box", "machine_ref": "machine://box",
        "sightings": [
            sighting(session_id="a", repo_root="/w/anchored", project="one-creator", turns=50),
            sighting(session_id="b", repo_root="/w/loose", turns=30, last_at=ago(1),
                     head_line="把这个爬虫改成异步的"),
            # Same directory, later session, no opening line of its own — the
            # candidate must still show the line it does have.
            sighting(session_id="c", repo_root="/w/loose", turns=15, last_at=ago(0)),
            sighting(session_id="d", repo_root="/w/noise", turns=2),
            sighting(session_id="e", repo_root="/w/ancient", turns=99,
                     first_at=ago(400), last_at=ago(300)),
            sighting(session_id="f", repo_root="/w/refused", turns=40),
        ],
        "dismissals": [{"repo_root": "/w/refused", "at": ago(1)}],
    }]
    found = api.candidates(machines, policy_document=policy)
    roots = [row["repo_root"] for row in found]

    check("an anchored directory is not a candidate", "/w/anchored" not in roots, roots)
    check("a dismissed directory stays out", "/w/refused" not in roots, roots)
    check("a barely-touched directory is below the bar", "/w/noise" not in roots, roots)
    check("evidence older than the window does not count", "/w/ancient" not in roots, roots)
    check("a directory with real work is a candidate", "/w/loose" in roots, roots)

    loose = next(row for row in found if row["repo_root"] == "/w/loose")
    check("its sessions are counted together", loose["sessions"] == 2, loose)
    check("its turns add up across sessions", loose["turns"] == 45, loose)
    check("a line from an older session beats showing none at all",
          loose["head_line"] == "把这个爬虫改成异步的", loose)

    # ── Project pulse: the same rows, the other way round ────────────────
    pulse = api.project_activity(machines, policy_document=policy)
    check("an anchored project reports recent real work",
          [row["project"] for row in pulse] == ["one-creator"], pulse)
    check("and only anchored ones do",
          pulse[0]["turns"] == 50 and pulse[0]["machines"] == ["box"], pulse[0])

    # ── Retention ────────────────────────────────────────────────────────
    kept = api.prune([sighting(last_at=ago(1)), sighting(last_at=ago(200))],
                     policy_document=policy)
    check("retention drops what is past the window", len(kept) == 1, kept)

    # ── The queue never grows without bound ──────────────────────────────
    many = [{"machine": "box", "sightings": [
        sighting(session_id="s%d" % i, repo_root="/w/d%d" % i, turns=30) for i in range(30)],
        "dismissals": []}]
    check("no more candidates are offered than the policy allows",
          len(api.candidates(many, policy_document=policy))
          == policy["candidates"]["max_open"])

    print("\nactivity candidates selftest: %d passed · %d failed" % (PASSED, FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
