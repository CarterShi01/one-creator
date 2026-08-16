#!/usr/bin/env python3
"""Target-neutral criterion for whether the current directory is an OC project.

An explicit ``OC_PROJECT`` value or ``<cwd>/.oc/project`` anchor opts the
directory in.  There is deliberately no git-remote, basename, or parent-directory
fallback: those heuristics can bind a session to the wrong project's local state.
"""
from __future__ import annotations

import os


_ANCHOR = os.path.join(".oc", "project")


def _read_anchor(directory: str) -> str:
    try:
        with open(os.path.join(directory, _ANCHOR), encoding="utf-8") as stream:
            for line in stream:
                line = line.strip()
                if line and not line.startswith("#"):
                    return line
    except OSError:
        pass
    return ""


def oc_slug(cwd: str | None = None) -> str:
    """Return the explicit project slug, or an empty string outside OC projects."""
    override = os.environ.get("OC_PROJECT", "").strip()
    if override:
        return override
    directory = (cwd or os.getcwd()).rstrip("/") or "/"
    return _read_anchor(directory)


def is_oc_project(cwd: str | None = None) -> bool:
    return bool(oc_slug(cwd))


def oc_dir(slug: str, cwd: str | None = None) -> str | None:
    """Return ``<cwd>/.oc`` only when its anchor matches ``slug``.

    This prevents an ``OC_PROJECT`` override from reading or writing a different
    project's local cache.
    """
    directory = (cwd or os.getcwd()).rstrip("/") or "/"
    return (os.path.join(directory, ".oc")
            if slug and _read_anchor(directory) == slug else None)


__all__ = ["is_oc_project", "oc_dir", "oc_slug"]
