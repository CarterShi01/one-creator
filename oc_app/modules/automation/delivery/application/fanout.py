"""One new Message, every delivery channel: browser push, then Agent wake-ups."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class NotificationFanout:
    publishers: tuple[Callable[[dict], dict], ...]

    def publish(self, message: dict) -> dict:
        results = []
        for publisher in self.publishers:
            try:
                results.append(publisher(message))
            except Exception:
                results.append({"error": "notification-observer-failed"})
        return {"publishers": results}


__all__ = ["NotificationFanout"]
