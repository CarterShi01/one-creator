"""Fail-soft human read model compiled from native OC App authorities."""
from __future__ import annotations

from datetime import datetime, timezone

from oc_app.channels import OneCreatorChannels
from oc_app.domains.work_execution.infrastructure import backlog, cards, events, lease, mailbox
from oc_app.domains.work_execution.models import pending
from oc_app.domains.team import drafts as team_drafts
from oc_app.domains.team import public_api as team_api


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


def _work_unit_ref(item) -> str | None:
    for source in item.context.sources:
        if source.id == "work-unit" and source.kind == "work-unit" and source.required and not source.disabled:
            return source.ref
    return None


def _execution(board: str, board_rows: dict[str, dict], *, status: str, binding_state: str) -> tuple[str, dict, list[dict]]:
    value = board_rows.get(board)
    if value is None:
        state = "canceled" if status == "canceled" else "unknown"
        exceptions = ([{"kind": "binding-failed", "count": 1, "summary": "WorkItem execution binding failed"}]
                      if binding_state == "failed" else
                      [{"kind": "graph-unavailable", "count": 1, "summary": "Card board is unavailable"}])
        return state, {"total": None, "done": None, "running": None, "blocked": None,
                       "ready": None, "complete": False}, exceptions
    columns = value["columns"]
    counts = {name: len(cards_) for name, cards_ in columns.items()}
    total = sum(counts.values())
    complete = not any(value["truncated"].values())
    if status == "canceled": state = "canceled"
    elif counts["blocked"]: state = "blocked"
    elif counts["running"]: state = "running"
    elif counts["ready"]: state = "ready"
    elif total and counts["done"] == total: state = "completed" if status == "accepted" else "awaiting-acceptance"
    elif binding_state == "pending" or counts["triage"] or counts["todo"]: state = "pending"
    else: state = "unknown"
    exceptions = []
    if binding_state == "failed":
        exceptions.append({"kind": "binding-failed", "count": 1, "summary": "WorkItem execution binding failed"})
    if counts["blocked"]:
        exceptions.append({"kind": "blocked-cards", "count": counts["blocked"], "summary": "Cards need intervention"})
    if counts.get("unknown"):
        exceptions.append({"kind": "unknown-card-status", "count": counts["unknown"], "summary": "Cards have unknown status"})
    if not complete:
        exceptions.append({"kind": "graph-truncated", "count": 1, "summary": "Card board projection is truncated"})
    return state, {"total": total, "done": counts["done"], "running": counts["running"],
                   "blocked": counts["blocked"], "ready": counts["ready"], "complete": complete}, exceptions


def _workitems(rows, board_rows: dict[str, dict]):
    output = []
    for row in rows:
        board = _board(row)
        state, summary, exceptions = _execution(board or "", board_rows, status=row.status,
                                                binding_state=row.runtime.binding_state)
        active = (board_rows.get(board or "") or {}).get("columns") or {}
        current_roles = sorted({f"agent://{card['assignee']}" for name in ("ready", "running", "blocked")
                                for card in active.get(name, []) if card.get("assignee")})
        policy = row.execution_policy
        output.append({
            "id": row.id, "project_ref": row.project_ref, "title": row.title,
            "objective": row.objective, "goal_refs": row.goal_refs,
            "success_criteria": row.success_criteria, "constraints": row.constraints,
            "labels": row.labels.model_dump(mode="json"), "business_status": row.status,
            "execution_state": state, "execution_summary": summary,
            "current_role_refs": current_roles, "current_hand_refs": [], "exceptions": exceptions,
            "work_unit_ref": _work_unit_ref(row), "artifact_index_ref": row.artifact_index_ref,
            "coordinator_role_ref": policy.coordinator_role_ref,
            "required_role_refs": policy.required_role_refs, "allowed_role_refs": policy.allowed_role_refs,
            "preferred_hand_refs": policy.preferred_hand_refs, "allowed_hand_refs": policy.allowed_hand_refs,
            "workflow_ref": policy.workflow_ref, "root_card_ref": row.runtime.root_card_ref,
            "board_ref": row.runtime.board_ref, "execution_surface_ref": row.runtime.board_ref,
            "created_by_ref": row.created_by_ref, "created_at": row.created_at, "updated_at": row.updated_at,
        })
    return output


