"""Deterministic Notebook backlog condition for Founder Communication."""

from __future__ import annotations

from dataclasses import dataclass

from oc_app.modules.founder_communication.application import FounderSignalSink


INBOX_THRESHOLD = 5
_SUBJECT = "notebook://inbox"


@dataclass(frozen=True, slots=True)
class NotebookFounderSignals:
    sink: FounderSignalSink

    def reconcile(self, metadata: dict, *, observed_at: str) -> dict:
        entries = metadata.get("entries") if isinstance(metadata, dict) else None
        if not isinstance(entries, list):
            raise ValueError("Notebook metadata is unavailable")
        pending = sum(
            1 for row in entries if isinstance(row, dict)
            and str(row.get("path") or "").startswith("inbox/")
        )
        open_rows = self.sink.open_for(
            signal_type="notebook.inbox.backlog", subject_ref=_SUBJECT,
        )
        if pending >= INBOX_THRESHOLD:
            if open_rows:
                return {"pending": pending, "published": 0, "resolved": 0}
            self.sink.publish(
                source_event_id=f"inbox-backlog:{observed_at}",
                signal_type="notebook.inbox.backlog",
                summary=f"笔记收件箱积压 {pending} 条，尚未归档",
                guide="交给 Notebook 园丁归档，或进入 Notebook 自行整理。",
                evidence_ref={"label": "Notebook inbox", "href": _SUBJECT},
                action_ref={"label": "去助理整理", "href": "/?v=assistant&assistant=chat"},
                subject_refs=(_SUBJECT,),
                occurred_at=observed_at,
            )
            return {"pending": pending, "published": 1, "resolved": 0}
        for row in open_rows:
            self.sink.resolve(
                source_event_id=str(row["source_event_id"]), resolved_at=observed_at,
            )
        return {"pending": pending, "published": 0, "resolved": len(open_rows)}


__all__ = ["INBOX_THRESHOLD", "NotebookFounderSignals"]
