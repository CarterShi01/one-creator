"""One wake per watch: do not ring the router again before it has answered.

Messages already reach Agents through the notification routes a deployment
configures. While a person's router is on duty, a burst of arrivals would ring
it once per Message. The router reads everything waiting in one ``inbox`` call,
so one ring is enough until it checks in again.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from .ports import AutomationRepository


class WakeGate(Protocol):
    """Decides whether one Message rings the recipient's Agents.

    Delivery's port; it moves to ``automation.delivery.api`` with the
    notifications code. Router implements it with :class:`RouterWakeGate`.
    """

    def publish(self, message: dict) -> dict: ...


@dataclass(frozen=True, slots=True)
class RouterWakeGate:
    deliver: Callable[[dict], dict]
    repository: AutomationRepository
    clock: Callable[[], str]

    def publish(self, message: dict) -> dict:
        recipient = str(message.get("recipient_ref") or "")
        seat = self.repository.seat(recipient) if recipient else None
        if seat is None or seat.get("state") != "on":
            return self.deliver(message)
        rung = seat.get("last_wake_at")
        heard = seat.get("last_check_in_at")
        if rung and (not heard or str(rung) > str(heard)):
            return {"attempted": 0, "accepted": 0, "deliveries": [], "coalesced": True}
        result = self.deliver(message)
        if int(result.get("accepted") or 0) > 0:
            now = self.clock()
            try:
                self.repository.save_seat({**seat, "last_wake_at": now})
            except Exception:
                # The ring went out; failing to note it only costs one extra ring.
                pass
        return result


__all__ = ["RouterWakeGate", "WakeGate"]
