"""Compose owner applications for scheduled FounderSignal conditions."""

from __future__ import annotations

from ..modules.founder_communication.adapters import (
    BoundFounderSignalSink, ObjectDbFounderSignalRepository,
)
from ..modules.founder_communication.api import FounderCommunicationActor
from ..modules.founder_communication.application import FounderCommunicationApplication
from ..modules.notebook.adapters import MarkdownGitNotebook
from ..modules.notebook.application import NotebookApplication
from ..modules.notebook.founder_signals import NotebookFounderSignals
from ..modules.operations.learning_founder_signals import (
    LearningObservabilityFounderSignals,
)


def _sink(producer_id: str, actor_id: str, clock):
    application = FounderCommunicationApplication(
        ObjectDbFounderSignalRepository(),
        actor=lambda: FounderCommunicationActor(actor_id, False),
        clock=clock,
    )
    return BoundFounderSignalSink(application, producer_id, clock)


def reconcile_learning_observability(*, stale: bool, observed_at: str) -> dict:
    clock = lambda: observed_at
    return LearningObservabilityFounderSignals(
        _sink("operations.host-watchdog", "host-watchdog", clock),
    ).reconcile(stale=stale, observed_at=observed_at)


def reconcile_notebook_metadata(*, observed_at: str) -> dict:
    clock = lambda: observed_at
    metadata = NotebookApplication(MarkdownGitNotebook()).list_metadata(limit=10_000)
    return NotebookFounderSignals(
        _sink("notebook.metadata", "condition-reconciler", clock),
    ).reconcile(metadata, observed_at=observed_at)


__all__ = ["reconcile_learning_observability", "reconcile_notebook_metadata"]
