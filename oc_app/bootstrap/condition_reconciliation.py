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


def _sink(producer_id: str, actor_id: str, clock, *, storage_catalog=None, sql_runtime=None):
    from .storage import configure_storage
    _, runtime = configure_storage(catalog=storage_catalog, runtime=sql_runtime)
    application = FounderCommunicationApplication(
        ObjectDbFounderSignalRepository(factory=runtime.relational),
        actor=lambda: FounderCommunicationActor(actor_id, False),
        clock=clock,
    )
    return BoundFounderSignalSink(application, producer_id, clock)


def reconcile_learning_observability(*, stale: bool, observed_at: str,
                                     storage_catalog=None, sql_runtime=None) -> dict:
    clock = lambda: observed_at
    return LearningObservabilityFounderSignals(
          _sink("operations.host-watchdog", "host-watchdog", clock,
              storage_catalog=storage_catalog, sql_runtime=sql_runtime),
    ).reconcile(stale=stale, observed_at=observed_at)


def reconcile_notebook_metadata(*, observed_at: str, storage_catalog=None, sql_runtime=None) -> dict:
    clock = lambda: observed_at
    metadata = NotebookApplication(MarkdownGitNotebook()).list_metadata(limit=10_000)
    return NotebookFounderSignals(
          _sink("notebook.metadata", "condition-reconciler", clock,
              storage_catalog=storage_catalog, sql_runtime=sql_runtime),
    ).reconcile(metadata, observed_at=observed_at)


__all__ = ["reconcile_learning_observability", "reconcile_notebook_metadata"]
