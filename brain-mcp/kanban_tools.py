"""brain-mcp · kanban tools — one-creator's brain exposed to Claude Code over MCP.

PURE functions (no MCP framework) so they're unit-testable offline. They wrap
``hermes_cli.kanban_db`` — the SAME module the webui kanban panel and the
dispatcher import — so the board stays a single source of truth (no second task
store, per docs/hermes-team-research.md "不是 spawn agent,是所有权/状态追踪").

COST DISCIPLINE (ADR 0002): every function here is a DATA operation (Zone 0) —
it reads/writes the kanban SQLite, it NEVER calls a model. Reasoning stays in
interactive CC (② flat Max) or, later, Hermes-on-LKEAP "think" tools (① cheap).
**This module must never invoke `claude -p` (③).**
"""
import json
import os
import sys

# In the hermes-agent container, hermes_cli is already importable. For local /
# selftest runs, point OC_HERMES_SRC at vendor/hermes-agent.
_SRC = os.environ.get("OC_HERMES_SRC")
if _SRC and _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from hermes_cli import kanban_db as kb  # noqa: E402


def _open(board=None, db_path=None):
    """Open a kanban connection that auto-closes. db_path overrides board (tests)."""
    p = kb.Path(db_path) if db_path else None
    return kb.connect_closing(p, board=board)


def _label(board, db_path):
    if board:
        return board
    if db_path:
        return "(db_path)"
    return kb.get_current_board()


def _brief(t):
    return {"id": t.id, "title": t.title, "assignee": t.assignee,
            "status": t.status, "priority": t.priority}


def list_ready(board=None, assignee=None, limit=20, db_path=None):
    """List READY cards — the work queue CC pulls from. Optional assignee filter."""
    with _open(board, db_path) as conn:
        tasks = kb.list_tasks(conn, status="ready", assignee=assignee, limit=limit)
        return {"board": _label(board, db_path), "ready": [_brief(t) for t in tasks]}


def list_cards(status=None, board=None, assignee=None, limit=50, db_path=None):
    """List cards by STATUS (None=all): ready / blocked / running / done / triage / …
    The general queue view — lets CC see blocked / in-progress cards, not just ready."""
    with _open(board, db_path) as conn:
        tasks = kb.list_tasks(conn, status=status, assignee=assignee, limit=limit)
        return {"board": _label(board, db_path), "status": status or "all",
                "count": len(tasks), "cards": [_brief(t) for t in tasks]}


def boards():
    """List all boards + which is current, so CC can discover/choose a board."""
    try:
        current = kb.get_current_board()
    except Exception:
        current = None
    out = []
    for b in kb.list_boards():
        slug = (b.get("slug") if isinstance(b, dict) else str(b)) or ""
        item = {"slug": slug, "current": slug == current}
        if isinstance(b, dict):
            if b.get("name"):
                item["name"] = b["name"]
            if b.get("archived"):
                item["archived"] = True
        out.append(item)
    return {"current": current, "boards": out}


def get(task_id, board=None, db_path=None):
    """Full card: body + assignee + status + parent results (context) + comments."""
    with _open(board, db_path) as conn:
        t = kb.get_task(conn, task_id)
        if not t:
            return {"error": f"unknown task {task_id}"}
        parents = [{"id": pid, "result": res}
                   for pid, res in kb.parent_results(conn, task_id)]
        comments = [{"author": c.author, "body": c.body}
                    for c in kb.list_comments(conn, task_id)]
        return {"id": t.id, "title": t.title, "body": t.body,
                "assignee": t.assignee, "status": t.status, "priority": t.priority,
                "result": getattr(t, "result", None),
                "parents": parents, "comments": comments}


def claim(task_id, board=None, claimer="claude-code", db_path=None):
    """Atomically take a ready card (ready->running) so CC owns it."""
    with _open(board, db_path) as conn:
        t = kb.claim_task(conn, task_id, claimer=claimer)
        if not t:
            return {"ok": False, "reason": "not ready or already claimed"}
        return {"ok": True, "status": t.status}


def comment(task_id, body, board=None, author="claude-code", db_path=None):
    """Append a progress/decision note to the card (audit trail)."""
    with _open(board, db_path) as conn:
        cid = kb.add_comment(conn, task_id, author, body)
        return {"ok": True, "comment_id": cid}


