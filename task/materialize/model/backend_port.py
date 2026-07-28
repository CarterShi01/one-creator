"""Task-owned requirements interface for execution backends."""

from dataclasses import dataclass
from typing import Any, Mapping, Optional, Protocol, Sequence


@dataclass(frozen=True)
class BackendSubmission:
    native_ref: str
    surface_ref: Optional[str] = None


@dataclass(frozen=True)
class BackendObservation:
    native_ref: str
    state: str
    cursor: Optional[str]
    evidence_refs: Sequence[str]


class TaskBackendPort(Protocol):
    """Implemented by Brain adapters; provider declarations remain in Infra."""

    backend_ref: str

    def submit(self, task: Mapping[str, Any], idempotency_key: str) -> BackendSubmission:
        ...

    def find_by_task_id(self, task_id: str) -> Optional[BackendSubmission]:
        ...

    def observe(self, native_ref: str, cursor: Optional[str] = None) -> BackendObservation:
        ...

    def cancel(self, native_ref: str, reason: Optional[str] = None) -> None:
        ...
