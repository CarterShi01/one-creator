"""ContentIngress enrichment stage inside the Information lifecycle."""

from .enrichment_ports import MaterialExtractor


class ContentIngressApplication:
    def __init__(self, extractor: MaterialExtractor) -> None:
        self._extractor = extractor

    def enrich(self, item: dict[str, object]) -> dict[str, str]:
        return self._extractor.enrich(item)


__all__ = ["ContentIngressApplication"]
