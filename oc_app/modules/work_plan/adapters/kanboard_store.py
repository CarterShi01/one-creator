"""PlanStore implementation over the existing Kanboard Card primitives."""

from __future__ import annotations

from collections.abc import Callable

from . import backlog, cards, graph


class KanboardPlanStore:
    def __init__(self, *, unit_path: Callable[..., object]) -> None:
        self._unit_path = unit_path

    def configure(self) -> None:
        backlog.register_memory_space(unit_dir=self._unit_path)

    def get(self, card_id: str, *, board: str) -> dict:
        return cards.get(card_id, board=board)

    def list_cards(self, *, board: str, status: str | None, limit: int) -> list[dict]:
        envelope = cards.list_cards(board=board, status=status, limit=limit)
        return list(envelope.get("cards") or [])

    def reassign(self, card_id: str, assignee: str, *, board: str) -> dict:
        return cards.reassign(card_id, assignee, board=board)

    def subgraph(self, card_id: str, *, board: str, limit: int) -> dict:
        return cards.subgraph(card_id, board=board, limit=limit)

    def write_graph(
        self,
        root_id: str,
        children: list[dict],
        *,
        board: str,
        root_assignee: str | None,
        mode: str,
        workflow: str | None,
    ) -> dict:
        return graph.write_graph(
            root_id,
            children,
            board=board,
            root_assignee=root_assignee,
            mode=mode,
            workflow=workflow,
        )

    def set_status(self, card_id: str, status: str, *, board: str) -> dict:
        return cards.set_status(card_id, status, board=board)

    def raw_card(self, project: str, unit: str, card_id: str) -> dict:
        return backlog.get_card(project, unit, card_id)

    def raw_cards(self, project: str, unit: str, *, include_archive: bool) -> list[dict]:
        return backlog.list_cards(project, unit, include_archive=include_archive)

    def ready_cards(self, project: str, unit: str) -> list[dict]:
        return backlog.ready_cards(project, unit)

    def archive_card(self, project: str, unit: str, card_id: str) -> dict:
        return backlog.archive_card(project, unit, card_id)

    def comments(self, board: str, card_id: str) -> list[dict]:
        return backlog.comments(board, card_id)

    def add_comment(self, board: str, card_id: str, body: str, author: str) -> dict:
        return backlog.add_comment(board, card_id, body, author)

    def set_sections(self, board: str, card_id: str, sections: dict) -> dict:
        return backlog.set_sections(board, card_id, sections)

    def annotate(self, card_id: str, **values: object) -> bool:
        return backlog.annotate(card_id, **values)

    def board_known(self, board: str) -> bool:
        return cards.board_known(board)

    def ensure_board(self, board: str) -> dict:
        return cards.ensure_board(board)

    def create_card(self, title: str, *, assignee: str | None, body: str,
                    board: str, created_by: str, idempotency_key: str) -> dict:
        return cards.create(
            title, assignee=assignee, body=body, board=board,
            created_by=created_by, idempotency_key=idempotency_key, triage=True,
        )

    def find_by_created_by(self, marker: str, *, board: str,
                           include_archived: bool = True) -> list[dict]:
        project, unit = cards._split(board)
        ready = {row["id"] for row in backlog.ready_cards(project, unit)}
        rows = []
        for card in backlog.list_cards(project, unit, include_archive=include_archived):
            if cards.created_by_of(card) != marker:
                continue
            rows.append({
                "id": card.get("id"), "title": card.get("title"),
                "assignee": cards._assignee(card),
                "status": cards._status_of(card, ready), "board": board,
            })
        return rows


__all__ = ["KanboardPlanStore"]
