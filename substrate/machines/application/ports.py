from typing import Protocol


class MachineDeclarationSource(Protocol):
    def raw(self) -> dict: ...
    def machine_refs(self) -> set[str]: ...
    def resolve(self, ref: str) -> dict: ...


__all__ = ["MachineDeclarationSource"]
