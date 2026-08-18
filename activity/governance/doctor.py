#!/usr/bin/env python3
"""Judgement about the observation itself: is anyone still watching, and who?

The split from `activity-ops/validate.py` follows the same line every other
citizen draws — that file answers "is the declaration legal" mechanically, this
one answers questions that need a judgement call and can only be asked against
live data.

Four findings, and each one names a gap that is otherwise invisible:

  · a **declared seat that has never reported** — the machine was set up and then
    something stopped. Nothing else in the system notices: the seat still exists
    on paper, and the panorama simply shows a quiet row
  · **presence from a seat Infra never declared** — a machine joined without being
    written down. Not an error, but exactly the sort of thing that should not
    stay unnoticed
  · a **machine whose last scan is old** — its candidate list is quietly frozen,
    so "nothing new to onboard" starts meaning "nobody looked"
  · **candidates piling up** — the queue exists to be answered; a growing backlog
    means the entry point is not working as one

Reports, never fixes. Every remedy here is a human action on another machine.
"""
from __future__ import annotations

import argparse
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from activity import api                                            # noqa: E402

STALE_SCAN_DAYS = 3
CANDIDATE_BACKLOG = 10


def _declared_seats():
    """Infra's declared active seats, or None when they cannot be read.

    Loaded through brain-mcp's `_repo.infra_api()` rather than a plain
    `import infra.api`: once brain-mcp's flat paths are on `sys.path`, its own
    `adapters/infra.py` owns the top-level name `infra` and shadows the package.
    That loader exists precisely to resolve this collision, and using it keeps
    one answer to "where does Infra get read from".
    """
    try:
        import _repo
        infra_api = _repo.infra_api()
        return [{"hand_ref": "hand://%s" % row.get("name"),
                 "machine_ref": row.get("machine_ref"),
                 "title": row.get("title")}
                for row in infra_api.hands()
                if str(row.get("status") or "active") == "active"]
    except Exception:                       # noqa: BLE001 -- reported as a finding below
        return None


def findings(nodes, machines, *, now=None, policy_document=None, seats=None):
    """Compute the report from data. Pure, so it can be exercised offline."""
    now = now or api.now_utc()
    policy_document = policy_document or api.policy()
    out = []

    seen = api.presence(nodes, now=now, policy_document=policy_document)
    by_hand = {row["hand_ref"] for row in seen if row["hand_ref"]}

    if seats is None:
        out.append({"kind": "infra-unreadable", "severity": "warn",
                    "detail": "读不到 Infra 的席位声明,无法判断谁没上报过"})
        seats = []
    for seat in seats:
        if seat["hand_ref"] not in by_hand:
            out.append({
                "kind": "declared-seat-never-reported", "severity": "warn",
                "ref": seat["hand_ref"],
                "detail": "%s 声明了但从没上报过在场 —— 装了探针吗?"
                          % (seat.get("title") or seat["hand_ref"]),
            })

    declared_hands = {seat["hand_ref"] for seat in seats}
    for row in seen:
        if row["hand_ref"] and row["hand_ref"] not in declared_hands:
            out.append({
                "kind": "undeclared-seat-reporting", "severity": "info",
                "ref": row["hand_ref"],
                "detail": "%s 在上报,但 infra/core/hands.yaml 里没有它" % row["hand_ref"],
            })
        elif not row["hand_ref"]:
            out.append({
                "kind": "seat-without-hand-ref", "severity": "info",
                "ref": row["node_id"],
                "detail": "%s 上报时没带 hand_ref —— 它落不到任何一台声明过的机器上"
                          % row["node_id"],
            })

    for machine in machines or []:
        stamp = machine.get("scanned_at")
        age = None
        moment = api.parse(stamp)
        if moment is not None:
            age = (now - moment).total_seconds() / 86400.0
        if age is None:
            out.append({"kind": "machine-never-scanned", "severity": "info",
                        "ref": machine.get("machine"),
                        "detail": "%s 有行但从没扫过会话痕迹" % machine.get("machine")})
        elif age > STALE_SCAN_DAYS:
            out.append({"kind": "scan-stale", "severity": "warn",
                        "ref": machine.get("machine"),
                        "detail": "%s 上次扫描是 %d 天前 —— 它的候选清单已经冻住了"
                                  % (machine.get("machine"), int(age))})

    pending = api.candidates(machines, now=now, policy_document=policy_document)
    # `candidates()` already truncates to what a person is shown; the backlog
    # question is about everything behind that, so it is recomputed without the cap.
    uncapped = dict(policy_document)
    uncapped["candidates"] = {**(policy_document.get("candidates") or {}), "max_open": 0}
    total = len(api.candidates(machines, now=now, policy_document=uncapped))
    if total >= CANDIDATE_BACKLOG:
        out.append({"kind": "candidate-backlog", "severity": "warn", "ref": None,
                    "detail": "%d 个目录在等一个「是不是项目」的答复(界面一次只推 %d 个)"
                              % (total, len(pending))})
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--principal", default=os.environ.get("OC_MCP_PRINCIPAL", "founder"))
    args = parser.parse_args()

    brain = os.path.join(REPO, "brain-mcp")
    for path in (brain, os.path.join(brain, "kernel"),
                 os.path.join(brain, "domains", "activity")):
        if path not in sys.path:
            sys.path.insert(0, path)
    try:
        import _paths                                               # noqa: F401
        import activity_runtime
        from activity.model import AgentNode, MachineActivity
        activity_runtime.configure()
        with activity_runtime.as_principal(args.principal):
            nodes = [dict(row) for row in AgentNode.rows()]
            machines = [dict(row) for row in MachineActivity.rows()]
    except Exception as error:              # noqa: BLE001
        print("✗ 读不到观测数据:%s: %s" % (type(error).__name__, error))
        print("  (Storage 没配置时这是预期的 —— 体检需要能连到中央库)")
        return 1

    report = findings(nodes, machines, seats=_declared_seats())
    if not report:
        print("✓ 观测面无异常(%d 个席位有行 · %d 台机报过会话痕迹)"
              % (len(nodes), len(machines)))
        return 0
    for item in report:
        mark = "⚠" if item["severity"] == "warn" else "·"
        print("%s %s" % (mark, item["detail"]))
    return 1 if any(item["severity"] == "warn" for item in report) else 0


if __name__ == "__main__":
    raise SystemExit(main())
