"""Stable module boundary types for inbound routing."""

from typing import Protocol

IngressDecision = dict[str, object]


class ContentIngressAPI(Protocol):
    def route(self, item: dict[str, object]) -> IngressDecision: ...

    def enrich(self, item: dict[str, object], inbox_dir: str) -> dict[str, str]: ...


__all__ = ["ContentIngressAPI", "IngressDecision"]
