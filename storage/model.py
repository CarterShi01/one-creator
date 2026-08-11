"""Typed values for the Storage Catalog.

This module deliberately contains no domain semantics.  It validates only the
path segments that Storage itself substitutes into physical locations.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Mapping


class StorageError(RuntimeError):
    """Base error for the custody boundary."""


class StorageRootMissing(StorageError):
    """The caller required an explicit OC_STORAGE_ROOT but none was configured."""


class StorageLocationError(StorageError, ValueError):
    """A store id, scope value, purpose, or expanded location is invalid."""


class Scope(str, Enum):
    PLATFORM = "platform"
    PRINCIPAL = "principal"
    PROJECT = "project"
    WORKITEM = "workitem"
    GLOBAL = "global"
    PROVIDER = "provider"


class Medium(str, Enum):
    SQLITE = "sqlite"
    GIT_FILE = "git-file"
    GIT_TREE = "git-tree"
    FILESYSTEM = "filesystem"
    PROVIDER_HOME = "provider-home"
    DERIVED = "derived"
    CACHE = "cache"


class Durability(str, Enum):
    AUTHORITATIVE = "authoritative"
    RECOVERABLE = "recoverable"
    REBUILDABLE = "rebuildable"
    EPHEMERAL = "ephemeral"


class NormalRead(str, Enum):
    ALLOWED = "allowed"
    AUTHORITY_ONLY = "authority-only"
    FORBIDDEN = "forbidden"
    PROVIDER_ONLY = "provider-only"


_PRINCIPAL = re.compile(r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$")
_PROJECT = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
_UNIT = re.compile(r"^wi_[a-z0-9][a-z0-9._-]{0,126}$")


def validate_scope_value(name: str, value: Any) -> str:
    """Validate one path-template value without importing a business domain.

    These are containment rules, not business existence checks.  Project and
    WorkItem modules still decide whether an otherwise safe id actually exists.
    """

    text = str(value or "")
    matcher = {"principal": _PRINCIPAL, "project": _PROJECT, "unit": _UNIT}.get(name)
    if matcher is None or not matcher.fullmatch(text):
        raise StorageLocationError("invalid %s path segment: %r" % (name, value))
    return text


@dataclass(frozen=True)
class StoreSpec:
    id: str
    authority: str
    medium: Medium
    scope: Scope
    path: str
    durability: Durability
    backup: str
    normal_read: NormalRead
    provider: str | None = None
    secret_policy: str | None = None
    legacy_path: str | None = None

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "StoreSpec":
        try:
            return cls(
                id=str(raw["id"]), authority=str(raw["authority"]),
                medium=Medium(raw["medium"]), scope=Scope(raw["scope"]),
                path=str(raw["path"]), durability=Durability(raw["durability"]),
                backup=str(raw["backup"]), normal_read=NormalRead(raw["normal_read"]),
                provider=raw.get("provider"), secret_policy=raw.get("secret_policy"),
                legacy_path=raw.get("legacy_path"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageLocationError("invalid StoreSpec: %s" % exc) from exc

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "authority": self.authority, "medium": self.medium.value,
            "scope": self.scope.value, "path": self.path,
            "durability": self.durability.value, "backup": self.backup,
            "normal_read": self.normal_read.value, "provider": self.provider,
            "secret_policy": self.secret_policy, "legacy_path": self.legacy_path,
        }


@dataclass(frozen=True)
class Location:
    store_id: str
    root: Path
    path: Path
    relative_path: str
    authority: str
    medium: Medium
    scope: Scope
    durability: Durability
    backup: str
    normal_read: NormalRead
    provider: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "store_id": self.store_id, "root": str(self.root), "path": str(self.path),
            "relative_path": self.relative_path, "authority": self.authority,
            "medium": self.medium.value, "scope": self.scope.value,
            "durability": self.durability.value, "backup": self.backup,
            "normal_read": self.normal_read.value, "provider": self.provider,
        }
