"""Owner-scoped operational views over the deployed-unit registry."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..domain import normalize_owner_ref, owned_by


class OperationalProjection(Protocol):
    def catalog(self, declarations) -> dict: ...


@dataclass(slots=True)
class OperationsApplication:
    declarations: object
    projection: OperationalProjection

    def catalog(self) -> dict:
        return self.projection.catalog(self.declarations)

    def status(self, owner_ref: str) -> dict:
        """Return only units owned by ``owner_ref`` or one of its child Roles."""

        wanted = normalize_owner_ref(owner_ref)
        catalog = self.projection.catalog(self.declarations)
        units = [
            unit
            for bucket in catalog.get("buckets", {}).values()
            for unit in bucket
            if owned_by(str(unit.get("owner_ref") or ""), wanted)
        ]
        units.sort(key=lambda unit: (str(unit.get("owner_ref") or ""), str(unit.get("name") or "")))
        return {
            "owner_ref": wanted,
            "available": bool(catalog.get("available")),
            "health_available": bool(catalog.get("health_available")),
            "observed_at": catalog.get("observed_at"),
            "count": len(units),
            "units": units,
        }

    def owner_refs(self) -> tuple[str, ...]:
        return tuple(sorted({
            str(row.get("owner_ref") or "")
            for row in self.declarations.raw().get("deployed_units", [])
            if row.get("owner_ref")
        }))

    def validate(self) -> dict:
        errors = list(self.declarations.validation_errors())
        new, stale = self.declarations.unregistered_findings()
        errors.extend(f"unregistered finding: {item}" for item in new)
        errors.extend(f"stale registered finding: {item}" for item in stale)
        return {"ok": not errors, "errors": errors, "owner_refs": list(self.owner_refs())}


__all__ = ["OperationsApplication"]
