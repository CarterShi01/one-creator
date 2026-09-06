"""Scheduled reconciliation for owner facts changed outside OC App requests."""

from __future__ import annotations

from datetime import datetime, timezone

from oc_app.modules.founder_communication.adapters import (
    BoundFounderSignalSink, ObjectDbFounderSignalRepository,
)
from oc_app.modules.founder_communication.api import FounderCommunicationActor
from oc_app.modules.founder_communication.application import FounderCommunicationApplication
from oc_app.modules.notebook.adapters import MarkdownGitNotebook
from oc_app.modules.notebook.application import NotebookApplication
from oc_app.modules.notebook.founder_signals import NotebookFounderSignals


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main(argv=None) -> int:
    application = FounderCommunicationApplication(
        ObjectDbFounderSignalRepository(),
        actor=lambda: FounderCommunicationActor("condition-reconciler", False),
        clock=_now,
    )
    sink = BoundFounderSignalSink(application, "notebook.metadata", _now)
    metadata = NotebookApplication(MarkdownGitNotebook()).list_metadata(limit=10_000)
    print(NotebookFounderSignals(sink).reconcile(metadata, observed_at=_now()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
