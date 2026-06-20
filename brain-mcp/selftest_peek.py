#!/usr/bin/env python3
"""Sprint 3.S1 selftest — work_peek (sibling-peek) 端到端,命题 1 之一。

验:
  · sibling 推导(共享 parent 的卡,不含自己)
  · curated public 通道:kinds 白名单(status/done/discovery/blocked)
  · payload 字段白名单(by/crosses/suggest_role/need/sig;无 result/reason)
  · 无 sibling(top-level)→ events=[]
  · since_id 增量游标
  · 守 ADR 0011:不暴露全板/不写状态

Run:  OC_HERMES_SRC=$(pwd)/vendor/hermes-agent python3 brain-mcp/selftest_peek.py
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("OC_HERMES_SRC", os.path.join(HERE, "..", "vendor", "hermes-agent"))
import kanban_tools as K  # noqa: E402
from hermes_cli import kanban_db as kb  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    d = tempfile.mkdtemp()
    db = os.path.join(d, "kanban.db")
    kb.connect(kb.Path(db)).close()

    # ── 0. 拓扑:root → (a, b, c) fan-out;a/b/c 互为 sibling;另一棵 root2 → x(隔离对照)
    root = K.create("S1 父根", assignee="pm", db_path=db)["id"]
    a = K.create("S1 兄 a", assignee="market-researcher", db_path=db)["id"]
    b = K.create("S1 兄 b", assignee="researcher", db_path=db)["id"]
    c = K.create("S1 弟 c", assignee="content-writer", db_path=db)["id"]
    with K._open(None, db) as conn:
        kb.link_tasks(conn, root, a)
        kb.link_tasks(conn, root, b)
        kb.link_tasks(conn, root, c)
    root2 = K.create("S1 隔离父", assignee="pm", db_path=db)["id"]
    x = K.create("S1 隔离 x", assignee="dev", db_path=db)["id"]
    with K._open(None, db) as conn:
        kb.link_tasks(conn, root2, x)

    # ── 1. sibling 推导:a 应见 (b, c),不含自己,不含隔离树的 x
    r_init = K.peek_siblings(a, db_path=db)
    check("sibling 推导:a 见 (b, c) 不含自己", set(r_init["siblings"]) == {b, c})
    check("sibling 不跨树(不含 root2 的 x)", x not in r_init["siblings"])
    check("初始无事件 events=[]", r_init["events"] == [])

    # ── 2. b 发 discovery + status,c 发 done,a 都该 peek 到
    K.emit_event(b, "discovery", payload={"need": "蒙文敏感词查证"},
                 by="researcher", crosses="role", suggest_role="content-writer",
                 idempotency_key="kb1", db_path=db)
    K.emit_event(b, "status", payload={"by": "researcher"}, db_path=db)
    K.emit_event(c, "done", payload={"by": "content-writer"}, db_path=db)

    r1 = K.peek_siblings(a, db_path=db, limit=10)
    kinds_seen = {e["kind"] for e in r1["events"]}
    cards_seen = {e["card"] for e in r1["events"]}
    check("peek 看到 sibling discovery", "discovery" in kinds_seen)
    check("peek 看到 sibling done", "done" in kinds_seen)
    check("peek 看到 sibling status", "status" in kinds_seen)
    check("peek 事件来自 b/c 两手足(不见自己 a)",
          cards_seen <= {b, c} and cards_seen, str(cards_seen))

    # ── 3. payload 字段白名单:由 emit_event 实际写的 payload 提取看
    discov = next(e for e in r1["events"] if e["kind"] == "discovery")
    pl = discov["payload"]
    check("discovery payload 含 crosses(白名单)", pl.get("crosses") == "role")
    check("discovery payload 含 suggest_role(白名单)", pl.get("suggest_role") == "content-writer")
    check("discovery payload 含 need(白名单)", pl.get("need") == "蒙文敏感词查证")
    # idempotency_key 不在白名单,应被过滤
    check("payload 过滤 idempotency_key(非白名单)", "idempotency_key" not in pl)

    # ── 4. fail/gate/signal/blocked-fail 不暴露(kinds 黑名单)
    K.emit_event(b, "fail", payload={"by": "researcher"}, db_path=db)
    K.emit_event(b, "gate", payload={"by": "researcher"}, db_path=db)
    r2 = K.peek_siblings(a, db_path=db, limit=20)
    kinds2 = {e["kind"] for e in r2["events"]}
    check("kind=fail 不暴露(黑名单)", "fail" not in kinds2)
    check("kind=gate 不暴露(黑名单)", "gate" not in kinds2)
    check("kind=signal 不暴露(黑名单)",
          "signal" not in kinds2,
          "signal 是 bridge 私通道,不应在 public peek")

    # ── 5. result/reason 字段过滤:emit blocked 带 reason/result(emit_event 接受任意 payload)
    K.emit_event(b, "blocked",
                 payload={"by": "researcher", "reason": "secret-trace",
                          "result": "private-conclusion"},
                 db_path=db)
    r3 = K.peek_siblings(a, db_path=db, limit=30)
    blocked_ev = next((e for e in r3["events"] if e["kind"] == "blocked"), None)
    check("blocked 事件已暴露(在白名单 kind)", blocked_ev is not None)
    if blocked_ev:
        check("blocked.payload 过滤 reason(防 trace 泄露)",
              "reason" not in blocked_ev["payload"])
        check("blocked.payload 过滤 result(防 trace 泄露)",
              "result" not in blocked_ev["payload"])
        check("blocked.payload 保留 by(白名单)",
              blocked_ev["payload"].get("by") == "researcher")

    # ── 6. since_id 增量游标
    if r3["events"]:
        last_id = r3["events"][-1]["id"]
        r_inc = K.peek_siblings(a, db_path=db, since_id=last_id)
        check("since_id 增量:已读不再返回",
              all(e["id"] > last_id for e in r_inc["events"]))

    # ── 7. top-level root 无 sibling → events=[]
    r_top = K.peek_siblings(root, db_path=db)
    check("top-level root 无 sibling → events 空",
          r_top["events"] == [] and r_top["siblings"] == [])

    # ── 8. 不写 board:peek 前后看板状态/事件计数完全一致
    with K._open(None, db) as conn:
        before_evs = conn.execute("SELECT COUNT(*) c FROM task_events").fetchone()["c"]
        before_tasks = conn.execute("SELECT COUNT(*) c FROM tasks").fetchone()["c"]
    K.peek_siblings(a, db_path=db)
    K.peek_siblings(b, db_path=db)
    K.peek_siblings(c, db_path=db)
    with K._open(None, db) as conn:
        after_evs = conn.execute("SELECT COUNT(*) c FROM task_events").fetchone()["c"]
        after_tasks = conn.execute("SELECT COUNT(*) c FROM tasks").fetchone()["c"]
    check("peek 零副作用:events 计数不变", after_evs == before_evs,
          f"{before_evs}→{after_evs}")
    check("peek 零副作用:tasks 计数不变", after_tasks == before_tasks)

    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ Sprint 3.S1 sibling-peek:命题 1 第一格落地 — 近实时、只读、curated public、守 ADR 0011 失明。")


if __name__ == "__main__":
    main()
