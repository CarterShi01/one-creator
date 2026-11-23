"""Compose owner applications for scheduled Message conditions."""

from __future__ import annotations

from ..modules.account.adapters import users as account_users
from ..modules.account.adapters.sql_store import AccountStore
from ..modules.automation.assembly import standalone_sink
from ..modules.system.health.application.learning_messages import (
    LearningObservabilityMessages,
)


def _sink(producer_id: str, clock, *, storage_catalog=None, sql_runtime=None):
    from .storage import configure_storage
    _, runtime = configure_storage(catalog=storage_catalog, runtime=sql_runtime)
    accounts = AccountStore(factory=runtime.relational).adapter(account_users)
    return standalone_sink(
        producer_id, runtime.relational, clock,
        lambda ref: bool(
            ref.startswith("principal://")
            and (row := accounts.get(ref.removeprefix("principal://")))
            and row.get("status") == "active"
        ),
    )


def reconcile_learning_observability(*, stale: bool, observed_at: str,
                                     storage_catalog=None, sql_runtime=None) -> dict:
    clock = lambda: observed_at
    return LearningObservabilityMessages(
        _sink("operations.host-watchdog", clock,
              storage_catalog=storage_catalog, sql_runtime=sql_runtime),
    ).reconcile(stale=stale, observed_at=observed_at)


__all__ = ["reconcile_learning_observability"]
