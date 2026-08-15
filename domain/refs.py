"""Stable logical references shared by OC compile-time protocols.

References identify semantics, never implementations.  In particular a Domain
reference may not contain a Hand, endpoint, filesystem path, or MCP wire name.
Those bindings belong to Agent Profile, Distribution, and Brain respectively.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


_ID_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
_REF_RE = re.compile(r"^(?P<scheme>[a-z][a-z0-9-]*)://(?P<body>[^?#]+)$")
_FORBIDDEN_PARTS = frozenset({
    "claude", "claude-code", "codex", "cursor", "hermes", "endpoint",
    "localhost", "mcp", "stdio", "streamable-http", "token",
})


class RefError(ValueError):
    """A logical reference is malformed or leaks a physical binding."""


def logical_id(value: str, *, label: str = "id") -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise RefError(f"{label} must be lower kebab-case: {value!r}")
    if value in _FORBIDDEN_PARTS:
        raise RefError(f"{label} leaks a runtime/Hand binding: {value!r}")
    return value


@dataclass(frozen=True, order=True)
class LogicalRef:
    value: str

    def __post_init__(self) -> None:
        match = _REF_RE.fullmatch(self.value) if isinstance(self.value, str) else None
        if not match:
            raise RefError(f"invalid logical ref: {self.value!r}")
        for part in match.group("body").split("/"):
            logical_id(part, label="ref segment")

    @property
    def scheme(self) -> str:
        return self.value.split("://", 1)[0]

    @property
    def parts(self) -> tuple[str, ...]:
        return tuple(self.value.split("://", 1)[1].split("/"))

    def __str__(self) -> str:
        return self.value


def domain_ref(domain: str) -> LogicalRef:
    return LogicalRef(f"domain://{logical_id(domain, label='domain')}")


def object_ref(domain: str, object_id: str) -> LogicalRef:
    return LogicalRef(
        f"domain://{logical_id(domain, label='domain')}/object/"
        f"{logical_id(object_id, label='object id')}"
    )


def operation_ref(domain: str, operation_id: str) -> LogicalRef:
    return LogicalRef(
        f"domain://{logical_id(domain, label='domain')}/operation/"
        f"{logical_id(operation_id, label='operation id')}"
    )


def resource_ref(domain: str, resource_id: str) -> LogicalRef:
    return LogicalRef(
        f"domain://{logical_id(domain, label='domain')}/resource/"
        f"{logical_id(resource_id, label='resource id')}"
    )


def profile_ref(kind: str, profile_id: str) -> LogicalRef:
    if kind not in ("system", "business"):
        raise RefError(f"unknown profile kind: {kind!r}")
    return LogicalRef(f"profile://{kind}/{logical_id(profile_id, label='profile id')}")


__all__ = [
    "LogicalRef", "RefError", "domain_ref", "logical_id", "object_ref",
    "operation_ref", "profile_ref", "resource_ref",
]
