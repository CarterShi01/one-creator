"""Fail-soft Cockpit projections composed only from public module APIs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from oc_app.modules.execution.api import ExecutionAPI
from oc_app.modules.goal.api import GoalAPI
from oc_app.modules.project.api import ProjectAPI
from oc_app.modules.team.api import TeamAPI
from oc_app.modules.work_plan.api import WorkPlanAPI
from oc_app.modules.workitem.api import WorkItemAPI

from .api import CockpitActor


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _probe(sources: dict, name: str, call):
    try:
        value = call()
    except Exception as error:
        sources[name] = {"ok": False, "fetched_at": _now(), "error": type(error).__name__}
        return None
    sources[name] = {"ok": True, "fetched_at": _now(), "error": None}
    return value


def _board(item: dict) -> str | None:
    value = str((item.get("runtime") or {}).get("board_ref") or "")
    return value.removeprefix("kanban://") if value.startswith("kanban://") else None


def _visible(items: list[dict], actor: CockpitActor) -> list[dict]:
    rows = []
    for item in items:
        project = str(item.get("project_ref") or "").removeprefix("project://")
        owner = str(item.get("created_by_ref") or "").removeprefix("principal://")
        if actor.founder or (project in actor.allowed_projects and owner == actor.principal_id):
            rows.append(item)
    return rows


def _team(team_api: TeamAPI, include_drafts: bool) -> dict:
    roles = team_api.list_roster()["roles"]
    resources = team_api.list_resources()["resources"]
    role_rows = [{"name": row["name"], "division": row.get("division"),
                  "hand": row.get("hand"), "project": row.get("project"),
                  "is_orchestrator": row.get("is_orchestrator") is True,
                  "does": row.get("description") or "",
                  "resources": {"skill": row.get("skills") or [],
                                "mcp": row.get("mcp") or row.get("connectors") or [],
                                "cc-plugin": row.get("plugins") or []}} for row in roles]
    consumers: dict[tuple[str, str], list[str]] = {}
    for role in role_rows:
        for kind, names in role["resources"].items():
            for name in names:
                consumers.setdefault((kind, name), []).append(role["name"])
    resource_rows = [{**row, "consumers": sorted(consumers.get(
        (str(row.get("kind") or ""), str(row.get("name") or "")), [])),
        "consumers_inherited": []} for row in resources]
    drafts = []
    if include_drafts:
        try:
            drafts = team_api.list_drafts("pending").get("drafts") or []
        except Exception:
            drafts = []
    by_kind: dict[str, int] = {}
    for row in resource_rows:
        kind = str(row.get("kind") or "")
        by_kind[kind] = by_kind.get(kind, 0) + 1
    portal = {"stats": {"roles": len(role_rows), "resources": len(resource_rows),
                         "by_kind": by_kind, "marketplaces": 0,
                         "pending_drafts": len(drafts)},
              "roles": role_rows, "resources": resource_rows, "drafts": drafts,
              "health": {"orphans": [row.get("name") for row in resource_rows
                                      if not row.get("consumers")],
                         "thin_roles": [], "no_desc": [], "dup_desc": []}}
    return {"roster": roles, "portal": portal}


@dataclass(slots=True)
class CockpitQueryApplication:
    project_api: ProjectAPI
    goal_api: GoalAPI
    workitem_api: WorkItemAPI
    work_plan_api: WorkPlanAPI
    execution_api: ExecutionAPI
    team_api: TeamAPI

    def card_detail(self, board: str, card_id: str, actor: CockpitActor) -> dict | None:
        items = _visible(self.workitem_api.list_workitems().get("workitems") or [], actor)
        if board not in {value for value in (_board(item) for item in items) if value}:
            return None
        value = self.work_plan_api.card_context(card_id, board)
        return None if value.get("error") else value

    def snapshot(self, actor: CockpitActor) -> dict:
        sources: dict[str, dict] = {}
        projects = _probe(sources, "projects", lambda: self.project_api.list_projects()["projects"])
        goals = _probe(sources, "goals", lambda: self.goal_api.list_goals()["goals"])
        items = _probe(sources, "workitems", lambda: _visible(
            self.workitem_api.list_workitems().get("workitems") or [], actor))
        team = _probe(sources, "team", lambda: _team(self.team_api, actor.founder))
        boards, board_details, pending_rows, board_internal = {}, [], [], {}
        if items is not None:
            for item in items:
                board = _board(item)
                if not board:
                    continue
                try:
                    cards = self.work_plan_api.board_summary(board, limit=500).get("cards") or []
                    events = self.execution_api.work_changes(board=board, limit=50).get("events") or []
                    pending = self.execution_api.pending_work(board=board, limit=200).get("pending") or []
                except Exception:
                    continue
                columns = {name: [] for name in ("triage", "todo", "ready", "running", "blocked", "done")}
                unknown = []
                for card in cards:
                    status = str(card.get("status") or "unknown")
                    brief = {"id": str(card.get("id") or ""), "title": str(card.get("title") or ""),
                             "assignee": card.get("assignee"), "status": status,
                             "run_id": card.get("run_id"), "lease": None}
                    (columns[status] if status in columns else unknown).append(brief)
                projected_events = [{"id": int(event.get("id") or 0),
                                     "card": str(event.get("card") or ""),
                                     "kind": str(event.get("kind") or "unknown"),
                                     "created_at": event.get("created_at")} for event in events]
                flags = {name: len(cards) >= 500 for name in columns}
                boards[board] = {"running": [row["id"] for row in columns["running"]],
                                 "blocked": [row["id"] for row in columns["blocked"]],
                                 "ready": [row["id"] for row in columns["ready"]],
                                 "oldest_blocked_at": None,
                                 "last_move_at": projected_events[-1]["created_at"] if projected_events else None}
                board_details.append({"board": board,
                                      "cursor": projected_events[-1]["id"] if projected_events else 0,
                                      "columns": columns, "truncated": flags,
                                      "recent_events": projected_events})
                board_internal[board] = {"columns": {**columns, "unknown": unknown},
                                         "truncated": flags, "recent_events": projected_events}
                pending_rows.extend(pending)
        sources["boards"] = {"ok": True, "fetched_at": _now(), "error": None}
        document = {"schema_version": 1, "generated_at": _now(), "generator": "cockpit/query-api",
                    "applied_intents": [], "sources": sources,
                    "focus": {"main_thread": "", "week_top": [], "not_doing": []},
                    "decision_queue": [],
                    "work_pipeline": {"board": None, "cursor": 0, "ready": [],
                                      "running": [], "blocked": [], "recent_events": []},
                    "cost": {}, "opportunity": [],
                    "health": {"components": [], "summary": {"total": 0, "red": 0, "critical_red": 0}},
                    "infra": {"buckets": {}, "findings": []},
                    "learning": {"notebook": [], "resources": []},
                    "projects": projects or [], "goals": goals or [],
                    "team": team or {"roster": []}, "workitems": items or [],
                    "boards": boards, "boards_detail": board_details, "pending": pending_rows}
        document["decision_queue"] = [{"id": str(row.get("request_id") or f"{row.get('board')}:{row.get('card')}"),
                                       "kind": "blocked", "severity": "high",
                                       "summary": row.get("question") or row.get("card_title") or "blocked",
                                       "board": row.get("board"),
                                       "evidence_ref": f"kanban://{row.get('board')}/{row.get('card')}",
                                       "action_ref": None,
                                       "guide": "Respond to the pending request."} for row in pending_rows]
        return document


__all__ = ["CockpitQueryApplication"]
