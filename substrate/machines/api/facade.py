from typing import Protocol


class MachineCatalogAPI(Protocol):
    def machines(self) -> dict: ...
    def machine(self, ref: str) -> dict: ...
    def validate(self) -> dict: ...


__all__ = ["MachineCatalogAPI"]
