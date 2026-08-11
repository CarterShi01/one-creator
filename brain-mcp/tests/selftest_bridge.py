#!/usr/bin/env python3
"""Offline unit tests for the bridge worker state machine (ADR bridge) — the critical/convoluted
logic that holds a card's NATIVE run open for an async external hand. Tests `bridge.tick` directly
(wall-clock-pure) against a temp board, exercising every branch + the native reclaim semantics it
relies on (heartbeat liveness, run-ownership, cancel race, run-scoped signals).
"""
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
os.environ["OC_CARD_BACKEND"] = "hermes"  # noqa: E402 — ★ 本文件测的是 **Hermes 后端本身**
# (夹具是 `db_path=` / `kb.*`),所以显式钉后端,不跟随全局默认。ADR 0110 把默认翻成 backlog
# 之后这条是它继续有效的原因 —— Hermes 仍是回滚路径,它的闸不该随默认漂而失效。
# ⚠️ 必须在 `import kanban_tools` **之前**:那个开关在 import 期求值(模块末尾的条件 import *)。
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
os.environ.setdefault("OC_HERMES_SRC", os.path.join(HERE, "..", "..", "vendor", "hermes-agent"))
import bridge  # noqa: E402
import kanban_tools as K  # noqa: E402
from hermes_cli import kanban_db as kb  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _running_card(db, title="外包给手的活"):
    """Create → ready → claim, return (card_id, run_id) in status=running."""
    cid = kb.create_task(kb.connect(kb.Path(db)), title=title,
                         assignee="dev", skills=[bridge.BRIDGE_SKILL])  # noqa: F841
    cl = K.claim(cid, db_path=db)
    return cid, cl["run_id"]


def _status(db, cid):
    with K._open(None, db) as conn:
        t = kb.get_task(conn, cid)
        return t.status if t else None


def _hb(db, cid):
    with K._open(None, db) as conn:
        t = kb.get_task(conn, cid)
        return getattr(t, "last_heartbeat_at", None)


