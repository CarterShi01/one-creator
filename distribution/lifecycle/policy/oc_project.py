#!/usr/bin/env python3
"""Installed thin facade over the OC Client's single ProjectRootResolver."""
from __future__ import annotations

import os

try:
    from distribution.client.project_root import resolve_project_root
except ModuleNotFoundError:  # installed Hand package vendors the same source beside this facade
    from project_root import resolve_project_root


def oc_slug(cwd: str | None = None) -> str:
    """Return the nearest anchored ancestor's slug; env overrides are execution-only."""
    try:
        return resolve_project_root(cwd or os.getcwd()).slug or ""
    except (OSError, ValueError):
        return ""


def is_oc_project(cwd: str | None = None) -> bool:
    return bool(oc_slug(cwd))


def oc_dir(slug: str, cwd: str | None = None) -> str | None:
    """Return the canonical root's `.oc` only when its durable anchor matches."""
    try:
        subject = resolve_project_root(cwd or os.getcwd())
    except (OSError, ValueError):
        return None
    return os.path.join(subject.root, ".oc") if slug and subject.slug == slug else None


__all__ = ["is_oc_project", "oc_dir", "oc_slug"]
