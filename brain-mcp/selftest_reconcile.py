#!/usr/bin/env python3
"""Offline selftest for ADR 0008 inner/outer loops — outbox + reconcile (items 1/2/6).

Proves on a temp board (cfg has dispatch_in_gateway=false so prepare-only staging passes):
  · outbox: report → idempotent self-event on the card's event log.
  · RECOVER re-derivation: 父卡 done(非完成路径)→ reconcile.recompute promotes todo→ready.
  · 表 B: discovery(crosses=role, suggest_role) → reconcile stages ONE routed card; idempotent.
  · needs_routing: discovery without suggest_role → returned, NO card created.
  · Opus-oracle: route_decision(role) writes the card back (single-writer).
  · HITL: a discovery whose need trips a hard gate → staged card is sticky-blocked (gated).
  · surfaced: a gate/blocked event → surfaced for human.
  · ZERO spawn: nothing ever leaves 'ready'/'todo' to 'running' on its own (no worker).
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("OC_HERMES_SRC", os.path.join(HERE, "..", "vendor", "hermes-agent"))
import kanban_tools as K  # noqa: E402
import reconcile_tools as RECON  # noqa: E402
from hermes_cli import kanban_db as kb  # noqa: E402

CFG = {"kanban": {"dispatch_in_gateway": False}}  # prepare-only OK (no live auto-spawn)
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

    def recon(since=0):
        return RECON.reconcile(db_path=db, since_event_id=since, cfg=CFG)

    # ---- 1) OUTBOX: report a discovery → idempotent self-event ----
    base = K.create("做登录页", assignee="dev", db_path=db)["id"]
    e1 = K.emit_event(base, "discovery", payload={"need": "svc-Y 要迁移"},
                      crosses="role", suggest_role="dba",
                      idempotency_key="k1", db_path=db)
    e1b = K.emit_event(base, "discovery", payload={"need": "svc-Y 要迁移"},
                       crosses="role", suggest_role="dba",
                       idempotency_key="k1", db_path=db)
    check("report 投 outbox 事件", e1.get("ok") and e1.get("event_id"), str(e1)[:50])
    check("outbox 幂等(同 idempotency_key 不重复)", e1b.get("dedup") is True)

    # ---- 2) 表 B: reconcile consumes discovery(role) → stages ONE routed card ----
    r1 = recon()
    staged_ok = (len(r1["staged"]) == 1 and not r1["staged"][0].get("refused")
                 and r1["staged"][0]["assignee"] == "dba")
    check("reconcile 消费 discovery → 落 1 张路由到 dba 的卡", staged_ok, str(r1["staged"])[:80])
    new_card = r1["staged"][0]["id"]
    check("落的卡是 ready(等 dba 执行器拉)", _status(db, new_card) == "ready")

    # idempotent: re-run over the SAME window → no second card
    r1b = recon()
    check("reconcile 幂等:重复跑同窗口不双建", r1b["staged"] == [], str(r1b["staged"])[:60])

    # ---- 3) RECOVER re-derivation: parent done(非完成路径)→ recompute promotes child ----
    p = K.create("父任务", assignee="dev", db_path=db)["id"]
    with K._open(None, db) as conn:
        cid = kb.create_task(conn, title="子任务", assignee="dev", parents=[p], board=None)
    check("子卡初始 = todo(父未完成)", _status(db, cid) == "todo")
    with K._open(None, db) as conn:  # 模拟"父经非完成路径到 done"(没触发 complete 的 recompute)
        with kb.write_txn(conn):
            conn.execute("UPDATE tasks SET status='done' WHERE id=?", (p,))
    check("直改父=done 后子仍 todo(无人重导)", _status(db, cid) == "todo")
    recon()
    check("reconcile 恢复重导 → 子卡 promote 到 ready", _status(db, cid) == "ready")

    # ---- 4) needs_routing: discovery WITHOUT suggest_role → returned, no card ----
    K.emit_event(base, "discovery", payload={"need": "要做个图"},
                 crosses="role", idempotency_key="k2", db_path=db)
    r2 = recon()
    nr = [x for x in r2["needs_routing"] if x["need"] == "要做个图"]
    check("无 suggest_role 的 discovery → needs_routing(不落卡)", len(nr) == 1, str(r2["needs_routing"])[:80])

    # ---- 5) Opus-oracle: route_decision writes the card back ----
    rd = RECON.route_decision(title=nr[0]["need"], role="designer",
                              idem_key=nr[0]["idem_key"], db_path=db, cfg=CFG)
    check("route_decision 写回 → 路由到 designer 的卡", rd.get("assignee") == "designer", str(rd)[:70])
    check("route_decision 落的卡 ready", _status(db, rd["id"]) == "ready")

    # ---- 6) HITL: discovery whose need trips a hard gate → staged card sticky-blocked ----
    K.emit_event(base, "discovery", payload={"need": "把这个 PR 合并并 push 到 main 主干"},
                 crosses="role", suggest_role="dev", idempotency_key="k3", db_path=db)
    r3 = recon()
    gated = [s for s in r3["staged"] if s.get("staged_as") == "gated"]
    check("撞硬门的 discovery 落卡被 sticky-block(gated)", len(gated) == 1, str(r3["staged"])[:90])
    check("被 gated 的卡 = blocked 状态", gated and _status(db, gated[0]["id"]) == "blocked")

    # ---- 7) surfaced: a gate/blocked event → surfaced for human ----
    K.emit_event(base, "gate", payload={"need": "要花钱买域名"}, db_path=db)
    r4 = recon()
    check("gate 事件 → surfaced(交回人)", any(s["kind"] == "gate" for s in r4["surfaced"]),
          str(r4["surfaced"])[:60])

    # ---- 8) 发条 A · pulse:report 后顺手 pulse → discovery 即时落卡(零延迟) ----
    K.emit_event(base, "discovery", payload={"need": "要写文档"},
                 crosses="role", suggest_role="writer", idempotency_key="k4", db_path=db)
    pz = RECON.pulse(db_path=db, cfg=CFG)
    check("pulse(发条)即时消费 discovery → staged≥1", pz["staged"] >= 1, str(pz)[:80])
    check("pulse 返回精简摘要(promoted/staged/cursor)",
          all(k in pz for k in ("promoted", "reclaimed", "staged", "cursor")))

    # ---- 9) ZERO spawn: nothing self-transitioned to 'running' across all reconciles ----
    with K._open(None, db) as conn:
        running = kb.list_tasks(conn, status="running", limit=200)
    check("零 spawn:全程没有卡被自动起成 running", running == [], f"{len(running)} running")

    # cursor advances (incremental consumption is possible)
    check("reconcile 返回推进的 cursor", r4["cursor"] >= r1["cursor"] and r1["cursor"] > 0)

    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp 内外双环(ADR 0008):outbox + reconcile 重导兜底 + 表B + needs_routing/"
          "route_decision + HITL + 零 spawn sound.")


if __name__ == "__main__":
    main()
