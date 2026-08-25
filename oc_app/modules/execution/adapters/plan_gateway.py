"""Execution adapter's access to Card authority through WorkPlanAPI only."""

from __future__ import annotations

from oc_app.modules.work_plan.api import WorkPlanAPI
from ..domain import parse_board


_API: WorkPlanAPI | None = None
_STATUS = {
    "triage": "triage", "to do": "todo", "in progress": "running",
    "blocked": "blocked", "done": "done", "archived": "archived",
}
_MARKER = "<!-- oc:created_by="


def configure(api: WorkPlanAPI) -> None:
    global _API
    _API = api


def _api() -> WorkPlanAPI:
    if _API is None:
        raise RuntimeError("Execution WorkPlanAPI gateway is not configured")
    return _API


def register_memory_space(**_facts) -> None: pass
def _split(board): return parse_board(board)
def get(task_id, board=None, db_path=None):
    del db_path
    return _api().card_context(str(task_id), str(board))
def get_card(project, unit, card_id): return _api().raw_card(project, unit, str(card_id))
def list_cards(project=None, unit=None, include_archive=False, *, status=None, board=None, limit=50, **_facts):
    if board is not None:
        return _api().board_summary(str(board), status=status, limit=limit)
    return _api().raw_cards(str(project), str(unit), include_archive=include_archive)
def ready_cards(project, unit): return _api().ready_cards(project, unit)
def blocked_cards(board=None, db_path=None, limit=200):
    del db_path
    return _api().board_summary(str(board), status="blocked", limit=limit)["cards"]
def subgraph(root_id, board=None, db_path=None, limit=1000, conn=None):
    del db_path, conn
    return _api().card_subgraph(str(root_id), str(board), limit)
def set_status(task_id, status, board=None): return _api().set_card_status(str(task_id), status, board=str(board))
def archive_card(project, unit, card_id): return _api().archive_card(project, unit, str(card_id))
def comments(board, card_id): return _api().comments(board, str(card_id))
def add_comment(board, card_id, body, author="oc"): return _api().add_comment(board, str(card_id), body, author)
def set_sections(board, card_id, sections): return _api().set_sections(board, str(card_id), sections)
def annotate(card_id, *, board, **values): return _api().annotate(str(card_id), board=board, **values)
def board_known(board): return _api().board_known(str(board))


def _status_of(card, ready_ids):
    if card.get("id") in ready_ids:
        return "ready"
    return _STATUS.get(str(card.get("status") or "").strip().lower(), "unknown")


def _assignee(card):
    raw = card.get("assignee")
    if isinstance(raw, (list, tuple)):
        return str(raw[0]) if raw else None
    value = str(raw).strip() if raw is not None else ""
    return value or None


def created_by_of(card):
    text = (card.get("sections") or {}).get("DESCRIPTION") or ""
    if _MARKER not in text:
        return None
    return text.split(_MARKER, 1)[1].split("-->", 1)[0].strip() or None


__all__ = ["configure"]
