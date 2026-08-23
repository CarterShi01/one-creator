#!/usr/bin/env python3
"""Durable Runner execution/checkpoint and HITL answer selftest."""

import os
import shutil
import sys
import tempfile

_REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _REPOSITORY_ROOT)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

from runner.oc_runner import execution as E  # noqa: E402


checks = []


def check(name, condition, detail=""):
    checks.append(bool(condition))
    print(("✅" if condition else "❌"), name, (" — " + str(detail)) if detail else "")


def main():
    tmp = tempfile.mkdtemp(prefix="oc-runner-execution-")
    old = os.environ.get("OC_LEASE_DB")
    os.environ["OC_LEASE_DB"] = os.path.join(tmp, "oc.db")
    try:
        created = E.checkpoint(
            execution_id="exec_1", board="p/wi", card_id="t1", owner="u1",
            runner_id="node-1", driver="hermes-acp", executor="hermes",
            claim_run_id=10, state="running",
            external_handle={"gateway_run_id": "gw_1"}, cursor="4")
        check("创建 running checkpoint", created.get("ok"), created)
        got = E.latest("p/wi", "t1", "u1")
        check("句柄与 cursor 可完整恢复",
              got["external_handle"]["gateway_run_id"] == "gw_1" and got["cursor"] == "4", got)

        waiting = E.checkpoint(
            execution_id="exec_1", board="p/wi", card_id="t1", owner="u1",
            runner_id="node-1", driver="hermes-acp", executor="hermes",
            claim_run_id=10, state="waiting_human",
            external_handle={"gateway_run_id": "gw_1"}, cursor="5",
            pending_request_id="ap_1")
        check("进入 waiting_human 且不新增 attempt", waiting["execution"]["attempt_no"] == 1,
              waiting)
        check("人工答复按 request_id 挂到 checkpoint",
              E.resolve_pending("p/wi", "t1", "ap_1", {
                  "kind": "permission", "option_kind": "allow_once"}, owner="u1") == 1)
        answered = E.latest("p/wi", "t1", "u1")
        check("重启后可读取 durable pending answer",
              answered["pending_answer"]["option_kind"] == "allow_once", answered)

        recovered = E.checkpoint(
            execution_id="exec_1", board="p/wi", card_id="t1", owner="u1",
            runner_id="node-1", driver="hermes-acp", executor="hermes",
            claim_run_id=11, state="recovering",
            external_handle={"gateway_run_id": "gw_1"}, cursor="5",
            pending_request_id="ap_1")
        check("新 claim 复用 execution 时 attempt_no 递增",
              recovered["execution"]["attempt_no"] == 2, recovered)
        resumed = E.checkpoint(
            execution_id="exec_1", board="p/wi", card_id="t1", owner="u1",
            runner_id="node-1", driver="hermes-acp", executor="hermes",
            claim_run_id=11, state="running",
            external_handle={"gateway_run_id": "gw_1"}, cursor="6")
        check("成功恢复进入running后清掉已消费answer，重启不重复respond",
              resumed["execution"]["pending_answer"] is None
              and resumed["execution"]["pending_request_id"] is None,
              resumed)
        active = E.list_active("u1", runner_id="node-1")
        check("启动对账只列本 owner/runner 的 active execution",
              [item["execution_id"] for item in active] == ["exec_1"], active)

        denied_close = E.abandon(
            execution_id="exec_1", board="p/wi", card_id="t1", owner="u1",
            runner_id="node-1", driver="hermes-acp", executor="hermes",
            claim_run_id=999, state="lost")
        check("失去 lease 后的关闭仍按旧 claim token fencing",
              denied_close.get("error") == "execution-identity-conflict", denied_close)

        conflict = E.checkpoint(
            execution_id="exec_1", board="p/other", card_id="t1", owner="u1",
            runner_id="node-1", driver="hermes-acp", executor="hermes",
            claim_run_id=11, state="running")
        check("execution identity 不可换板复用", conflict.get("error") == "execution-identity-conflict",
              conflict)

        abandoned = E.abandon(
            execution_id="exec_1", board="p/wi", card_id="t1", owner="u1",
            runner_id="node-1", driver="hermes-acp", executor="hermes",
            claim_run_id=11, state="lost")
        check("lease 已失效后可把精确匹配的 active execution 收成 lost",
              abandoned.get("ok") and abandoned["execution"]["state"] == "lost"
              and E.list_active("u1", runner_id="node-1") == [], abandoned)

        # 后续 terminal 场景需要一个 active checkpoint，模拟同 execution 的新 claim。
        E.checkpoint(
            execution_id="exec_1", board="p/wi", card_id="t1", owner="u1",
            runner_id="node-1", driver="hermes-acp", executor="hermes",
            claim_run_id=11, state="running",
            external_handle={"gateway_run_id": "gw_1"}, cursor="8")

        terminal = E.checkpoint(
            execution_id="exec_1", board="p/wi", card_id="t1", owner="u1",
            runner_id="node-1", driver="hermes-acp", executor="hermes",
            claim_run_id=11, state="terminal",
            external_handle={"gateway_run_id": "gw_1",
                             "terminal_outcome": {"sig": "done", "result": "old"}},
            cursor="9")
        check("terminal 后退出 active reconcile 清单",
              terminal.get("ok") and E.list_active("u1", runner_id="node-1") == [], terminal)
        wrong = E.acknowledge_terminal("p/wi", "t1", "u1", "node-1", 10)
        exact = E.acknowledge_terminal("p/wi", "t1", "u1", "node-1", 11)
        acknowledged = E.latest("p/wi", "t1", "u1")
        check("Brain收卡确认只清精确run的待重交终态，保留Gateway证据",
              wrong == 0 and exact == 1
              and "terminal_outcome" not in acknowledged["external_handle"]
              and acknowledged["external_handle"].get("gateway_run_id") == "gw_1",
              acknowledged)
    finally:
        if old is None:
            os.environ.pop("OC_LEASE_DB", None)
        else:
            os.environ["OC_LEASE_DB"] = old
        shutil.rmtree(tmp, ignore_errors=True)

    ok = sum(checks)
    print("\n== %d/%d checks passed ==" % (ok, len(checks)))
    return 0 if ok == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
