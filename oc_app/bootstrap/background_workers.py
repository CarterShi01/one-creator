"""Composition factories for background worker Hosts."""

from __future__ import annotations

from ..modules.information.adapters import (
    FeishuInformationDispatcher, ObjectDbInformationRepository,
)
from ..modules.information.api import InformationActor
from ..modules.information.application import InformationApplication
from ..platform.messaging import OutboxWorker, SqliteMessageStore, utc_now
from ..platform.persistence.object_db import object_db_path


def build_information_delivery_worker(*, worker_id: str,
                                      batch_size: int) -> OutboxWorker:
    path = object_db_path()
    information = InformationApplication(
        repository=ObjectDbInformationRepository(path),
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
        store=SqliteMessageStore(path),
        dispatcher=FeishuInformationDispatcher(
            record_delivery=information.record_delivery,
        ),
        batch_size=batch_size,
    )


__all__ = ["build_information_delivery_worker"]
