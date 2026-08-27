from typing import Protocol


class InfraAPI(Protocol):
    def catalog(self) -> dict: ...
    def query(self, *, start: str | None = None, direction: str | None = None,
              follow: list[str] | None = None, depth: int | None = None,
              goal: str | None = None, subject: str | None = None) -> dict: ...
    def validate(self) -> dict: ...


__all__ = ["InfraAPI"]