def _boards(channels: OneCreatorChannels, rows):
    backlog.register_memory_space(unit_dir=channels.work_execution_unit_path)
    out, detail, pending_rows, internal = {}, [], [], {}
    # Historical WorkItems outlive their boards.  Resolve Kanboard's catalog
    # once, then project only boards that still exist; probing every stale
    # binding turns a snapshot into hundreds of serial JSON-RPC calls.
    known = set(cards.known_boards())
    for item in rows:
        board = _board(item)
        if not board or board not in known:
            continue
        listed = cards.list_cards(board=board, limit=500)
        listed_cards = listed.get("cards") or []
        held = lease.held_map(board)
        columns = {name: [] for name in ("triage", "todo", "ready", "running", "blocked", "done")}
        unknown = []
        for card in listed_cards:
            status = str(card.get("status") or "unknown")
            card_id = str(card.get("id") or "")
            held_by = held.get(card_id)
            brief = {"id": card_id, "title": str(card.get("title") or ""),
                     "assignee": card.get("assignee"), "status": status,
                     "run_id": (held_by.get("run_id") if held_by else card.get("run_id")),
                     "lease": ({"holder": held_by.get("holder"), "expires_in_s": held_by.get("expires_in_s")}
                               if held_by else None)}
            if status in columns:
                columns[status].append(brief)
            else:
                unknown.append(brief)
        recent = events.events_since(board, since_id=0, limit=50)
        projected_events = [{"id": int(event["id"]), "card": str(event.get("card") or ""),
                             "kind": str(event.get("kind") or "unknown"),
                             "created_at": event.get("created_at"),
                             **({"need": str((event.get("payload") or {}).get("need"))}
                                if isinstance(event.get("payload"), dict) and (event.get("payload") or {}).get("need") else {})}
                            for event in recent]
        truncated = len(listed_cards) >= 500
        flags = {name: truncated for name in columns}
        last_move = projected_events[-1]["created_at"] if projected_events else None
        out[board] = {"running": [card["id"] for card in columns["running"]],
                      "blocked": [card["id"] for card in columns["blocked"]],
                      "ready": [card["id"] for card in columns["ready"]],
                      "oldest_blocked_at": None, "last_move_at": last_move}
        detail.append({"board": board, "cursor": projected_events[-1]["id"] if projected_events else 0,
                       "columns": columns, "truncated": flags, "recent_events": projected_events})
        internal[board] = {"columns": {**columns, "unknown": unknown}, "truncated": flags,
                           "recent_events": projected_events}
        for card in columns["blocked"]:
            found, _resolved = pending.parse(mailbox.pending_rows(board, str(card["id"])))
            pending_rows.extend({**entry, "board": board, "card": card["id"], "card_title": card["title"]}
                                for entry in found)
    return out, detail, pending_rows, internal


def _team(channels: OneCreatorChannels, *, include_drafts: bool) -> dict:
    roles = team_api.role_views()
    catalog = team_api.resources()
    role_rows = [{"name": row["name"], "division": row.get("division"), "hand": row.get("hand"),
                  "project": row.get("project"), "is_orchestrator": row.get("is_orchestrator") is True,
                  "does": row.get("description") or "",
                  "resources": {"skill": row.get("skills") or [], "mcp": row.get("mcp") or [],
                                "cc-plugin": row.get("plugins") or []}}
                 for row in roles]
    consumers: dict[tuple[str, str], list[str]] = {}
    for role in role_rows:
        for kind, names in role["resources"].items():
            for name in names:
                consumers.setdefault((kind, name), []).append(role["name"])
    resource_rows = []
    for row in catalog:
        kind, name = str(row.get("kind") or ""), str(row.get("name") or "")
        metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
        resource_rows.append({"name": name, "kind": kind, "does": row.get("description"),
                              "source": row.get("source") or metadata.get("source"),
                              "labels": row.get("labels") or {},
                              "consumers": sorted(consumers.get((kind, name), [])),
                              "consumers_inherited": []})
    drafts = (team_drafts.list_("pending").get("drafts") or []) if include_drafts else []
    by_kind: dict[str, int] = {}
    for row in resource_rows:
        by_kind[row["kind"]] = by_kind.get(row["kind"], 0) + 1
    descriptions: dict[str, list[str]] = {}
    for row in roles:
        description = str(row.get("description") or "").strip()
        if description:
            descriptions.setdefault(description, []).append(row["name"])
    health = {"orphans": [row["name"] for row in resource_rows if not row["consumers"]],
              "thin_roles": [{"name": row["name"], "len": len(str(row.get("description") or ""))}
                             for row in roles if 0 < len(str(row.get("description") or "")) < 20],
              "no_desc": [row["name"] for row in roles if not str(row.get("description") or "").strip()],
              "dup_desc": sorted(name for names in descriptions.values() if len(names) > 1 for name in names)}
    portal = {"stats": {"roles": len(role_rows), "resources": len(resource_rows), "by_kind": by_kind,
                         "marketplaces": 0, "pending_drafts": len(drafts)},
              "roles": role_rows, "resources": resource_rows, "drafts": drafts, "health": health}
    return {"roster": roles, "portal": portal}


