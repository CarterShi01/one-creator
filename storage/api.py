"""The single public addressing boundary for OC storage."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .model import (Location, NormalRead, Scope, StorageLocationError,
                    StorageRootMissing, StoreSpec, validate_scope_value)
from .validation import DEFAULT_LAYOUT, validated_document


_REPO = Path(__file__).resolve().parent.parent
_PURPOSES = {"runtime", "recovery", "admin", "provider"}


def root(required: bool = False) -> Path:
    """Resolve the one instance root without creating it.

    Production callers can demand explicit configuration with ``required=True``.
    The fallback is only a deterministic, gitignored developer location.
    """

    configured = os.environ.get("OC_STORAGE_ROOT")
    if configured:
        candidate = Path(configured).expanduser()
        if not candidate.is_absolute():
            raise StorageLocationError("OC_STORAGE_ROOT must be an absolute path")
        return candidate.resolve()
    if required:
        raise StorageRootMissing("OC_STORAGE_ROOT is required")
    return (_REPO / "oc-storage").resolve()


class StorageCatalog:
    def __init__(self, layout_path: str | Path = DEFAULT_LAYOUT,
                 storage_root: str | Path | None = None):
        document = validated_document(layout_path)
        self.layout_version = int(document["layout_version"])
        self._specs = {raw["id"]: StoreSpec.from_mapping(raw)
                       for raw in document["stores"]}
        self._root = Path(storage_root).expanduser().resolve() if storage_root else None

    @property
    def instance_root(self) -> Path:
        return self._root or root()

    def spec(self, store_id: str) -> StoreSpec:
        try:
            return self._specs[store_id]
        except KeyError as exc:
            raise StorageLocationError("unknown store id: %s" % store_id) from exc

    def location(self, store_id: str, *, principal: str | None = None,
                 project: str | None = None, unit: str | None = None,
                 purpose: str = "runtime") -> Location:
        if purpose not in _PURPOSES:
            raise StorageLocationError("unknown storage purpose: %s" % purpose)
        item = self.spec(store_id)
        if purpose == "runtime" and item.normal_read == NormalRead.FORBIDDEN:
            raise StorageLocationError("%s is forbidden for normal runtime reads" % store_id)
        if item.normal_read == NormalRead.PROVIDER_ONLY and purpose not in ("provider", "admin"):
            raise StorageLocationError("%s is only available to provider/admin purposes" % store_id)

        values: dict[str, str] = {}
        if item.scope == Scope.PRINCIPAL:
            values["principal"] = validate_scope_value("principal", principal)
        elif item.scope == Scope.PROJECT:
            values["project"] = validate_scope_value("project", project)
        elif item.scope == Scope.WORKITEM:
            values["project"] = validate_scope_value("project", project)
            values["unit"] = validate_scope_value("unit", unit)

        try:
            relative = item.path.format(**values)
        except KeyError as exc:  # A validated layout should make this unreachable.
            raise StorageLocationError("missing scope value for %s: %s" % (store_id, exc)) from exc
        base = self.instance_root
        candidate = (base / relative).resolve()
        try:
            candidate.relative_to(base)
        except ValueError as exc:
            raise StorageLocationError("expanded path escapes OC_STORAGE_ROOT: %s" % relative) from exc
        return Location(
            store_id=item.id, root=base, path=candidate, relative_path=relative,
            authority=item.authority, medium=item.medium, scope=item.scope,
            durability=item.durability, backup=item.backup,
            normal_read=item.normal_read, provider=item.provider,
        )

    def describe(self, store_id: str) -> dict[str, Any]:
        return self.spec(store_id).as_dict()

    def inventory(self) -> list[dict[str, Any]]:
        return [self._specs[sid].as_dict() for sid in sorted(self._specs)]

    def provider_home(self, provider: str, instance: str = "default") -> Location:
        if instance != "default":
            raise StorageLocationError("provider instances are not declared yet: %s" % instance)
        safe = str(provider or "")
        if not safe or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789-" for ch in safe):
            raise StorageLocationError("invalid provider id: %r" % provider)
        item = self.location("provider.%s.home" % safe, purpose="provider")
        if item.provider != safe:
            raise StorageLocationError("provider catalog mismatch: %s" % safe)
        return item


_DEFAULT_CATALOG: StorageCatalog | None = None


def catalog() -> StorageCatalog:
    global _DEFAULT_CATALOG
    if _DEFAULT_CATALOG is None:
        _DEFAULT_CATALOG = StorageCatalog()
    return _DEFAULT_CATALOG


def spec(store_id: str) -> StoreSpec:
    return catalog().spec(store_id)


def location(store_id: str, *, principal: str | None = None,
             project: str | None = None, unit: str | None = None,
             purpose: str = "runtime") -> Location:
    return catalog().location(store_id, principal=principal, project=project,
                              unit=unit, purpose=purpose)


def provider_home(provider: str, instance: str = "default") -> Location:
    return catalog().provider_home(provider, instance)


def describe(store_id: str) -> dict[str, Any]:
    return catalog().describe(store_id)


def inventory() -> list[dict[str, Any]]:
    return catalog().inventory()
