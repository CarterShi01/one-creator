"""One Message per event received from outside, for whoever let it in.

Sources is one of the Inbox's producers: it writes through the ``MessageSink``
port like any other module (producer ``information.ingress``, addressed to the
caller). OC does not judge the event; whoever reads the Message does.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ...api.producer import MessageSink


@dataclass(frozen=True, slots=True)
class EventNotice:
    sink: MessageSink
    clock: Callable[[], str]

    def __call__(self, event: dict) -> object:
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        said = next((str(payload[key]).strip() for key in ("text", "title", "subject", "url")
                     if isinstance(payload.get(key), str) and payload[key].strip()), "")
        said = " ".join(said.split())[:160]
        source = str(event.get("source") or "外部")
        return self.sink.publish(
            source_event_key=f"event:{event['event_id']}",
            message_type="information.event.received",
            summary=f"{source}：{said}" if said else f"{source} 发来一条消息",
            instruction="", subject_refs=(f"information://event/{event['event_id']}",),
            occurred_at=str(event.get("received_at") or event.get("created_at") or self.clock()),
        )


#: The producer id the notice's sink is bound to.
EVENT_NOTICE_PRODUCER = "information.ingress"

__all__ = ["EVENT_NOTICE_PRODUCER", "EventNotice"]
