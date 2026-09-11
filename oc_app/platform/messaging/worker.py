"""Small worker that delivers claimed Outbox messages with fencing."""

from __future__ import annotations

import asyncio

from .ports import MessageDispatcher, OutboxStore


class OutboxWorker:
    def __init__(
        self,
        *,
        worker_id: str,
        store: OutboxStore,
        dispatcher: MessageDispatcher,
        batch_size: int = 50,
    ) -> None:
        if not worker_id.strip() or batch_size <= 0:
            raise ValueError("worker_id and positive batch_size are required")
        self.worker_id = worker_id
        self.store = store
        self.dispatcher = dispatcher
        self.batch_size = batch_size

    async def run_once(self) -> tuple[int, int]:
        sent = 0
        failed = 0
        for message in self.store.claim(worker_id=self.worker_id, limit=self.batch_size):
            if not message.lease_token:
                raise RuntimeError("claimed message is missing its lease token")
            try:
                await self.dispatcher.publish(
                    message_id=message.message_id,
                    topic=message.topic,
                    payload=message.payload,
                )
            except Exception as error:
                self.store.release(
                    message_id=message.message_id,
                    worker_id=self.worker_id,
                    lease_token=message.lease_token,
                    error=f"{type(error).__name__}: {error}",
                )
                failed += 1
            else:
                self.store.mark_sent(message_id=message.message_id, worker_id=self.worker_id,
                                     lease_token=message.lease_token)
                sent += 1
        return sent, failed

    async def run(self, *, stop: asyncio.Event, poll_seconds: float = 1.0) -> None:
        if poll_seconds <= 0:
            raise ValueError("poll_seconds must be positive")
        while not stop.is_set():
            sent, failed = await self.run_once()
            if sent == 0 or failed:
                try:
                    await asyncio.wait_for(stop.wait(), timeout=poll_seconds)
                except asyncio.TimeoutError:
                    pass


__all__ = ["OutboxWorker"]
