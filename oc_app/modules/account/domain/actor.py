"""Request identity facts used by Account policies."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AccountActor:
    principal_id: str
    founder: bool = False


__all__ = ["AccountActor"]
