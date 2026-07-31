#!/usr/bin/env python3
"""Vendor-free selftest for Hermes run-outcome -> Records projection."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import run_outcomes as O  # noqa: E402


def main():
    checks = []

    def check(name, condition):
        checks.append(bool(condition))
        print(("  ✓ " if condition else "  ✗ ") + name)

    base = {"board": "one-creator", "run_id": 17, "card_id": 42,
            "profile": "dev", "ended_at": 1785225600,
            "summary": "PRIVATE", "error": "PRIVATE", "metadata": {"secret": True}}
    expected = {
        "completed": "completed", "reclaimed": "canceled", "crashed": "failed",
        "timed_out": "failed", "spawn_failed": "failed", "gave_up": "failed",
        "protocol_violation": "failed",
    }
    compiled = {native: O.compile_run({**base, "outcome": native}) for native in expected}
    check("原生终态映射到 Records 三态",
          {native: record["outcome"] for native, record in compiled.items()} == expected)
    first = compiled["completed"]
    check("receipt id 稳定关联 board/run", first["receipt_id"] == "run:one-creator:17")
    check("证据精确回链 card/run",
          first["evidence_refs"] == ["kanban://one-creator/42#run-17"])
    check("时间转 UTC ISO", first["timestamp"].endswith("Z"))
    check("正文/error/metadata 不进入回执", not ({"summary", "error", "metadata"} & set(first)))
    check("blocked/open/未知 outcome 不伪装终态",
          all(O.compile_run({**base, **variant}) is None for variant in (
              {"outcome": "blocked"}, {"outcome": None, "ended_at": None},
              {"outcome": "future-new-outcome"})))
    check("非法 ref 形状整条跳过", O.compile_run({**base, "board": "bad/board", "outcome": "completed"}) is None)
    fallback = O.compile_run({**base, "profile": "bad actor with spaces", "outcome": "completed"})
    check("非法 actor 降为 hermes", fallback["actor"] == "hermes")
    linked_workitem = O.compile_run({
        **base, "outcome": "completed", "created_by": "oc-workitem:wi_opaque"})
    check("WorkItem root Run 回链所属业务对象",
          linked_workitem["target_refs"]
          == ["workitem://one-creator/wi_opaque", "project://one-creator"])

    source = [{**base, "outcome": "completed"}, {**base, "run_id": 18, "outcome": "blocked"}]
    stored = {}

    def read_runs(**_kwargs):
        return {"board": "one-creator", "runs": source}

    def append(**record):
        old = stored.get(record["receipt_id"])
        stored[record["receipt_id"]] = record
        return {"ok": True, "deduped": old == record, "record": record,
                "ref": f"records://{record['receipt_id']}"}

    first_sync = O.sync(read_runs=read_runs, append=append)
    second_sync = O.sync(read_runs=read_runs, append=append)
    check("同步只写 eligible attempt",
          first_sync == {"board": "one-creator", "scanned": 2, "eligible": 1,
                         "appended": 1, "deduped": 0, "skipped": 1})
    check("重复同步由稳定 receipt id 幂等去重",
          second_sync["deduped"] == 1 and len(stored) == 1)

    passed = sum(checks)
    print(f"run outcomes selftest: {passed} 过 · {len(checks) - passed} 败")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())