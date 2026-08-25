from typing import Protocol


class SystemModelSource(Protocol):
    def graph(self) -> dict: ...
