"""WorkPlan-owned Kanboard gateway behind the Card repository port."""
from __future__ import annotations

import json
import os
import time

from kanboard import Client


URL = lambda: os.environ.get("KANBOARD_URL", "http://oc-kanboard/jsonrpc.php")
TOKEN = lambda: os.environ.get("KANBOARD_API_TOKEN", "")
STATUS_COLUMN = {"triage": "Backlog", "todo": "Backlog", "ready": "Ready",
                 "running": "Work in progress", "blocked": "Blocked", "done": "Done"}
STORED_STATUS = {"triage": "Triage", "todo": "To Do", "ready": "To Do",
                 "running": "In Progress", "blocked": "Blocked", "done": "Done"}
META_KEYS = ("oc_status", "assignee", "skills", "created_by", "parent_task_id",
             "milestone", "ordinal", "sections", "result", "summary", "run_id")


def client() -> Client:
    token = TOKEN()
    if not token:
        raise RuntimeError("KANBOARD_API_TOKEN is required")
    return Client(URL(), "jsonrpc", token, timeout=30)


def _board(project: str, unit: str) -> str:
    return f"{project}/{unit}"


def _project(kb: Client, board: str, create: bool = False) -> dict | None:
    found = next((p for p in kb.get_all_projects() if p.get("name") == board), None)
    if found or not create:
        return found
    project_id = kb.create_project(name=board)
    if not project_id:
        return None
    columns = {c["title"] for c in kb.get_columns(project_id=project_id)}
    if "Blocked" not in columns:
        kb.add_column(project_id=project_id, title="Blocked")
    return kb.get_project_by_id(project_id=project_id)


def _columns(kb: Client, project_id: int) -> dict[str, int]:
    return {c["title"]: int(c["id"]) for c in kb.get_columns(project_id=project_id)}


