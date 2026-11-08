"""The single public addressing boundary for OC storage."""

from __future__ import annotations

import os
import string
from pathlib import Path
from typing import Any

from .model import (BackendKind, Location, Scope, StorageLocationError,
                    StorageRootMissing, StoreSpec, validate_scope_value)
from .validation import DEFAULT_LAYOUT, validated_document
from .relational import (SQLiteFactory, SQLitePolicy, SQLiteUnitOfWork,
                         SchemaMismatch, SqlStorageError, StorageBusy,
                         TransactionError, immediate_transaction)
from .migrations import Migration, MigrationRegistry
from .runtime import StorageRuntime
from .files import (FileStore, FileConflict, FileTooLarge, FileDurabilityError,
                    FileLockOrderError, FileLockUnavailable)
from .adapters.filesystem import DirectoryBoundary, UnsafePath, normalize_relative_path
from .providers.local import LocalContentConfig, LocalContentStore


_REPO = Path(__file__).resolve().parent.parent
_PURPOSES = {"runtime", "recovery", "admin", "provider"}


def configured() -> bool:
    """Whether this process explicitly selected a production Storage root."""
    return bool(os.environ.get("OC_STORAGE_ROOT"))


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
        if storage_root is not None:
            selected = Path(storage_root).expanduser()
            if not selected.is_absolute():
                raise StorageLocationError("storage_root must be an absolute path")
            self._root = selected.resolve()
        else:
            self._root = None

    @property
    def instance_root(self) -> Path:
        return self._root or root()

    def pin_root(self) -> None:
        """Capture configuration once for process assembly; no business I/O."""
        if self._root is None:
            self._root = root(required=True)

    def spec(self, store_id: str) -> StoreSpec:
        try:
            return self._specs[store_id]
        except KeyError as exc:
            raise StorageLocationError("unknown store id: %s" % store_id) from exc

    def location(self, store_id: str, *, principal: str | None = None,
                 project: str | None = None, goal: str | None = None,
                 purpose: str = "runtime") -> Location:
        if purpose not in _PURPOSES:
            raise StorageLocationError("unknown storage purpose: %s" % purpose)
        item = self.spec(store_id)
        if purpose == "runtime" and not item.custody.normal_read:
            raise StorageLocationError("%s is forbidden for normal runtime reads" % store_id)

        values: dict[str, str] = {}
        if item.scope == Scope.PRINCIPAL:
            values["principal"] = validate_scope_value("principal", principal)
        elif item.scope == Scope.PROJECT:
            values["project"] = validate_scope_value("project", project)
        elif item.scope == Scope.GOAL:
            values["goal"] = validate_scope_value("goal", goal)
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
            authority=item.authority, scope=item.scope, backend=item.backend,
            custody=item.custody, recovery=item.recovery, provider=item.provider,
        )

    def collection_path(self, store_id: str, *, principal: str | None = None,
                        project: str | None = None, goal: str | None = None,
                        purpose: str = "runtime") -> Path:
        """Return the declared ancestor containing unresolved scope instances.

        This is the listing companion to :meth:`location`. Callers never need
        to infer a parent with ``.parent`` or reproduce a layout fragment.

        The method only consumes complete template segments.  A layout such as
        ``projects/{project}/work/{unit}`` can never leak a literal or partially
        formatted placeholder into a filesystem path.
        """

        if purpose not in _PURPOSES:
            raise StorageLocationError("unknown storage purpose: %s" % purpose)
        item = self.spec(store_id)
        if purpose == "runtime" and not item.custody.normal_read:
            raise StorageLocationError("%s is forbidden for normal runtime reads" % store_id)

        supplied = {"principal": principal, "project": project, "goal": goal}
        values: dict[str, str] = {}
        expected = {
            Scope.PRINCIPAL: ("principal",),
            Scope.PROJECT: ("project",),
            Scope.GOAL: ("goal",),
        }.get(item.scope, ())
        missing_seen = False
        for name in expected:
            value = supplied[name]
            if value is None:
                missing_seen = True
            elif missing_seen:
                raise StorageLocationError(
                    "scope values must be supplied from outer to inner: %s" % name)
            else:
                values[name] = validate_scope_value(name, value)

        parts: list[str] = []
        formatter = string.Formatter()
        for segment in item.path.split("/"):
            fields = [name for _, name, _, _ in formatter.parse(segment) if name]
            if any(name not in values for name in fields):
                break
            parts.append(segment.format(**values))

        base = self.instance_root
        candidate = base.joinpath(*parts).resolve()
        try:
            candidate.relative_to(base)
        except ValueError as exc:  # pragma: no cover - validated layouts make this unreachable.
            raise StorageLocationError(
                "collection path escapes OC_STORAGE_ROOT: %s" % item.path) from exc
        return candidate

    def container_path(self, store_id: str, *, principal: str | None = None,
                       project: str | None = None, goal: str | None = None,
                       purpose: str = "runtime") -> Path:
        """Return the declared filesystem container for one resolved store.

        File and SQLite stores live *in* a directory, while tree-like stores
        are their own containers.  Keeping that distinction in the Catalog
        prevents callers from guessing it with ``.parent`` or duplicating a
        physical suffix such as ``project.yaml``.
        """

        location = self.location(store_id, principal=principal, project=project, goal=goal,
                                 purpose=purpose)
        if (location.backend.kind == BackendKind.SQLITE
                or bool(location.path.suffix)):
            return location.path.parent
        return location.path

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
             project: str | None = None, goal: str | None = None,
             purpose: str = "runtime") -> Location:
    return catalog().location(store_id, principal=principal, project=project, goal=goal,
                              purpose=purpose)


def collection_path(store_id: str, *, principal: str | None = None,
                    project: str | None = None, goal: str | None = None,
                    purpose: str = "runtime") -> Path:
    return catalog().collection_path(store_id, principal=principal, project=project, goal=goal,
                                     purpose=purpose)


def container_path(store_id: str, *, principal: str | None = None,
                   project: str | None = None, goal: str | None = None,
                   purpose: str = "runtime") -> Path:
    return catalog().container_path(store_id, principal=principal, project=project, goal=goal,
                                    purpose=purpose)


def provider_home(provider: str, instance: str = "default") -> Location:
    return catalog().provider_home(provider, instance)


def describe(store_id: str) -> dict[str, Any]:
    return catalog().describe(store_id)


def inventory() -> list[dict[str, Any]]:
    return catalog().inventory()


def content_store_from_env(environ=None, *, storage_root=None):
    """Build the model-free content store shipped by Personal.

    ``storage_root`` (a configured Catalog's instance root) is the default when
    the environment names none, so hosts never spell the storage-root variable.
    """
    env = dict(os.environ if environ is None else environ)
    if storage_root is not None:
        env.setdefault("OC_STORAGE_ROOT", str(storage_root))
    provider = env.get("OC_CONTENT_PROVIDER", "local")
    if provider != "local":
        raise ValueError("ContextOctopus Personal includes only OC_CONTENT_PROVIDER=local")
    return LocalContentStore(LocalContentConfig.from_env(env))
