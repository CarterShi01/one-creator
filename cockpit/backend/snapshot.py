"""Small, fail-soft Cockpit projection over native OC App authorities."""
from __future__ import annotations

from datetime import datetime, timezone

from oc_app.channels import OneCreatorChannels
from oc_app.domains.work_execution.infrastructure import backlog, cards, mailbox
from oc_app.domains.work_execution.models import pending


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _probe(sources: dict, name: str, fn):
    try:
        value = fn()
    except Exception as error:  # a read model must expose partial truth honestly
        sources[name] = {"ok": False, "fetched_at": _now(), "error": type(error).__name__}
        return None
    sources[name] = {"ok": True, "fetched_at": _now(), "error": None}
    return value


def _board(item) -> str | None:
    value = str(item.runtime.board_ref or "")
    return value.removeprefix("kanban://") if value.startswith("kanban://") else None


def _visible_items(channels: OneCreatorChannels):
    caller = channels.caller()
    rows = []
    for item in channels.workitem_repository.items():
        project = item.project_ref.removeprefix("project://")
        owner = item.created_by_ref.removeprefix("principal://")
        if caller.founder or (project in caller.allowed_projects and owner == caller.principal_id):
            rows.append(item)
    return rows


def _workitems(rows):
    return [{"ref": row.ref, "id": row.id, "project_ref": row.project_ref, "title": row.title,
             "status": row.status, "created_by_ref": row.created_by_ref,
             "labels": row.labels.model_dump(mode="json"), "runtime": row.runtime.model_dump(mode="json"),
             "revision": row.revision, "updated_at": row.updated_at} for row in rows]


def _boards(channels: OneCreatorChannels, rows):
    backlog.register_memory_space(unit_dir=channels.work_execution_unit_path)
    out, detail, pending_rows = {}, [], []
    for item in rows:
        board = _board(item)
        if not board:
            continue
        listed = cards.list_cards(board=board, limit=500)
        columns = {name: [] for name in ("triage", "todo", "ready", "running", "blocked", "done")}
        for card in listed:
            status = str(card.get("status") or "unknown")
            if status in columns:
                columns[status].append({key: card.get(key) for key in ("id", "title", "assignee", "status", "dependencies")})
        out[board] = {"board": board, "counts": {name: len(value) for name, value in columns.items()}}
        detail.append({"board": board, "columns": columns})
        for card in columns["blocked"]:
            found, _resolved = pending.parse(mailbox.pending_rows(board, str(card["id"])))
            pending_rows.extend({**entry, "board": board, "card": card["id"], "card_title": card["title"]}
                                for entry in found)
    return out, detail, pending_rows


def card_detail(*, principal: str | None, board: str, card_id: str, storage_root=None) -> dict | None:
    """Read one Card only after resolving it through the caller's bound WorkItems."""
    channels = OneCreatorChannels(storage_root=storage_root, principal=principal,
                                  founder=(principal == "founder"))
    if str(board) not in {value for value in (_board(item) for item in _visible_items(channels)) if value}:
        return None
    backlog.register_memory_space(unit_dir=channels.work_execution_unit_path)
    value = cards.get(card_id, board=board)
    return None if value.get("error") else value


def build(*, principal: str | None = None, storage_root=None) -> dict:
    """Build a metadata-only snapshot; absent sources are never reported as empty."""
    # The private Backend receives a verified panel principal rather than an
    # MCP Contexture request.  Bind the same test-only request identity fields
    # explicitly; never fall back to a process-global founder identity.
    channels = OneCreatorChannels(storage_root=storage_root, principal=principal,
                                  founder=(principal == "founder"))
    sources: dict[str, dict] = {}
    projects = _probe(sources, "projects", lambda: [row.model_dump(mode="json") for row in channels.project_repository.projects()])
    workitem_rows = _probe(sources, "workitems", lambda: _visible_items(channels))
    team = _probe(sources, "team", channels.team_repository.roster)
    goals = _probe(sources, "goals", lambda: [row.model_dump(mode="json") for row in channels.goal_repository.goals()])
    board_data = _probe(sources, "boards", lambda: _boards(channels, workitem_rows or []))
    document = {"schema_version": 1, "generated_at": _now(), "generator": "cockpit/backend",
                "sources": sources, "focus": {"main_thread": "", "week_top": [], "not_doing": []},
                "opportunity": [], "health": {"components": [], "summary": {}},
                "infra": {"buckets": {}, "findings": []}, "learning": {"notebook": [], "resources": []},
                "team": {"roster": team.get("roles") or []} if team else {"roster": []}}
    if projects is not None: document["projects"] = projects
    if goals is not None: document["goals"] = goals
    if workitem_rows is not None: document["workitems"] = _workitems(workitem_rows)
    if board_data is not None:
        document["boards"], document["boards_detail"], document["pending"] = board_data
        document["decision_queue"] = [{"kind": "blocked", "summary": row.get("question") or row.get("card_title") or "blocked",
                                       "board": row["board"], "evidence_ref": f"kanban://{row['board']}/{row['card']}",
                                       "action_ref": None, "guide": "Respond to the pending request."}
                                      for row in document["pending"]]
    return document


__all__ = ["build", "card_detail"]
