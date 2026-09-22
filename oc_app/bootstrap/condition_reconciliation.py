"""Compose owner applications for scheduled Message conditions."""

from __future__ import annotations

from ..modules.account.adapters import users as account_users
from ..modules.account.adapters.sql_store import AccountStore
from ..modules.message import (
    BoundMessageSink, MessageActor, MessageApplication, ObjectDbMessageRepository,
)
from ..modules.notebook.adapters import MarkdownGitNotebook
from ..modules.notebook.application import NotebookApplication
from ..modules.notebook.messages import NotebookMessages
from ..modules.operations.learning_messages import (
    LearningObservabilityMessages,
)
from .message_integrations import configured_message_recipient_ref


def _sink(producer_id: str, actor_id: str, clock, *, storage_catalog=None, sql_runtime=None):
    from .storage import configure_storage
    _, runtime = configure_storage(catalog=storage_catalog, runtime=sql_runtime)
    accounts = AccountStore(factory=runtime.relational).adapter(account_users)
    application = MessageApplication(
        ObjectDbMessageRepository(factory=runtime.relational),
        actor=lambda: MessageActor(actor_id), clock=clock,
        principal_exists=lambda ref: bool(
            ref.startswith("principal://")
            and (row := accounts.get(ref.removeprefix("principal://")))
            and row.get("status") == "active"
        ),
    )
    return BoundMessageSink(
        application, producer_id, configured_message_recipient_ref, clock,
    )


def reconcile_learning_observability(*, stale: bool, observed_at: str,
                                     storage_catalog=None, sql_runtime=None) -> dict:
    clock = lambda: observed_at
    return LearningObservabilityMessages(
          _sink("operations.host-watchdog", "host-watchdog", clock,
              storage_catalog=storage_catalog, sql_runtime=sql_runtime),
    ).reconcile(stale=stale, observed_at=observed_at)


def reconcile_notebook_metadata(*, observed_at: str, storage_catalog=None, sql_runtime=None) -> dict:
    clock = lambda: observed_at
    metadata = NotebookApplication(MarkdownGitNotebook()).list_metadata(limit=10_000)
    return NotebookMessages(
          _sink("notebook.metadata", "condition-reconciler", clock,
              storage_catalog=storage_catalog, sql_runtime=sql_runtime),
    ).reconcile(metadata, observed_at=observed_at)


__all__ = ["reconcile_learning_observability", "reconcile_notebook_metadata"]
