"""Machine declarations are the only persistent facts owned by Infra."""

from __future__ import annotations

from pathlib import Path

import yaml


_CORE = Path(__file__).resolve().parent / "declaration_data" / "core"


class MachineDeclarationRepository:
    def __init__(self, core: str | Path | None = None) -> None:
        self.core = Path(core) if core is not None else _CORE

    def raw(self) -> dict[str, list[dict]]:
        path = self.core / "machines.yaml"
        try:
            document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except OSError as error:
            raise RuntimeError(f"Machine declaration unavailable: {path}") from error
        return {"machines": [dict(row) for row in document.get("machines") or []]}

    def machine_refs(self) -> set[str]:
        return {f"machine://{row['name']}" for row in self.raw()["machines"]}

    def resolve(self, ref: str) -> dict:
        if not str(ref or "").startswith("machine://"):
            raise KeyError(ref)
        name = str(ref).removeprefix("machine://")
        row = next((row for row in self.raw()["machines"] if row.get("name") == name), None)
        if row is None:
            raise KeyError(ref)
        return dict(row, ref=ref)


__all__ = ["MachineDeclarationRepository"]
