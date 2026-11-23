"""Application-facing contracts for the instance address and update."""

from __future__ import annotations

from typing import Any, Protocol


class InstanceAddressAPI(Protocol):
    """How this OC is reached; a change is recorded and applied by the supervisor."""

    def status(self) -> dict[str, Any]: ...

    def change(self, public_host: str, acknowledge_mismatch: bool = False) -> dict[str, Any]: ...


class InstanceUpdateAPI(Protocol):
    """The installed version, the published one, and a recorded update request."""

    def status(self) -> dict[str, Any]: ...

    def request(self) -> dict[str, Any]: ...


__all__ = ["InstanceAddressAPI", "InstanceUpdateAPI"]
