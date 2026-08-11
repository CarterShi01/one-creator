#!/usr/bin/env python3
"""Offline selftest for the post-retirement state (ADR 0009): outbox feedback survives, and
housekeeping is deterministic reclaim+promote ONLY (no orchestration, no spawn).

Proves on a temp board:
  · outbox: report → idempotent run-scoped self-event; events_since reads it (Hermes/poller 的源).
  · housekeeping.sweep recovers the lost re-derivation: 父卡 done(非完成路径)→ promote todo→ready.
  · sweep does NOT orchestrate: a discovery event is left UNTOUCHED (no auto-staged card) —
    routing is Hermes's job now.
  · ZERO spawn: nothing self-transitions to 'running'.
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
os.environ["OC_CARD_BACKEND"] = "hermes"  # noqa: E402 — ★ 本文件测的是 **Hermes 后端本身**
# (夹具是 `db_path=` / `kb.*`),所以显式钉后端,不跟随全局默认。ADR 0110 把默认翻成 backlog
# 之后这条是它继续有效的原因 —— Hermes 仍是回滚路径,它的闸不该随默认漂而失效。
# ⚠️ 必须在 `import kanban_tools` **之前**:那个开关在 import 期求值(模块末尾的条件 import *)。
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
os.environ.setdefault("OC_HERMES_SRC", os.path.join(HERE, "..", "..", "vendor", "hermes-agent"))
import kanban_tools as K  # noqa: E402
import housekeeping as HK  # noqa: E402
from hermes_cli import kanban_db as kb  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _status(db, tid):
    with K._open(None, db) as conn:
        t = kb.get_task(conn, tid)
        return t.status if t else None


def main():
    d = tempfile.mkdtemp()
    db = os.path.join(d, "kanban.db")
    kb.connect(kb.Path(db)).close()

    # ---- outbox: report + events_since (Hermes/poller 的反馈源) ----
    base = K.create("做登录页", assignee="dev", db_path=db)["id"]
    e = K.emit_event(base, "discovery", payload={"need": "svc-Y 迁移"},
                     crosses="role", suggest_role="dba", idempotency_key="k1", db_path=db)
    e2 = K.emit_event(base, "discovery", payload={"need": "svc-Y 迁移"},
                      crosses="role", suggest_role="dba", idempotency_key="k1", db_path=db)
    check("report 投 outbox", e.get("ok") and e.get("event_id"))
    check("outbox 幂等", e2.get("dedup") is True)
    evs = K.events_since(0, db_path=db)
    check("events_since 读到 discovery(Hermes/poller 的源)",
          any(x["kind"] == "discovery" for x in evs), f"{len(evs)} events")

    # ---- housekeeping.sweep: 恢复重导(父 done 非完成路径 → promote)----
    p = K.create("父任务", assignee="dev", db_path=db)["id"]
    with K._open(None, db) as conn:
        cid = kb.create_task(conn, title="子任务", assignee="dev", parents=[p], board=None)
    check("子卡初始 = todo", _status(db, cid) == "todo")
    with K._open(None, db) as conn:  # 模拟非完成路径到 done
        with kb.write_txn(conn):
            conn.execute("UPDATE tasks SET status='done' WHERE id=?", (p,))
    sw = HK.sweep(db_path=db)
    check("sweep 恢复重导 → 子卡 promote 到 ready", _status(db, cid) == "ready", str(sw)[:60])
    check("sweep 返回 {reclaimed, promoted}", "reclaimed" in sw and "promoted" in sw)

    # ---- sweep 不编排:discovery 事件不被自动落卡(路由归 Hermes)----
    with K._open(None, db) as conn:
        before = len(kb.list_tasks(conn, limit=200))
    HK.sweep(db_path=db)
    with K._open(None, db) as conn:
        after = len(kb.list_tasks(conn, limit=200))
    check("sweep 不消费 discovery(不自动建卡;路由归 Hermes chat)", after == before,
          f"{before}→{after} tasks")

    # ---- board_digest:Hermes 每轮刷新的拉式内容(ADR 0009)----
    dg = K.board_digest(db_path=db)
    check("board_digest 给出 running/ready/blocked + text(供 Hermes 刷新)",
          all(k in dg for k in ("running", "ready", "blocked", "text", "cursor"))
          and "看板快照" in dg["text"], str(list(dg.keys())))

    # ---- zero spawn ----
    with K._open(None, db) as conn:
        running = kb.list_tasks(conn, status="running", limit=200)
    check("零 spawn:没有卡被自动起成 running", running == [])

    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp 退役后态(ADR 0009):outbox 反馈存活 + housekeeping=纯 reclaim/promote(无编排无 spawn) sound.")


if __name__ == "__main__":
    main()
