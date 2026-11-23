"""Create reliable delivery intents; a transport worker performs the send."""

from __future__ import annotations

import hashlib

from oc_app.platform.messaging import OutboxMessage, OutboxStore, utc_now


class ContentOutgressApplication:
    def __init__(self, store: OutboxStore, *, clock=utc_now) -> None:
        self.store = store
        self.clock = clock

    def queue(self, *, event_id: str, channel: str, target: str, body: str,
              thread_ref: str = "", delivery_id: str = "") -> dict:
        event_id = str(event_id or "").strip()
        channel = str(channel or "").strip().lower()
        target = str(target or "").strip()
        body = str(body or "").strip()
        thread_ref = str(thread_ref or "").strip()
        if not event_id or not channel or not target or not body:
            raise ValueError("event_id, channel, target and body are required")
        if len(body) > 20_000:
            raise ValueError("outgress body exceeds 20000 characters")
        if not delivery_id:
            digest = hashlib.sha256(
                "\0".join((event_id, channel, target, thread_ref, body)).encode()
            ).hexdigest()[:24]
            delivery_id = "delivery_" + digest
        message = OutboxMessage(
            message_id=delivery_id,
            topic=f"information.delivery.{channel}",
            payload={
                "event_id": event_id,
                "channel": channel,
                "target": target,
                "body": body,
                **({"thread_ref": thread_ref} if thread_ref else {}),
                "decided_by": "info-interaction-officer",
            },
            created_at=self.clock(),
        )
        created = self.store.append(message)
        return {
            "ok": True,
            "created": created,
            "delivery_id": delivery_id,
            "state": "queued",
            "ref": f"information-delivery://{delivery_id}",
        }


__all__ = ["ContentOutgressApplication"]