def card_detail(*, principal: str | None, board: str, card_id: str, storage_root=None,
                allowed_projects: tuple[str, ...] = (), founder: bool = False) -> dict | None:
    """Read one Card only after resolving it through the caller's bound WorkItems."""
    channels = OneCreatorChannels(storage_root=storage_root, principal=principal,
                                  allowed_projects=allowed_projects,
                                  founder=founder or principal == "founder")
    if str(board) not in {value for value in (_board(item) for item in _visible_items(channels)) if value}:
        return None
    backlog.register_memory_space(unit_dir=channels.work_execution_unit_path)
    value = cards.get(card_id, board=board)
    return None if value.get("error") else value


def build(*, principal: str | None = None, storage_root=None,
          allowed_projects: tuple[str, ...] = (), founder: bool = False) -> dict:
    """Build a metadata-only snapshot; absent sources are never reported as empty."""
    # The private Backend receives a verified panel principal rather than an
    # MCP Contexture request.  Bind the same test-only request identity fields
    # explicitly; never fall back to a process-global founder identity.
    channels = OneCreatorChannels(storage_root=storage_root, principal=principal,
                                  allowed_projects=allowed_projects,
                                  founder=founder or principal == "founder")
    sources: dict[str, dict] = {}
    projects = _probe(sources, "projects", lambda: [row.model_dump(mode="json") for row in channels.project_repository.projects()])
    workitem_rows = _probe(sources, "workitems", lambda: _visible_items(channels))
    caller = channels.caller()
    team = _probe(sources, "team", lambda: _team(channels, include_drafts=caller.founder))
    goals = _probe(sources, "goals", lambda: [row.model_dump(mode="json") for row in channels.goal_repository.goals()])
    board_data = _probe(sources, "boards", lambda: _boards(channels, workitem_rows or []))
    board_rows = board_data[3] if board_data is not None else {}
    document = {"schema_version": 1, "generated_at": _now(), "generator": "cockpit/backend",
                "applied_intents": [],
                "sources": sources, "focus": {"main_thread": "", "week_top": [], "not_doing": []},
                "decision_queue": [], "work_pipeline": {"board": None, "cursor": 0, "ready": [],
                                                          "running": [], "blocked": [], "recent_events": []},
                "cost": {}, "opportunity": [],
                "health": {"components": [], "summary": {"total": 0, "red": 0, "critical_red": 0}},
                "infra": {"buckets": {}, "findings": []}, "learning": {"notebook": [], "resources": []},
                "projects": projects or [], "team": team if team else {"roster": []}}
    if goals is not None: document["goals"] = goals
    if workitem_rows is not None: document["workitems"] = _workitems(workitem_rows, board_rows)
    if board_data is not None:
        document["boards"], document["boards_detail"], document["pending"], _internal = board_data
        document["decision_queue"] = [{"id": str(row.get("request_id") or f"{row['board']}:{row['card']}"),
                                       "kind": "blocked", "severity": "high",
                                       "summary": row.get("question") or row.get("card_title") or "blocked",
                                       "board": row["board"], "evidence_ref": f"kanban://{row['board']}/{row['card']}",
                                       "action_ref": None, "guide": "Respond to the pending request."}
                                      for row in document["pending"]]
        all_cards = {name: [card for value in board_rows.values() for card in value["columns"][name]]
                     for name in ("ready", "running", "blocked")}
        all_events = [event for value in board_rows.values() for event in value["recent_events"]]
        document["work_pipeline"] = {"board": next(iter(board_rows), None),
                                     "cursor": max((event["id"] for event in all_events), default=0),
                                     **all_cards,
                                     "recent_events": sorted(all_events, key=lambda row: row["id"])[-50:]}
    draft_rows = ((team or {}).get("portal") or {}).get("drafts") or []
    if draft_rows:
        document.setdefault("decision_queue", []).extend({
            "id": row["draft_id"],
            "kind": "team-draft",
            "severity": "medium",
            "summary": row.get("title") or row.get("name") or "Team draft",
            "evidence_ref": f"oc-app://team-draft/{row['draft_id']}",
            "action_ref": None,
            "guide": "Review and decide this Team declaration proposal.",
            "draft_id": row["draft_id"],
        } for row in draft_rows)
    return document


__all__ = ["build", "card_detail"]
