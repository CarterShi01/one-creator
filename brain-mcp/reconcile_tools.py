"""brain-mcp · reconcile tools — the OUTER loop (ADR 0008).

OC's single-writer control plane: a READ-ONLY re-derivation tick. It is the old
gateway dispatcher MINUS spawn — `dispatch_once` already separated the two halves
(recompute_ready at kanban_db.py:5844, spawn at :5861). We keep the re-derivation,
drop the spawn:

  A. RECOVER the re-derivation lost when dispatch_in_gateway was turned off:
       - `release_stale_claims`: 崩溃/超时的 running worker → 退回 ready(关掉自动派发后**无人 reclaim**,
         崩在半路的卡会永远卡在 running —— 这才是真正丢掉的那块,不是普通完成链)。
       - `recompute_ready`: 父卡 done → promote todo→ready 的**周期性兜底**(注:complete_task 完成时本就
         调 recompute,故普通完成链不会卡;这里兜的是非完成路径的 promote / 失败上限边界 / 依赖解阻)。
     两者都是"重导",**都不 spawn**。
  B. CONSUME the outbox (task_events, ADR 0008 表 B) — discovery(role/project)→落卡,
     无 suggest_role→needs_routing(交互式 Opus 定 → route_decision 写回);gate/blocked/fail→surfaced。

It NEVER spawns a worker (no `claude -p` / ③). Execution stays PULL: CC/Codex take
ready cards via my_work. SINGLE-WRITER: only this tick mutates control structure.
IDEMPOTENT: safe to re-run over the same event window — a discovery's card is keyed by
event id (idempotency_key=`discovery:<eid>`), so re-processing never double-creates.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # sibling imports
import kanban_tools as K  # noqa: E402
import plan_tools as PLAN  # noqa: E402  (dispatcher guard + HITL _classify reuse)

_SRC = os.environ.get("OC_HERMES_SRC")
if _SRC and _SRC not in sys.path:
    sys.path.insert(0, _SRC)

# Outbox kinds that mean "a human/OC must look" — surfaced, not auto-acted.
SURFACE_KINDS = {"gate", "blocked", "fail"}


def _kb():
    from hermes_cli import kanban_db as kb
    return kb


def _discovery_card(conn, eid):
    """Idempotency: the card already staged/routed from this discovery event, if any."""
    row = conn.execute(
        "SELECT id, status FROM tasks WHERE idempotency_key = ? AND status != 'archived' "
        "ORDER BY created_at DESC LIMIT 1", (f"discovery:{eid}",)).fetchone()
    return (row["id"] if row else None)


def _stage_one(kb, *, title, body, role, idem_key, board, db_path, cfg,
               allow_live_dispatcher=False):
    """Create ONE routed card (todo/ready) + apply the HITL hard-gate overlay. NO spawn.
    Dispatcher-guarded: refuse to land a ready card while the gateway auto-spawn dispatcher
    is live (it would auto-spawn it) — same prepare-only invariant as plan_tools."""
    if PLAN.dispatcher_live(PLAN._load_cfg(cfg)) and not allow_live_dispatcher:
        return {"refused": True, "title": title,
                "reason": "kanban.dispatch_in_gateway=true:铺 ready 卡=自动 spawn。"
                          "外环 reconcile 已替代自动派发——把它设 false。"}
    with K._open(board, db_path) as conn:
        tid = kb.create_task(conn, title=title[:200], body=body, assignee=role,
                             idempotency_key=idem_key, board=board)
        t = kb.get_task(conn, tid)
        kind, brief = PLAN._classify(kb, conn, t)   # sticky-block if it trips a hard gate
    brief["staged_as"] = kind   # staged | gated | pending_gated | gate_failed
    return brief


def reconcile(*, board=None, since_event_id=0, cfg=None, db_path=None,
              allow_live_dispatcher=False, window=500):
    """One OUTER-loop tick (ADR 0008 表 B). NEVER spawns.
    Returns {promoted, staged, needs_routing, surfaced, cursor}."""
    kb = _kb()

    # A. RECOVER the re-derivation lost when auto-dispatch was turned off. Zero spawn.
    with K._open(board, db_path) as conn:
        reclaimed = kb.release_stale_claims(conn)   # crashed/stale running → ready
        promoted = kb.recompute_ready(conn)         # 父卡 done → todo→ready(周期性兜底)

    # B. CONSUME the outbox (表 B).
    staged, needs_routing, surfaced = [], [], []
    cursor = since_event_id
    events = K.events_since(since_id=since_event_id, board=board, db_path=db_path, limit=window)
    with K._open(board, db_path) as conn:
        for ev in events:
            cursor = max(cursor, ev["id"])
            kind = ev["kind"]
            if kind in SURFACE_KINDS:
                surfaced.append({"event_id": ev["id"], "card": ev["card"],
                                 "kind": kind, "payload": ev["payload"]})
                continue
            if kind != "discovery":
                continue
            pl = ev["payload"] or {}
            if pl.get("crosses") not in ("role", "project"):
                continue   # crosses=none/scope → inner-handled, shouldn't be on the board
            if _discovery_card(conn, ev["id"]):
                continue   # idempotent: already staged/routed from this event
            item = {"event_id": ev["id"], "from_card": ev["card"],
                    "need": pl.get("need") or "(discovery)", "body": pl.get("body"),
                    "crosses": pl.get("crosses"), "suggest_role": pl.get("suggest_role"),
                    "target_project": pl.get("target_project"),
                    "idem_key": f"discovery:{ev['id']}"}
            if not pl.get("suggest_role"):
                needs_routing.append(item)   # Opus-oracle decides role → route_decision
                continue
            staged.append(_stage_one(
                kb, title=item["need"], body=item["body"], role=pl["suggest_role"],
                idem_key=item["idem_key"], board=board, db_path=db_path, cfg=cfg,
                allow_live_dispatcher=allow_live_dispatcher))

    return {"board": K._label(board, db_path), "reclaimed": reclaimed, "promoted": promoted,
            "staged": staged, "needs_routing": needs_routing, "surfaced": surfaced,
            "cursor": cursor,
            "note": "外环 reconcile(ADR 0008):已 recompute promote 依赖就绪卡 + 消费 discovery。"
                    "零 spawn——执行靠 CC/Codex my_work 拉取。needs_routing 交互式 Opus 定 role → "
                    "route_decision 写回(借脑不交环)。surfaced 撞 gate/blocked/fail,看一眼。"}


def pulse(*, board=None, db_path=None, cfg=None):
    """发条 piggyback(ADR 0008 选项 A):写完 outbox 顺手跑一遍外环,返回精简摘要供工具响应内联。
    活跃态即时消费 discovery + 兜底重导;幂等,可频繁调。idle 态由 reconcile_tick.py(cron)覆盖。"""
    r = reconcile(board=board, db_path=db_path, cfg=cfg)
    return {"promoted": r["promoted"], "reclaimed": r["reclaimed"],
            "staged": len(r["staged"]), "needs_routing": len(r["needs_routing"]),
            "surfaced": len(r["surfaced"]), "cursor": r["cursor"],
            "details": {"staged": r["staged"], "needs_routing": r["needs_routing"]}}


def route_decision(*, title, role, body=None, idem_key=None, board=None, db_path=None,
                   cfg=None, allow_live_dispatcher=False):
    """Opus-oracle 写回(ADR 0008):reconcile 的 needs_routing 由交互式 Opus(CC)定了 role,
    OC(单写者)据此落卡 + HITL 硬门。CC 只给裁决、不碰 board(借脑不交环)。
    idem_key 传 reconcile 给的同值 → 幂等(重复写回不双建)。"""
    if not (title or "").strip():
        return {"error": "empty title"}
    return _stage_one(_kb(), title=title.strip(), body=body, role=role,
                      idem_key=idem_key, board=board, db_path=db_path, cfg=cfg,
                      allow_live_dispatcher=allow_live_dispatcher)
