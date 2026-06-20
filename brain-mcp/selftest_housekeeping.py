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
sys.path.insert(0, HERE)
os.environ.setdefault("OC_HERMES_SRC", os.path.join(HERE, "..", "vendor", "hermes-agent"))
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

    # ---- Sprint 1.A:sweep_runaway_cards(远程手 runaway 兜底)----
    # 造一张远程手卡:running + max_runtime_seconds 已设但小 + worker_pid IS NULL + started_at 远古
    rcid = K.create("远程手跑飞", assignee="dev", db_path=db)["id"]
    with K._open(None, db) as conn:
        # claim 转 ready→running(原生 ready→running);Run 行由 claim 内部建
        # 先把 todo 提到 ready(无父卡时通过 recompute_ready)
        kb.recompute_ready(conn)
        t = kb.claim_task(conn, rcid)
    check("远程手卡已 claim 成 running", t is not None and t.status == "running")
    with K._open(None, db) as conn:
        with kb.write_txn(conn):
            # 强制设 max_runtime_seconds=1 + started_at 倒回 1h 前 + 清 worker_pid 模拟远程
            conn.execute("UPDATE tasks SET max_runtime_seconds=1, worker_pid=NULL, "
                         "started_at=strftime('%s','now')-3600 WHERE id=?", (rcid,))
            conn.execute("UPDATE task_runs SET started_at=strftime('%s','now')-3600 "
                         "WHERE task_id=?", (rcid,))
    # notify=False 测试时不真发飞书
    rw = HK.sweep_runaway_cards(db_path=db, notify=False)
    check("sweep_runaway 扫到 1 张超时", rw["scanned"] >= 1, str({k: v for k, v in rw.items() if k != 'blocked_cards'})[:120])
    check("sweep_runaway block 远程超时卡", rw["blocked"] == 1)
    check("sweep_runaway 出 blocked(reason=runaway_timeout)outbox 事件",
          any(x["kind"] == "blocked" and (x.get("payload") or {}).get("reason") == "runaway_timeout"
              for x in K.events_since(0, db_path=db)),
          f"{len([x for x in K.events_since(0, db_path=db) if x['kind']=='blocked'])} blocked events total")
    check("远程手卡已转 blocked", _status(db, rcid) == "blocked")

    # ---- 本机 worker_pid 卡 sweep_runaway 不动(归 Hermes enforce_max_runtime)----
    lcid = K.create("本机 worker", assignee="dev", db_path=db)["id"]
    with K._open(None, db) as conn:
        kb.recompute_ready(conn)
        tl = kb.claim_task(conn, lcid)
    check("本机 worker 卡已 claim 成 running", tl is not None and tl.status == "running")
    with K._open(None, db) as conn:
        with kb.write_txn(conn):
            conn.execute("UPDATE tasks SET max_runtime_seconds=1, worker_pid=99999, "
                         "started_at=strftime('%s','now')-3600 WHERE id=?", (lcid,))
            conn.execute("UPDATE task_runs SET started_at=strftime('%s','now')-3600 "
                         "WHERE task_id=?", (lcid,))
    rw2 = HK.sweep_runaway_cards(db_path=db, notify=False)
    check("sweep_runaway 不碰本机 worker_pid 卡(归 Hermes)", _status(db, lcid) == "running",
          f"local card 状态={_status(db, lcid)}, blocked={rw2['blocked']}")

    # ---- sweep(整套)集成 runaway 字段 ----
    sw2 = HK.sweep(db_path=db)
    check("sweep 返回含 runaway_* 字段",
          all(k in sw2 for k in ("runaway_blocked", "runaway_notified", "runaway_errors")))

    # ---- zero spawn(再校,确保 runaway sweep 不破不变量)----
    with K._open(None, db) as conn:
        running = kb.list_tasks(conn, status="running", limit=200)
    check("runaway 已 block(不再 running) + 本机卡未被 runaway sweep 误伤",
          all(t.id != rcid for t in running)  # rcid 应在 blocked,lcid 仍 running 是本机由 Hermes 管的
          and any(t.id == lcid for t in running),
          f"running 卡 {len(running)} 张")

    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp 退役后态(ADR 0009):outbox 反馈存活 + housekeeping=纯 reclaim/promote(无编排无 spawn) sound.")


if __name__ == "__main__":
    main()
