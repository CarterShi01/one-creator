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
