from typing import Protocol


class ArchitectureAPI(Protocol):
    def map(self) -> dict: ...
    def locate(self, query: str) -> dict: ...
    def impact(self, query: str) -> dict: ...


__all__ = ["ArchitectureAPI"]
