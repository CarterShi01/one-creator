"""Composition factories for background worker Hosts."""

from __future__ import annotations

from ..modules.information.adapters import (
    FeishuInformationDispatcher, ObjectDbInformationRepository,
)
from ..modules.information.api import InformationActor
from ..modules.information.application import InformationApplication
from ..platform.messaging import OutboxWorker, SqliteMessageStore, utc_now
from .storage import configure_storage


def build_information_delivery_worker(*, worker_id: str,
                                      batch_size: int, storage_root=None,
                                      storage_catalog=None, sql_runtime=None) -> OutboxWorker:
    _, runtime = configure_storage(storage_root=storage_root, catalog=storage_catalog, runtime=sql_runtime)
    information = InformationApplication(
        repository=ObjectDbInformationRepository(factory=runtime.relational),
        ingress=None,
        outgress=None,
        actor=lambda: InformationActor(
            principal_id="information-delivery-worker",
            permissions=frozenset({"information.manage"}),
        ),
        clock=utc_now,
    )
    return OutboxWorker(
        worker_id=worker_id,
        store=SqliteMessageStore(factory=runtime.relational),
        dispatcher=FeishuInformationDispatcher(
            record_delivery=information.record_delivery,
        ),
        batch_size=batch_size,
    )


__all__ = ["build_information_delivery_worker"]
