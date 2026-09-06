"""Consume the Information Outbox and deliver through platform adapters."""

from __future__ import annotations

import asyncio
import os
import signal
import socket

from oc_app.modules.information.adapters import (
    FeishuInformationDispatcher, ObjectDbInformationRepository,
)
from oc_app.modules.information.api import InformationActor
from oc_app.modules.information.application import InformationApplication
from oc_app.platform.messaging import OutboxWorker, SqliteMessageStore
from oc_app.platform.messaging import utc_now
from oc_app.platform.persistence.object_db import object_db_path


async def run() -> None:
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
    store = SqliteMessageStore(path)
    dispatcher = FeishuInformationDispatcher(
        record_delivery=information.record_delivery,
    )
    worker = OutboxWorker(
        worker_id="information-delivery@" + socket.gethostname(),
        store=store,
        dispatcher=dispatcher,
        batch_size=int(os.environ.get("OC_INFORMATION_DELIVERY_BATCH", "20")),
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for name in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(name, stop.set)
    await worker.run(
        stop=stop,
        poll_seconds=float(os.environ.get("OC_INFORMATION_DELIVERY_POLL_SECONDS", "1")),
    )


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
