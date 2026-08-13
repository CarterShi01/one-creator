#!/usr/bin/env python3
"""Offline concurrency/renewal checks for the top-level Runner supervisor."""

import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "runner"))

from oc_runner.supervisor import Supervisor  # noqa: E402


checks = []


def check(name, condition, detail=""):
    checks.append(bool(condition))
    print(("✅" if condition else "❌"), name, (" — " + str(detail)) if detail else "")


class FakeMcp:
    def __init__(self):
        self.calls = []

    def call(self, tool, arguments=None):
        self.calls.append((tool, arguments or {}))
        if tool == "work_renew":
            return {"ok": True, "reason": "renewed"}
        raise AssertionError(tool)


def main():
    release = threading.Event()
    started = []
    started_lock = threading.Lock()

    def execute(_cfg, _mcp, card, project):
        with started_lock:
            started.append((project, card["id"]))
        release.wait(3)
        return {"sig": "done"}

    cfg = {"workers": {"global": 2, "per_project": 1,
                       "lease_renew_seconds": 30, "shutdown_grace_seconds": 1}}
    mcp = FakeMcp()
    sup = Supervisor(cfg, execute)
    try:
        c1 = {"id": "a", "board": "p1/wi", "run_id": 1, "_runner_id": "runner-a"}
        c2 = {"id": "b", "board": "p1/wi", "run_id": 2, "_runner_id": "runner-a"}
        c3 = {"id": "c", "board": "p2/wi", "run_id": 3, "_runner_id": "runner-a"}
        check("首个项目可提交", sup.submit(cfg, mcp, c1, "p1"))
        check("同项目达到 per_project=1 后拒绝第二张", not sup.submit(cfg, mcp, c2, "p1"))
        check("另一项目可并行提交", sup.submit(cfg, mcp, c3, "p2"))
        deadline = time.time() + 2
        while len(started) < 2 and time.time() < deadline:
            time.sleep(0.01)
        check("两个不同项目确实同时进入 worker", sorted(started) == [("p1", "a"), ("p2", "c")], started)
        check("global=2 时无剩余容量", sup.available("p3") == 0, sup.active_count())

        for active in sup._active.values():
            active.renew_at = 0
        sup.poll(mcp)
        renews = [call for call in mcp.calls if call[0] == "work_renew"]
        check("Supervisor 为所有长任务显式 work_renew", len(renews) == 2, renews)
        check("续租带回领卡时的稳定 runner_id",
              all(call[1].get("runner_id") == "runner-a" for call in renews), renews)

        release.set()
        completed = sup.drain(mcp)
        check("两个 worker 独立收敛", len(completed) == 2
              and {outcome["sig"] for _, outcome in completed} == {"done"}, completed)
        check("完成后容量全部归还", sup.active_count() == 0 and sup.available("p1") == 1)
    finally:
        release.set()
        sup.shutdown(wait=True)

    # Lease authority denial must propagate cancellation into the worker.
    cancelled = threading.Event()

    def cancellable(_cfg, _mcp, card, _project):
        while not card["_cancel_event"].is_set():
            time.sleep(0.01)
        cancelled.set()
        return {"sig": "cancelled"}

    class DenyMcp(FakeMcp):
        def call(self, tool, arguments=None):
            self.calls.append((tool, arguments or {}))
            return {"ok": False, "reason": "lease lost"}

    sup2 = Supervisor(cfg, cancellable)
    deny = DenyMcp()
    try:
        sup2.submit(cfg, deny, {"id": "lost", "board": "p/wi", "run_id": 9}, "p")
        for active in sup2._active.values():
            active.renew_at = 0
        sup2.poll(deny)
        deadline = time.time() + 2
        while not cancelled.is_set() and time.time() < deadline:
            time.sleep(0.01)
        check("续租被权威层拒绝会通知 Driver 停止", cancelled.is_set())
        sup2.drain(deny)
    finally:
        sup2.shutdown(wait=True)

    # work_alive=false is the other authoritative cancellation path.
    alive_cancelled = threading.Event()

    def alive_cancellable(_cfg, _mcp, card, _project):
        while not card["_cancel_event"].is_set():
            time.sleep(0.01)
        alive_cancelled.set()
        return {"sig": "cancelled"}

    class DeadRunMcp(FakeMcp):
        def call(self, tool, arguments=None):
            self.calls.append((tool, arguments or {}))
            if tool == "work_alive":
                return {"alive": False}
            return {"ok": True}

    sup3 = Supervisor(cfg, alive_cancellable)
    dead = DeadRunMcp()
    try:
        sup3.submit(cfg, dead, {"id": "dead", "board": "p/wi", "run_id": 10,
                                "_runner_id": "runner-a"}, "p")
        for active in sup3._active.values():
            active.alive_at = 0
        sup3.poll(dead)
        deadline = time.time() + 2
        while not alive_cancelled.is_set() and time.time() < deadline:
            time.sleep(0.01)
        check("work_alive=false 会通知 Driver 取消", alive_cancelled.is_set())
        sup3.drain(dead)
    finally:
        sup3.shutdown(wait=True)

    ok = sum(checks)
    print("\n== %d/%d checks passed ==" % (ok, len(checks)))
    return 0 if ok == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
