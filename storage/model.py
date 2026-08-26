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
    GOAL = "goal"
    WORKITEM = "workitem"
    GLOBAL = "global"
    PROVIDER = "provider"


class BackendKind(str, Enum):
    SQLITE = "sqlite"
    FILESYSTEM = "filesystem"


class BackendFormat(str, Enum):
    RELATIONAL = "relational"
    JSON_DOCUMENT = "json-document"
    MARKDOWN_TREE = "markdown-tree"
    ARBITRARY_FILES = "arbitrary-files"
    PROVIDER_NATIVE = "provider-native"


class BackendVersioning(str, Enum):
    NONE = "none"
    GIT = "git"
    PROVIDER = "provider"


class CustodyRole(str, Enum):
    AUTHORITY = "authority"
    RECOVERY = "recovery"
    DERIVED = "derived"
    CACHE = "cache"


class Durability(str, Enum):
    AUTHORITATIVE = "authoritative"
    RECOVERABLE = "recoverable"
    REBUILDABLE = "rebuildable"
    EPHEMERAL = "ephemeral"


class RecoveryStrategy(str, Enum):
    GIT_PUSH = "git-push"
    SQLITE_EXPORT = "sqlite-export"
    SNAPSHOT = "snapshot"
    PROVIDER_POLICY = "provider-policy"
    NONE = "none"


_PRINCIPAL = re.compile(r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$")
_PROJECT = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
_GOAL = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$")
_UNIT = re.compile(r"^wi_[a-z0-9][a-z0-9._-]{0,126}$")


def validate_scope_value(name: str, value: Any) -> str:
    """Validate one path-template value without importing a business domain.

    These are containment rules, not business existence checks.  Project and
    WorkItem modules still decide whether an otherwise safe id actually exists.
    """

    text = str(value or "")
    matcher = {"principal": _PRINCIPAL, "project": _PROJECT, "goal": _GOAL,
               "unit": _UNIT}.get(name)
    if matcher is None or not matcher.fullmatch(text):
        raise StorageLocationError("invalid %s path segment: %r" % (name, value))
    return text


@dataclass(frozen=True)
class Backend:
    kind: BackendKind
    format: BackendFormat
    versioning: BackendVersioning

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "Backend":
        return cls(kind=BackendKind(raw["kind"]), format=BackendFormat(raw["format"]),
                   versioning=BackendVersioning(raw["versioning"]))

    def as_dict(self) -> dict[str, str]:
        return {"kind": self.kind.value, "format": self.format.value,
                "versioning": self.versioning.value}


@dataclass(frozen=True)
class Custody:
    role: CustodyRole
    durability: Durability
    normal_read: bool
    secret_policy: str

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "Custody":
        normal_read = raw["normal_read"]
        if type(normal_read) is not bool:
            raise TypeError("custody.normal_read must be a boolean")
        return cls(role=CustodyRole(raw["role"]),
                   durability=Durability(raw["durability"]),
                   normal_read=normal_read,
                   secret_policy=str(raw["secret_policy"]))

    def as_dict(self) -> dict[str, Any]:
        return {"role": self.role.value, "durability": self.durability.value,
                "normal_read": self.normal_read, "secret_policy": self.secret_policy}


@dataclass(frozen=True)
class Recovery:
    strategy: RecoveryStrategy

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "Recovery":
        return cls(strategy=RecoveryStrategy(raw["strategy"]))

    def as_dict(self) -> dict[str, str]:
        return {"strategy": self.strategy.value}


@dataclass(frozen=True)
class StoreSpec:
    id: str
    authority: str
    scope: Scope
    path: str
    backend: Backend
    custody: Custody
    recovery: Recovery
    provider: str | None = None

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "StoreSpec":
        try:
            return cls(
                id=str(raw["id"]), authority=str(raw["authority"]),
                scope=Scope(raw["scope"]), path=str(raw["path"]),
                backend=Backend.from_mapping(raw["backend"]),
                custody=Custody.from_mapping(raw["custody"]),
                recovery=Recovery.from_mapping(raw["recovery"]),
                provider=raw.get("provider"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageLocationError("invalid StoreSpec: %s" % exc) from exc

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "authority": self.authority, "scope": self.scope.value,
            "path": self.path, "backend": self.backend.as_dict(),
            "custody": self.custody.as_dict(), "recovery": self.recovery.as_dict(),
            "provider": self.provider,
        }


@dataclass(frozen=True)
class Location:
    store_id: str
    root: Path
    path: Path
    relative_path: str
    authority: str
    scope: Scope
    backend: Backend
    custody: Custody
    recovery: Recovery
    provider: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "store_id": self.store_id, "root": str(self.root), "path": str(self.path),
            "relative_path": self.relative_path, "authority": self.authority,
            "scope": self.scope.value, "backend": self.backend.as_dict(),
            "custody": self.custody.as_dict(), "recovery": self.recovery.as_dict(),
            "provider": self.provider,
        }
