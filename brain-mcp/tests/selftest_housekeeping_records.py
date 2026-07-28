#!/usr/bin/env python3
"""Vendor-free test for the housekeeping -> run Records mount."""
import contextlib
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402


class FakeKB:
    def release_stale_claims(self, _conn):
        return ["reclaimed-card"]

    def recompute_ready(self, _conn):
        return ["promoted-card"]


@contextlib.contextmanager
def opened(_board=None, _db_path=None):
    yield object()


def main():
    calls = []

    def sync(**kwargs):
        calls.append(kwargs)
        return {"board": "alpha", "scanned": 2, "eligible": 1,
                "appended": 1, "deduped": 0, "skipped": 1}

    fake_runs = types.SimpleNamespace(sync=sync)
    sys.modules["kanban_tools"] = types.SimpleNamespace(
        _open=opened, _label=lambda board, _db_path: board or "alpha",
        known_boards=lambda: ["alpha", "beta"])
    sys.modules["run_outcomes"] = fake_runs
    sys.modules["hermes_native"] = types.SimpleNamespace(kb=lambda: FakeKB())

    import housekeeping as H
    import housekeeping_tick as T

    checks = []

    def check(name, condition):
        checks.append(bool(condition))
        print(("  ✓ " if condition else "  ✗ ") + name)

    result = H.sweep(board="alpha", db_path="ignored.db")
    check("原有 reclaim/promote 结果保留",
          result["reclaimed"] == ["reclaimed-card"] and result["promoted"] == ["promoted-card"])
    check("同 board/db_path 挂载 Records 同步",
          calls == [{"board": "alpha", "db_path": "ignored.db"}])
    check("同步成功显式标 ok", result["records"]["ok"] is True and result["records"]["appended"] == 1)

    fake_runs.sync = lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("records unavailable"))
    degraded = H.sweep(board="alpha", db_path="ignored.db")
    check("Records 故障不吞看板维护结果",
          degraded["reclaimed"] == ["reclaimed-card"] and degraded["promoted"] == ["promoted-card"])
    check("Records 故障显式返回而非假成功",
          degraded["records"]["ok"] is False and "records unavailable" in degraded["records"]["error"])

    swept = []
    all_boards = T.run_all(
        known_boards=lambda: ["alpha", "beta", "alpha"],
        sweep=lambda board=None: (swept.append(board), {"board": board, "records": {"ok": True}})[1],
        task_reconcile=lambda: {"ok": True, "synced": 2})
    check("无参数 tick 遍历全部已知 board 且去重",
          swept == ["alpha", "beta"] and all_boards["count"] == 2 and all_boards["ok"] is True)
    explicit = T.run_all(board="beta", known_boards=lambda: ["alpha"],
                         sweep=lambda board=None: {"board": board, "records": {"ok": True}},
                         task_reconcile=lambda: {"ok": True})
    check("显式 board 不扩成全板", explicit["count"] == 1 and explicit["boards"][0]["board"] == "beta")
    fallback = T.run_all(known_boards=lambda: [],
                         sweep=lambda board=None: {"board": board or "default", "records": {"ok": True}},
                         task_reconcile=lambda: {"ok": True})
    check("无 board 注册时回落 legacy default", fallback["boards"][0]["board"] == "default")
    degraded_tasks = T.run_all(
        known_boards=lambda: ["alpha"],
        sweep=lambda board=None: {"board": board, "records": {"ok": True}},
        task_reconcile=lambda: {"ok": False, "degraded": 1})
    check("Task reconcile 故障显式拉低 tick.ok", degraded_tasks["ok"] is False)

    passed = sum(checks)
    print(f"housekeeping records selftest: {passed} 过 · {len(checks) - passed} 败")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())