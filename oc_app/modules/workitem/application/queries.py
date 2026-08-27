"""Application read projections for the WorkItem aggregate.

Backlog graph traversal and Storage materialization are runtime facts, not
aggregate truth.  They are injected into this application service so the
projection can move without giving the domain a dependency on Runner/Backlog.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..domain.entities import WorkItem


_CONCERN_SOURCES = (("success", "success_criteria", None),
                    ("constraint", "constraints", None),
                    ("premise", "premises", "ask"),
                    ("not_this", "not_this", "ask"))


def open_concerns(item: WorkItem) -> list[dict[str, Any]]:
    """Return every unacknowledged concern that blocks acceptance.

    ``new`` is a human revision request rather than a failed original
    criterion, but both are unresolved decisions. Omitting it here would
    make the read projection disagree with the command-side acceptance gate.
    """

    return [{"index": index, "ref": entry.ref, "one_line": entry.one_line,
             "evidence_ref": entry.evidence_ref, "card_ref": entry.card_ref, "at": entry.at}
            for index, entry in enumerate(item.ledger)
            if entry.verdict in {"broken", "new"} and not entry.acked]


def concern_table(item: WorkItem) -> dict[str, Any]:
    """Project each original concern against its latest ledger verdict."""

    latest: dict[str, Any] = {}
    appeared: list[dict[str, Any]] = []
    for entry in item.ledger:
        value = entry.model_dump(mode="json")
        if entry.ref == "new":
            appeared.append(value)
        elif entry.ref not in latest or entry.at >= latest[entry.ref]["at"]:
            latest[entry.ref] = value
    rows: list[dict[str, Any]] = []
    for prefix, field, container in _CONCERN_SOURCES:
        holder: Any = item.ask if container else item
        values = getattr(holder, field, []) if holder is not None else []
        for index, text in enumerate(values):
            entry = latest.get(f"{prefix}:{index}", {})
            rows.append({"ref": f"{prefix}:{index}", "kind": prefix, "text": text,
                         "verdict": entry.get("verdict"), "one_line": entry.get("one_line"),
                         "evidence_ref": entry.get("evidence_ref"), "card_ref": entry.get("card_ref")})
    return {"concerns": rows, "surfaced": appeared,
            "unanswered": [row["ref"] for row in rows if row["verdict"] is None],
            "open_broken": open_concerns(item)}


def view_workitem(item: WorkItem, *, execution: Callable[[WorkItem], dict[str, Any]],
                  context_state: Callable[[WorkItem], dict[str, Any]]) -> dict[str, Any]:
    """Assemble the historical WorkItem view using host-supplied runtime facts."""

    return {"workitem": item.model_dump(mode="json"), "execution": execution(item),
            "context": context_state(item), "concerns": concern_table(item)}


def list_workitems(items: list[WorkItem]) -> dict[str, Any]:
    """Return the legacy stable WorkItem listing for a validated query scope."""

    # The old list store returns the persisted document, whose row key `ref`
    # is intentionally not part of every list item (unlike the single-item
    # view).  Preserve that wire contract at the projection boundary.
    rows = []
    for item in items:
        row = item.model_dump(mode="json")
        row.pop("ref", None)
        rows.append(row)
    rows.sort(key=lambda item: (str(item.get("updated_at") or ""), str(item.get("id") or "")),
              reverse=True)
    return {"items": rows, "errors": []}


__all__ = ["concern_table", "list_workitems", "open_concerns", "view_workitem"]
