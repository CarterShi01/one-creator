#!/usr/bin/env python3
"""Condition reporters publish once, resolve on recovery, and do not carry raw facts."""

from __future__ import annotations

from oc_app.modules.notebook.founder_signals import NotebookFounderSignals
from oc_app.modules.operations.founder_signals import OperationsFounderSignals
from oc_app.modules.operations.learning_founder_signals import LearningObservabilityFounderSignals


class Sink:
    def __init__(self, producer: str) -> None:
        self.producer = producer
        self.rows: dict[str, dict] = {}

    def publish(self, **command):
        row = {**command, "producer_id": self.producer, "state": "open"}
        self.rows.setdefault(command["source_event_id"], row)
        return {"created": self.rows[command["source_event_id"]] is row, "signal": row}

    def open_for(self, *, signal_type, subject_ref):
        return tuple(row for row in self.rows.values() if row["state"] == "open"
                     and row["signal_type"] == signal_type and subject_ref in row["subject_refs"])

    def resolve(self, *, source_event_id, resolved_at=""):
        self.rows[source_event_id]["state"] = "resolved"
        return {"changed": True, "signal": self.rows[source_event_id]}

    def open(self, *, signal_type):
        return tuple(row for row in self.rows.values()
                     if row["state"] == "open" and row["signal_type"] == signal_type)


def main() -> None:
    now = "2026-09-06T03:00:00Z"
    notebook_sink = Sink("notebook.metadata")
    notebook = NotebookFounderSignals(notebook_sink)
    entries = {"entries": [{"path": f"inbox/{i}.md", "body": "secret"} for i in range(5)]}
    assert notebook.reconcile(entries, observed_at=now)["published"] == 1
    assert notebook.reconcile(entries, observed_at=now)["published"] == 0
    assert "secret" not in str(notebook_sink.rows)
    assert notebook.reconcile({"entries": []}, observed_at=now)["resolved"] == 1

    operations_sink = Sink("operations.health")
    operations = OperationsFounderSignals(operations_sink)
    resources = [{"name": "database", "recovery": {"how": "restart from runbook"}}]
    assert operations.reconcile_components(
        resources, {"database": {"state": "red", "detail": "credential=secret"}},
        observed_at=now,
    )["published"] == 1
    assert "credential=secret" not in str(operations_sink.rows)
    assert operations.reconcile_components(
        resources, {"database": {"state": "unknown"}}, observed_at=now,
    )["resolved"] == 0
    assert operations.reconcile_components(
        resources, {"database": {"state": "ok"}}, observed_at=now,
    )["resolved"] == 1

    learning_sink = Sink("operations.host-watchdog")
    learning = LearningObservabilityFounderSignals(learning_sink)
    assert learning.reconcile(stale=True, observed_at=now)["published"] == 1
    assert learning.reconcile(stale=False, observed_at=now)["resolved"] == 1
    print("FounderSignal producer checks: PASS")


if __name__ == "__main__":
    main()
