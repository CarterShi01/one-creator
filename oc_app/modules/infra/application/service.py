from dataclasses import dataclass

from ..domain import Machine
from .ports import MachineDeclarationSource


@dataclass(slots=True)
class InfraApplication:
    declarations: MachineDeclarationSource

    def machines(self) -> dict:
        rows = self.declarations.raw().get("machines", [])
        return {
            "count": len(rows),
            "machines": [dict(row, ref=f"machine://{row['name']}") for row in rows],
        }

    def machine(self, ref: str) -> dict:
        if not str(ref or "").startswith("machine://"):
            raise KeyError(ref)
        name = str(ref).removeprefix("machine://")
        row = next(
            (item for item in self.declarations.raw().get("machines", []) if item.get("name") == name),
            None,
        )
        if row is None:
            raise KeyError(ref)
        return dict(row, ref=ref)

    def validate(self) -> dict:
        errors: list[str] = []
        rows = self.declarations.raw().get("machines", [])
        names = [str(row.get("name") or "") for row in rows]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            errors.append(f"duplicate Machine names: {duplicates}")
        for index, row in enumerate(rows):
            try:
                Machine.model_validate(row)
            except ValueError as error:
                errors.append(f"machine[{index}]: {error}")
        return {"ok": not errors, "errors": errors}


__all__ = ["InfraApplication"]
