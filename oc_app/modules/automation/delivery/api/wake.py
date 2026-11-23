"""The wake port: whether one new Message rings the recipient's Agents.

Delivery owns the port; the Router implements it (``RouterWakeGate``) so that
while a router is on duty a burst of Messages rings it once. ``assembly`` puts
the gate in front of the Agent notification publisher.
"""

from __future__ import annotations

from typing import Protocol


class WakeGate(Protocol):
    def publish(self, message: dict) -> dict: ...


__all__ = ["WakeGate"]