def main():
    d = tempfile.mkdtemp()
    db = os.path.join(d, "kanban.db")
    kb.connect(kb.Path(db)).close()

    # ---- 1) waiting: no signal → continue, AND heartbeat was sent (stays alive) ----
    c1, r1 = _running_card(db)
    check("claim → running + run_id", _status(db, c1) == "running" and isinstance(r1, int))
    a, _ = bridge.tick(c1, r1, db_path=db)
    check("无信号 → ('continue')", a == "continue")
    check("tick 发了心跳(last_heartbeat_at 被刷)", _hb(db, c1) is not None, str(_hb(db, c1)))

    # ---- 2) done signal → native complete, card done ----
    K.signal(c1, r1, "done", result="PR #7", db_path=db)
    a, detail = bridge.tick(c1, r1, db_path=db)
    check("done 信号 → ('completed', result) + 卡 done",
          a == "completed" and detail == "PR #7" and _status(db, c1) == "done", f"{a}/{detail}")

    # ---- 3) cancel (archive) → run superseded → ('cancelled'), 卡仍 archived 未被完成 ----
    c2, r2 = _running_card(db)
    K.cancel(c2, db_path=db)   # native archive: 关 run + (实机会 SIGKILL 这个进程)
    a, _ = bridge.tick(c2, r2, db_path=db)
    check("archive 后 tick → ('cancelled')(heartbeat_worker 拒)", a == "cancelled", a)
    check("被 cancel 的卡仍 archived,未被 bridge 误完成", _status(db, c2) == "archived")

    # ---- 4) blocked signal → native block ----
    c3, r3 = _running_card(db)
    K.signal(c3, r3, "blocked", reason="缺凭证", db_path=db)
    a, _ = bridge.tick(c3, r3, db_path=db)
    check("blocked 信号 → ('blocked') + 卡 blocked", a == "blocked" and _status(db, c3) == "blocked", a)

    # ---- 5) failed signal → block for review ----
    c4, r4 = _running_card(db)
    K.signal(c4, r4, "failed", reason="构建炸了", db_path=db)
    a, _ = bridge.tick(c4, r4, db_path=db)
    check("failed 信号 → ('blocked' 交回审查) + 卡 blocked", a == "blocked" and _status(db, c4) == "blocked", a)

    # ---- 6) run-scoped: 旧 run 的信号不被新 run 的 bridge 吃 ----
    c5, r5 = _running_card(db)
    K.signal(c5, r5 + 999, "done", result="别的 run 的", db_path=db)   # 信号挂在别的 run 上
    a, _ = bridge.tick(c5, r5, db_path=db)
    check("旧 run 的 done 信号不被吃 → 仍 ('continue')", a == "continue" and _status(db, c5) == "running", a)

    # ---- 7) run-ownership: current_run_id 被换(模拟 reclaim+respawn)→ ('cancelled') ----
    c6, r6 = _running_card(db)
    with K._open(None, db) as conn:
        with kb.write_txn(conn):
            conn.execute("UPDATE tasks SET current_run_id = ? WHERE id = ?", (r6 + 1, c6))
    a, _ = bridge.tick(c6, r6, db_path=db)
    check("current_run_id 被换 → ('cancelled')(run 易主)", a == "cancelled", a)

    # ---- 7b) C1 修复:block 也带 run-id 守卫(过期 run 的 block 被拒,绝不串到别的 run)----
    c6b, r6b = _running_card(db)
    res = K.block(c6b, "过期 block", expected_run_id=r6b + 999, db_path=db)
    check("block(过期 run_id) 被 run-id 守卫拒(stale)", res.get("stale") is True and not res.get("ok"), str(res)[:60])
    check("被拒的 block 没改卡(仍 running,没串到别的 run)", _status(db, c6b) == "running")

    # ---- 8) should_bridge / spawn 注入判定 ----
    with K._open(None, db) as conn:
        t = kb.get_task(conn, c1)
    check("should_bridge(带 external-bridge skill 的卡)=True", bridge.should_bridge(t) is True)

    class _Plain:
        skills = ["coding"]
    check("should_bridge(普通卡)=False", bridge.should_bridge(_Plain()) is False)

    # ---- 9) make_spawn_fn 分流:普通卡走原生、external 卡走 bridge ----
    calls = {"native": 0, "bridge": 0}

    def fake_default(task, workspace, *, board=None):
        calls["native"] += 1
        return 111

    orig_spawn_bridge = bridge.spawn_bridge
    bridge.spawn_bridge = lambda task, board=None: calls.__setitem__("bridge", calls["bridge"] + 1) or 222
    try:
        sf = bridge.make_spawn_fn(fake_default)
        pid_native = sf(_Plain(), "/ws", board=None)
        pid_bridge = sf(t, "/ws", board=None)
    finally:
        bridge.spawn_bridge = orig_spawn_bridge
    check("make_spawn_fn:普通卡→原生 spawn", pid_native == 111 and calls["native"] == 1)
    check("make_spawn_fn:external 卡→bridge spawn", pid_bridge == 222 and calls["bridge"] == 1)

    # ---- 10) handoff/pickup: awaiting_hand 列出 running 的 external-bridge 卡 + run_id ----
    c8, r8 = _running_card(db, title="待外部手取")
    aw = K.awaiting_hand(db_path=db)
    mine = [x for x in aw["awaiting"] if x["id"] == c8]
    check("awaiting_hand 列出 running 的 bridge 卡 + run_id",
          len(mine) == 1 and mine[0]["run_id"] == r8, str(aw)[:80])
    # 编排者(hand=none,如 cto)的 running 卡不在取活面(它不是外部手角色,无 skill)
    with K._open(None, db) as conn:
        cp = kb.create_task(conn, title="编排卡", assignee="cto")  # cto: hand=none
    K.claim(cp, db_path=db)
    check("hand=none(cto)的 running 卡不在 awaiting_hand",
          cp not in [x["id"] for x in K.awaiting_hand(db_path=db)["awaiting"]])

    # ---- 11) Cockpit Runs 读面:仍读原生 card/run/event/task_links,不建第二套状态 ----
    with K._open(None, db) as conn:
        parent = kb.create_task(conn, title="Runs 父卡", assignee="dev")
    parent_run = K.claim(parent, db_path=db)["run_id"]
    K.complete(parent, "父卡完成", expected_run_id=parent_run, db_path=db)
    with K._open(None, db) as conn:
        child = kb.create_task(conn, title="Runs 外部子卡", assignee="dev",
                               parents=[parent], skills=[bridge.BRIDGE_SKILL])
        ready = kb.create_task(conn, title="Runs 待调度", assignee="cto")
    child_run = K.claim(child, db_path=db)["run_id"]
    K.emit_event(child, "status", payload={"secret": "private"}, run_id=child_run, db_path=db)
    blocked, blocked_run = _running_card(db, title="Runs 等人")
    K.block(blocked, "缺输入", expected_run_id=blocked_run, db_path=db)

    projected = {x["card_id"]: x for x in K.active_runs(db_path=db)["runs"]}
    check("active_runs 直接投原生整数 run_id + task_links 依赖",
          projected[child]["run_id"] == child_run
          and isinstance(child_run, int)
          and projected[child]["depends_on"] == [parent], str(projected.get(child)))
    check("active_runs 最近事件只带 id/kind/time 元数据",
          projected[child]["last_event"]["kind"] == "status"
          and set(projected[child]["last_event"]) == {"id", "kind", "created_at"})
    check("active_runs holder 由结构事实确定(external/system/human)",
          projected[child]["holder"] == "external"
          and projected[ready]["holder"] == "system"
          and projected[blocked]["holder"] == "human")

    # ---- 12) max-wait 兜底:等超 N 天无信号 → 自动 block 交回 review(假时钟,不真睡)----
    c9, r9 = _running_card(db, title="被遗忘的外包")
    clk = iter([1000.0, 1000.0 + 10 ** 9])   # start,然后一跳远超 max_wait
    action, detail = bridge.run(c9, r9, db_path=db, interval=0, max_wait_seconds=7 * 86400,
                                _clock=lambda: next(clk), _sleep=lambda *_: None)
    check("max-wait 超时 → ('blocked') + 卡 blocked", action == "blocked" and _status(db, c9) == "blocked",
          f"{action}/{detail}")
    # 未超时 + 有 done 信号 → 正常完成(兜底不误伤)
    c10, r10 = _running_card(db, title="正常完成的外包")
    K.signal(c10, r10, "done", result="PR #99", db_path=db)
    clk2 = iter([1000.0, 1000.5])            # 几乎没过时间
    action2, _ = bridge.run(c10, r10, db_path=db, interval=0, max_wait_seconds=7 * 86400,
                            _clock=lambda: next(clk2), _sleep=lambda *_: None)
    check("未超时 + done 信号 → ('completed')(兜底不误伤)",
          action2 == "completed" and _status(db, c10) == "done", action2)

    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp bridge worker:tick 状态机(等待/完成/cancel/blocked/failed/run-scoped/"
          "run-ownership)+ spawn 分流 sound — 全程原生语义。")


if __name__ == "__main__":
    main()
