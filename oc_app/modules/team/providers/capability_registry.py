"""Assembly-time registry for thin capability execution adapters."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable


RunCheck = Callable[[Path, dict], dict]


@dataclass(frozen=True, slots=True)
class CapabilityCheckerAdapter:
    checker_id: str
    label: str
    purpose: str
    version: str
    input_kinds: frozenset[str]
    run: RunCheck
    status: Callable[[], str] = lambda: "ready"
    maturity: str = "upstream"

    def descriptor(self) -> dict:
        return {
            "id": self.checker_id, "label": self.label, "kind": "cli",
            "status": self.status(), "purpose": self.purpose,
            "version": self.version, "operations": ["capability.check"],
            "input_kinds": sorted(self.input_kinds), "target_runtime": "isolated-bundle",
            "mode": "sync", "supports_cancel": False, "supports_resume": False,
            "maturity": self.maturity, "authority_ceiling": "evidence",
        }


class CapabilityCheckerRegistry:
    def __init__(self) -> None:
        self._adapters: list[CapabilityCheckerAdapter] = []

    def register(self, adapter: CapabilityCheckerAdapter) -> None:
        if any(current.checker_id == adapter.checker_id for current in self._adapters):
            raise ValueError(f"duplicate capability checker: {adapter.checker_id}")
        self._adapters.append(adapter)

    def descriptors(self) -> list[dict]:
        return [adapter.descriptor() for adapter in self._adapters]

    def applicable(self, kind: str) -> list[CapabilityCheckerAdapter]:
        return [adapter for adapter in self._adapters
                if "any" in adapter.input_kinds or kind in adapter.input_kinds]


@dataclass(frozen=True, slots=True)
class CapabilityExecutionAdapter:
    """Thin durable-run contract over an MCP, HTTP, SDK, or native provider."""

    provider_id: str
    label: str
    version: str
    operations: frozenset[str]
    input_kinds: frozenset[str]
    target_runtime: str
    start: Callable[[dict], dict]
    status: Callable[[str], dict]
    result: Callable[[str], dict]
    cancel: Callable[[str], dict] | None = None
    resume: Callable[[str], dict] | None = None
    availability: Callable[[], str] = lambda: "ready"
    authority_ceiling: str = "evidence"

    def descriptor(self) -> dict:
        return {"id": self.provider_id, "name": self.provider_id,
                "label": self.label, "kind": "execution-provider",
                "status": self.availability(), "version": self.version,
                "operations": sorted(self.operations),
                "capabilities": sorted(self.operations),
                "input_kinds": sorted(self.input_kinds),
                "target_runtime": self.target_runtime, "mode": "async",
                "supports_cancel": self.cancel is not None,
                "supports_resume": self.resume is not None,
                "authority_ceiling": self.authority_ceiling,
                "scheduler": "external", "scheduler_available": False,
                "adopt_exposed": False}

    def cancel_run(self, run_ref: str) -> dict:
        if self.cancel is None:
            return {"run_ref": run_ref, "status": "unsupported",
                    "detail": "provider does not support cancellation"}
        return self.cancel(run_ref)

    def resume_run(self, run_ref: str) -> dict:
        if self.resume is None:
            return {"run_ref": run_ref, "status": "unsupported",
                    "detail": "provider does not support resume"}
        return self.resume(run_ref)


class CapabilityExecutionRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, CapabilityExecutionAdapter] = {}

    def register(self, adapter: CapabilityExecutionAdapter) -> None:
        if not adapter.provider_id or adapter.provider_id in self._adapters:
            raise ValueError(f"duplicate capability execution provider: {adapter.provider_id}")
        self._adapters[adapter.provider_id] = adapter

    def descriptors(self) -> list[dict]:
        return [adapter.descriptor() for adapter in self._adapters.values()]

    def select(self, operation: str, input_kind: str = "any") -> CapabilityExecutionAdapter:
        candidates = [adapter for adapter in self._adapters.values()
                      if operation in adapter.operations
                      and ("any" in adapter.input_kinds or input_kind in adapter.input_kinds)
                      and adapter.availability() == "ready"]
        if not candidates:
            raise RuntimeError("当前没有适用于该动作的执行 Provider")
        return candidates[0]


__all__ = ["CapabilityCheckerAdapter", "CapabilityCheckerRegistry",
           "CapabilityExecutionAdapter", "CapabilityExecutionRegistry"]
