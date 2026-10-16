"""Owner-scoped operational views over the deployed-unit registry."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol

from ..domain import normalize_owner_ref, owned_by


class OperationalProjection(Protocol):
    def catalog(self, declarations) -> dict: ...


@dataclass(slots=True)
class OperationsApplication:
    declarations: object
    projection: OperationalProjection
    authorize: Callable[[str], None] | None = None

    def _authorize(self) -> None:
        if self.authorize is not None:
            self.authorize("read")

    def catalog(self) -> dict:
        self._authorize()
        return self.projection.catalog(self.declarations)

    def status(self, owner_ref: str) -> dict:
        """Return only units owned by ``owner_ref`` or one of its child Roles."""
        self._authorize()
        catalog = self.projection.catalog(self.declarations)
        return self._owner_status(owner_ref, catalog)

    @staticmethod
    def _owner_status(owner_ref: str, catalog: dict) -> dict:
        wanted = normalize_owner_ref(owner_ref)
        units = [
            unit
            for bucket in catalog.get("buckets", {}).values()
            for unit in bucket
            # A health-only observation can exist before its ownership
            # declaration is reconciled. It is still useful in the global
            # catalog, but cannot belong to an owner-scoped Resident view.
            if unit.get("owner_ref") and owned_by(str(unit["owner_ref"]), wanted)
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

    def resident_status(self, resident_id: str) -> dict:
        """Project one Resident's owned units and explicitly consumed runtimes."""
        self._authorize()
        wanted = str(resident_id or "").strip()
        descriptors = self.declarations.runtime_descriptors()
        resident = next(
            (row for row in descriptors if str(row.get("id") or "") == wanted),
            None,
        )
        if resident is None:
            raise KeyError(wanted)
        owner_root = normalize_owner_ref(str(resident.get("owner") or "")).split("/", 1)[0]
        # Health projection performs bounded live probes. Reuse this catalog
        # for ownership and dependency joins instead of probing everything a
        # second time through status().
        catalog = self.projection.catalog(self.declarations)
        owned = self._owner_status(owner_root, catalog)
        by_name = {
            str(unit.get("name") or ""): unit
            for bucket in catalog.get("buckets", {}).values()
            for unit in bucket
        }
        dependencies = []
        for descriptor in descriptors:
            consumers = descriptor.get("consumers")
            if not isinstance(consumers, list) or wanted not in consumers:
                continue
            unit = by_name.get(str(descriptor.get("id") or ""))
            dependencies.append({
                **descriptor,
                "relation": "consumes",
                "health_state": str((unit or {}).get("state") or "unknown"),
                "health_evidence": (unit or {}).get("evidence"),
            })
        dependencies.sort(key=lambda row: (str(row.get("owner") or ""), str(row.get("id") or "")))
        return {
            "resident": resident,
            "available": owned["available"],
            "health_available": owned["health_available"],
            "observed_at": owned["observed_at"],
            "owned": owned["units"],
            "dependencies": dependencies,
        }

    def owner_refs(self) -> tuple[str, ...]:
        self._authorize()
        return tuple(sorted({
            str(row.get("owner_ref") or "")
            for row in self.declarations.raw().get("deployed_units", [])
            if row.get("owner_ref")
        }))

    def validate(self) -> dict:
        self._authorize()
        errors = list(self.declarations.validation_errors())
        new, stale = self.declarations.unregistered_findings()
        errors.extend(f"unregistered finding: {item}" for item in new)
        errors.extend(f"stale registered finding: {item}" for item in stale)
        return {"ok": not errors, "errors": errors, "owner_refs": list(self.owner_refs())}


__all__ = ["OperationsApplication"]
