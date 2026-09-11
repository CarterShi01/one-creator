"""Persistence boundary for Information events."""

from typing import Protocol, Self


class InformationRepository(Protocol):
    def put(self, event: dict) -> dict: ...
    def get(self, event_id: str) -> dict | None: ...
    def save(self, event: dict, *, expected_updated_at: str) -> dict: ...
    def list(self, stage: str = "", limit: int = 100) -> list[dict]: ...
    def counts(self) -> dict[str, int]: ...


class InformationOutgress(Protocol):
    """Local enqueue only; implementations must not perform network I/O."""
    def queue(self, *, event_id: str, channel: str, target: str, body: str,
              thread_ref: str = "", delivery_id: str = "") -> dict: ...


class InformationUnitOfWork(Protocol):
    """Atomic event/outbox ports, including the initial event read.

    Production supplies the SQL adapter. Memory tests supply an explicit
    snapshot/rollback implementation of this same port, never a fallback.
    Exit without successful explicit commit must discard both writes.
    """
    repository: InformationRepository
    outgress: InformationOutgress

    def __enter__(self) -> Self: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
    def __exit__(self, exc_type, exc, traceback) -> bool: ...


__all__ = ["InformationRepository", "InformationOutgress", "InformationUnitOfWork"]
