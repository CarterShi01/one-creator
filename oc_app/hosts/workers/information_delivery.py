"""Consume the Information Outbox and deliver through platform adapters."""

from __future__ import annotations

import asyncio
import os
import signal
import socket

from oc_app.bootstrap.background_workers import build_information_delivery_worker
from oc_app.bootstrap.storage import configure_storage


async def run() -> None:
    catalog, runtime = configure_storage()
    runtime.check()
    worker = build_information_delivery_worker(
        worker_id="information-delivery@" + socket.gethostname(),
        batch_size=int(os.environ.get("OC_INFORMATION_DELIVERY_BATCH", "20")),
        storage_catalog=catalog, sql_runtime=runtime,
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
