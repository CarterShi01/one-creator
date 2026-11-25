"""One wake per watch: do not ring the router again before it has answered.

Messages already reach Agents through the notification routes a deployment
configures. While a person's router is on duty, a burst of arrivals would ring
it once per Message. The router reads everything waiting in one ``inbox`` call,
so one ring is enough until it checks in again.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ...delivery.api import WakeGate
from ..domain import ROUTER_GRACE_SECONDS, parse_time, seat_health
from .ports import AutomationRepository

#: Pushes held back per person while their router is on duty.
_MAX_DEFERRED = 200


@dataclass(frozen=True, slots=True)
class RouterWakeGate(WakeGate):
    """Implements Delivery's ``WakeGate`` port for a person's router seat."""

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


@dataclass(frozen=True, slots=True)
class RouterPushGate:
    """Hold a person's browser push while their router is on duty.

    The router gets the first ten minutes with a non-urgent item and tells the
    person itself when it matters, so pushing at once would tell them twice.
    Held pushes are released by ``release_due`` (run by the dispatch sweeper
    that already runs in the serving process) when the item still waits for
    the person after the grace time, or at once when the router leaves duty.
    """

    deliver: Callable[[dict], dict]
    repository: AutomationRepository
    clock: Callable[[], str]

    def publish(self, message: dict) -> dict:
        recipient = str(message.get("recipient_ref") or "")
        seat = self.repository.seat(recipient) if recipient else None
        now = self.clock()
        if (seat is None or str(message.get("priority")) == "urgent"
                or seat_health(seat, now=now) != "on"):
            return self.deliver(message)
        held = [*list(seat.get("deferred_push") or []), {"message": message, "at": now}]
        try:
            self.repository.save_seat({**seat, "deferred_push": held[-_MAX_DEFERRED:]})
        except Exception:
            return self.deliver(message)  # never lose a push because a note failed
        return {"attempted": 0, "delivered": 0, "deferred": True}

    def release_due(self, still_waiting: Callable[[dict], bool]) -> int:
        """Push what still waits for its person after the grace time; drop the rest."""

        now = self.clock()
        released = 0
        for seat in self.repository.seats_with_deferred():
            on_duty = seat_health(seat, now=now) == "on"
            keep = []
            for entry in seat.get("deferred_push") or []:
                age = (parse_time(now) - parse_time(entry["at"])).total_seconds()
                if on_duty and age < ROUTER_GRACE_SECONDS:
                    keep.append(entry)
                    continue
                if still_waiting(entry["message"]):
                    try:
                        self.deliver(entry["message"])
                        released += 1
                    except Exception:
                        pass
            if len(keep) != len(seat.get("deferred_push") or []):
                try:
                    self.repository.save_seat({**seat, "deferred_push": keep})
                except Exception:
                    pass
        return released


__all__ = ["RouterPushGate", "RouterWakeGate"]
