"""Inbound-content use cases; I/O remains behind ports."""

from ..domain import route as decide_route
from .ports import MaterialExtractor, PolicyRepository


class ContentIngressApplication:
    def __init__(self, policies: PolicyRepository, extractor: MaterialExtractor) -> None:
        self._policies = policies
        self._extractor = extractor

    def route(self, item: dict[str, object]) -> dict[str, object]:
        return decide_route(item, self._policies.current())

    def enrich(self, item: dict[str, object], inbox_dir: str) -> dict[str, str]:
        return self._extractor.enrich(item, inbox_dir)


__all__ = ["ContentIngressApplication"]