def complete(task_id, result, summary=None, board=None, db_path=None):
    """Finish a card (->done) and record the result."""
    with _open(board, db_path) as conn:
        ok = kb.complete_task(conn, task_id, result=result, summary=summary)
        return {"ok": bool(ok)}


def block(task_id, reason, board=None, db_path=None):
    """Block on the HITL gate / uncertainty (->blocked). CC stops, founder decides."""
    with _open(board, db_path) as conn:
        ok = kb.block_task(conn, task_id, reason=reason)
        return {"ok": bool(ok)}


def create(title, assignee=None, body=None, board=None, db_path=None):
    """Create (stage) a card — used by delegate to put a routed task on the queue."""
    if not (title or "").strip():
        return {"error": "empty title"}
    with _open(board, db_path) as conn:
        tid = kb.create_task(conn, title=title.strip(), body=body, assignee=assignee)
        return {"ok": True, "id": tid, "assignee": assignee,
                "board": _label(board, db_path)}


def list_for_roles(roles, status="ready", board=None, db_path=None, limit=50):
    """List cards whose assignee is one of `roles` (multi-brain: an executor pulls the
    cards for every role whose hand == that executor)."""
    rs = set(roles or [])
    with _open(board, db_path) as conn:
        tasks = kb.list_tasks(conn, status=status, limit=200)
    out = [_brief(t) for t in tasks if t.assignee in rs][:limit]
    return {"board": _label(board, db_path), "roles": sorted(rs),
            "status": status, "count": len(out), "cards": out}


# ── OUTBOX (ADR 0008):内环自陈事件流。task_events 本就是 append-only 事件日志,直接当 outbox。
#    内环只写"关于自己这张卡的事实"(worker 报状态),外环 reconcile 单写者消费并 reconcile 成结构。
OUTBOX_KINDS = {"status", "done", "fail", "blocked", "discovery", "gate"}


def emit_event(card, kind, payload=None, by=None, crosses=None, suggest_role=None,
               target_project=None, idempotency_key=None, board=None, db_path=None):
    """内环 OUTBOX 上报(ADR 0008 表 A):往卡的事件日志追加一条自陈、幂等事件。Zone 0,无模型。
    内环永不改 board 结构——只投事件;结构变更由外环 reconcile(单写者)做。
    kind ∈ OUTBOX_KINDS;discovery 用 crosses(role/project)+ suggest_role/target_project 标路由意图。"""
    if kind not in OUTBOX_KINDS:
        return {"error": f"kind must be one of {sorted(OUTBOX_KINDS)}"}
    pl = dict(payload or {})
    for k, v in (("by", by), ("crosses", crosses), ("suggest_role", suggest_role),
                 ("target_project", target_project), ("idempotency_key", idempotency_key)):
        if v is not None:
            pl[k] = v
    with _open(board, db_path) as conn:
        t = kb.get_task(conn, card)
        if not t:
            return {"error": f"unknown card {card}"}
        if idempotency_key:  # 幂等:同 key 已在本卡发过 → no-op(安全重发)
            for ev in kb.list_events(conn, card):
                if (ev.payload or {}).get("idempotency_key") == idempotency_key:
                    return {"ok": True, "event_id": ev.id, "kind": kind, "dedup": True}
        with kb.write_txn(conn):
            kb._append_event(conn, card, kind, pl)
            eid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    return {"ok": True, "event_id": eid, "kind": kind}


def events_since(since_id=0, board=None, db_path=None, limit=500, kinds=None):
    """Board-wide OUTBOX read: 事件 id > since_id,oldest-first。外环 reconcile 的消费游标。"""
    with _open(board, db_path) as conn:
        rows = conn.execute(
            "SELECT id, task_id, kind, payload, created_at FROM task_events "
            "WHERE id > ? ORDER BY id ASC LIMIT ?", (int(since_id), int(limit))
        ).fetchall()
    out = []
    for r in rows:
        if kinds and r["kind"] not in kinds:
            continue
        try:
            pl = json.loads(r["payload"]) if r["payload"] else None
        except Exception:
            pl = None
        out.append({"id": r["id"], "card": r["task_id"], "kind": r["kind"],
                    "payload": pl, "created_at": r["created_at"]})
    return out
