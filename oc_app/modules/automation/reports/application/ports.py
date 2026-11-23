"""Narrow outbound ports for one persistent Agent provider."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


#: Resolves one reported result ref through its owner's read gate; raises when
#: the ref is unknown or not readable by the reporter. Built by ``assembly``.
ResultRefCheck = Callable[[str], None]


class ResidentProviderDescriptor(Protocol):
    provider_ref: str
    async def describe(self) -> dict: ...


class ResidentAutomationBackend(Protocol):
    provider_ref: str
    async def list_definitions(self) -> dict: ...
    async def get_definition(self, external_id: str) -> dict: ...
    async def list_runs(self, external_id: str, offset: int = 0,
                        limit: int = 50) -> dict: ...
    async def get_run(self, external_id: str, run_external_id: str) -> dict: ...
    async def get_run_output(self, external_id: str, run_external_id: str,
                             byte_budget: int = 262_144) -> dict: ...


@dataclass(frozen=True, slots=True)
class ResidentProviderRegistration:
    descriptor: ResidentProviderDescriptor
    automations: ResidentAutomationBackend | None = None


__all__ = [
    "ResidentAutomationBackend",
    "ResidentProviderDescriptor", "ResidentProviderRegistration", "ResultRefCheck",
]
