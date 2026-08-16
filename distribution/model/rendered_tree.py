"""Rendered target file tree; this is the first stage allowed to contain bytes."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RenderedFile:
    path: str
    body: bytes
    owner: str
    mode: int = 0o644


@dataclass(frozen=True)
class RenderedTree:
    target: str
    scope: str
    plan_digest: str
    release_digest: str
    profiles: tuple[str, ...]
    entrypoints: tuple[str, ...]
    files: tuple[RenderedFile, ...]
    mcp_servers: tuple[dict, ...]
    degradations: tuple[dict, ...] = ()


__all__ = ["RenderedFile", "RenderedTree"]
