"""Which hosting computers hold a wake connection right now (ADR 0173).

The registry lives in the serving process and is the source of a wake-connected
computer's online state. It knows nothing about transports: the wake stream
reports a connection opening and closing, and Work reads whether one is open.
"""

from __future__ import annotations

import threading

Key = tuple[str, str, str]


def _key(principal: object, client_id: object, machine: object) -> Key:
    return (str(principal or ""), str(client_id or ""), str(machine or ""))


class HostingConnections:
    """Thread-safe count of open wake connections per (person, credential, machine)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._open: dict[Key, int] = {}

    def opened(self, principal: str, client_id: str, machine: str) -> bool:
        """Record one more connection; true when the computer was not connected before."""

        key = _key(principal, client_id, machine)
        with self._lock:
            count = self._open.get(key, 0)
            self._open[key] = count + 1
            return count == 0

    def closed(self, principal: str, client_id: str, machine: str) -> bool:
        """Record one connection fewer; true when the computer has none left."""

        key = _key(principal, client_id, machine)
        with self._lock:
            count = self._open.get(key, 0)
            if count <= 1:
                self._open.pop(key, None)
                return count == 1
            self._open[key] = count - 1
            return False

    def connected(self, principal: object, client_id: object, machine: object) -> bool:
        with self._lock:
            return self._open.get(_key(principal, client_id, machine), 0) > 0


__all__ = ["HostingConnections"]