def _loads(value, default):
    try:
        return json.loads(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _metadata(kb: Client, task_id) -> dict:
    return dict(kb.get_task_metadata(task_id=int(task_id)) or {})


def _dependencies(kb: Client, task_id) -> list[str]:
    rows = kb.get_all_task_links(task_id=int(task_id)) or []
    return [str(row["task_id"]) for row in rows if row.get("label") == "is blocked by"]


def _raw(kb: Client, task: dict, board: str) -> dict:
    meta = _metadata(kb, task["id"])
    status = meta.get("oc_status") or ("done" if not int(task.get("is_active", 1)) else "todo")
    return {"id": str(task["id"]), "title": task.get("title"),
            "description": task.get("description") or "", "status": STORED_STATUS.get(status, status),
            "oc_status": status, "assignee": [meta.get("assignee")] if meta.get("assignee") else [],
            "dependencies": _dependencies(kb, task["id"]),
            "skills": _loads(meta.get("skills"), []), "created_by": meta.get("created_by") or None,
            "parent_task_id": meta.get("parent_task_id") or None,
            "milestone": meta.get("milestone") or None, "ordinal": _loads(meta.get("ordinal"), None),
            "sections": _loads(meta.get("sections"), {}), "project": board.split("/", 1)[0],
            "board": board, "result": meta.get("result") or None,
            "run_id": meta.get("run_id") or None, "runner_holder": meta.get("runner_holder") or None,
            "date_modification": task.get("date_modification")}


def register_memory_space(**_kwargs):
    return None


def binary():
    return "kanboard-jsonrpc"


def projects():
    with client() as kb:
        return sorted({p["name"].split("/", 1)[0] for p in kb.get_all_projects()
                       if "/" in str(p.get("name") or "")})


def boards():
    """Return OC board names with one Kanboard catalog read."""
    with client() as kb:
        return sorted(str(p["name"]) for p in kb.get_all_projects()
                      if "/" in str(p.get("name") or ""))


def units(project):
    prefix = str(project) + "/"
    with client() as kb:
        return sorted(p["name"][len(prefix):] for p in kb.get_all_projects()
                      if str(p.get("name") or "").startswith(prefix))


def init_unit(project, unit, name=None):
    del name
    with client() as kb:
        item = _project(kb, _board(project, unit), True)
    return {"ok": bool(item), "project": project, "unit": unit}


def board_exists(project, unit):
    with client() as kb:
        return _project(kb, _board(project, unit)) is not None


def list_cards(project, unit, include_archive=False):
    board = _board(project, unit)
    with client() as kb:
        p = _project(kb, board)
        if not p:
            return []
        rows = list(kb.get_all_tasks(project_id=int(p["id"]), status_id=1) or [])
        if include_archive:
            rows += list(kb.get_all_tasks(project_id=int(p["id"]), status_id=0) or [])
        return [_raw(kb, row, board) for row in rows]


def get_card(project, unit, card_id):
    board = _board(project, unit)
    with client() as kb:
        task = kb.get_task(task_id=int(card_id))
        if not task:
            return None
        p = _project(kb, board)
        return _raw(kb, task, board) if p and int(task["project_id"]) == int(p["id"]) else None


def ready_cards(project, unit):
    rows = list_cards(project, unit)
    done = {row["id"] for row in rows if row.get("oc_status") == "done"}
    return [row for row in rows if row.get("oc_status") in {"todo", "ready"}
            and all(str(dep) in done for dep in row.get("dependencies") or [])]


def _save_meta(kb: Client, task_id, **values):
    encoded = {}
    for key, value in values.items():
        if value is None:
            continue
        encoded[key] = json.dumps(value, sort_keys=True) if isinstance(value, (list, dict, int)) else str(value)
    return kb.save_task_metadata(task_id=int(task_id), values=encoded) if encoded else True


def create_card(project, unit, title, body=None, assignee=None, deps=None, draft=False,
                skills=None):
    board = _board(project, unit)
    with client() as kb:
        p = _project(kb, board, True)
        cols = _columns(kb, int(p["id"]))
        status = "triage" if draft else "todo"
        task_id = kb.create_task(title=str(title), project_id=int(p["id"]),
                                 column_id=cols[STATUS_COLUMN[status]], description=str(body or ""))
        if not task_id:
            return {"ok": False, "error": "Kanboard createTask failed"}
        _save_meta(kb, task_id, oc_status=status, assignee=assignee or "",
                   skills=list(skills or []), sections={"DESCRIPTION": body or ""})
        for dependency in deps or []:
            kb.create_task_link(task_id=int(task_id), opposite_task_id=int(dependency), link_id=3)
        return {"ok": True, "id": str(task_id)}


def edit_card(project, unit, card_id, status=None, assignee=None, milestone=None, deps=None):
    board = _board(project, unit)
    with client() as kb:
        p = _project(kb, board)
        task = kb.get_task(task_id=int(card_id))
        if not p or not task:
            return {"ok": False, "error": "unknown task"}
        meta = _metadata(kb, card_id)
        reverse = {"triage": "triage", "to do": "todo", "in progress": "running",
                   "blocked": "blocked", "done": "done"}
        oc_status = reverse.get(str(status).lower(), meta.get("oc_status") or "todo") if status else meta.get("oc_status")
        ok = True
        if oc_status:
            target_column = _columns(kb, int(p["id"]))[STATUS_COLUMN[oc_status]]
            # ``triage`` and ``todo`` are distinct OC states stored in the same
            # physical Backlog column. Kanboard returns false for a no-op
            # moveTaskPosition, which used to make the first commit-plan roll
            # back every child after successfully updating nothing. Persist the
            # metadata transition without asking Kanboard for a no-op move.
            if int(task.get("column_id") or 0) != int(target_column):
                ok = kb.move_task_position(
                    project_id=int(p["id"]), task_id=int(card_id),
                    column_id=target_column,
                    position=1, swimlane_id=int(task.get("swimlane_id") or 1))
        _save_meta(kb, card_id, oc_status=oc_status, assignee=assignee, milestone=milestone)
        if deps is not None:
            for row in kb.get_all_task_links(task_id=int(card_id)) or []:
                if row.get("label") == "is blocked by":
                    kb.remove_task_link(task_link_id=int(row["id"]))
            for dependency in deps:
                kb.create_task_link(task_id=int(card_id), opposite_task_id=int(dependency), link_id=3)
        if not ok:
            return {"ok": False, "error": f"kanboard move_task_position failed for card {card_id} (column={STATUS_COLUMN.get(oc_status)})"}
        return {"ok": True}


def archive_card(project, unit, card_id):
    del project, unit
    with client() as kb:
        return {"ok": bool(kb.close_task(task_id=int(card_id)))}


def create_graph(project, unit, children):
    ids = []
    for row in children:
        deps = [ids[index] for index in row.get("depends_on") or []]
        created = create_card(project, unit, row["title"], body=row.get("body"),
                              assignee=row.get("assignee"), deps=deps, draft=True,
                              skills=row.get("skills"))
        if not created.get("ok"):
            return {"ok": False, "error": created.get("error"), "ids": ids, "staged": ids}
        ids.append(created["id"])
    return {"ok": True, "ids": ids, "staged": ids}


def list_drafts(project, unit):
    return [row for row in list_cards(project, unit) if row.get("oc_status") == "triage"]


def reconcile(project, unit):
    return {"ok": True, "project": project, "unit": unit, "count": len(list_cards(project, unit))}


def comments(board: str, card_id: str) -> list[dict]:
    with client() as kb:
        return list(kb.get_all_comments(task_id=int(card_id)) or [])


def add_comment(board: str, card_id: str, body: str, author: str = "oc") -> dict:
    del board
    text = f"<!-- oc:author={author} -->\n{body}"
    with client() as kb:
        comment_id = kb.create_comment(task_id=int(card_id), user_id=1, content=text)
    return {"ok": bool(comment_id), "id": comment_id}


def set_sections(board: str, card_id: str, sections: dict) -> dict:
    with client() as kb:
        ok = _save_meta(kb, card_id, sections=sections)
        task = kb.get_task(task_id=int(card_id))
        if task and sections.get("DESCRIPTION") is not None:
            kb.update_task(id=int(card_id), description=sections.get("DESCRIPTION") or "")
    return {"ok": bool(ok)}


def annotate(card_id: str, **values) -> bool:
    with client() as kb:
        return bool(_save_meta(kb, card_id, **values))


def health() -> dict:
    with client() as kb:
        return {"ok": True, "version": kb.get_version(), "projects": len(kb.get_all_projects())}
