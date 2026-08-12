"""The read/write gate for team's capability catalog (skill / mcp / cc-plugin /
command / hook).

The source of truth is `team/core/catalog.yaml`: a unified registry of role
equipment.

It lives in team rather than its own top-level domain. It once had one — the
reasoning was that it nominally belonged to team while in fact registering the
whole system — but that half-built scaffold (only core plus api, no domain.yaml,
no *-ops, its manager just being team-builder) showed it was never an independent
citizen, only part of team pulled out. The criterion for a first-class citizen is
an as-code declaration source, its own manager, and its own governance toolbox;
the split-off version had exactly one of the three.

The legacy path's compatibility fallback is removed: it existed only for the
migration to the separate domain, and with the catalog living in `team/core/`
again, the fallback pointed at a filename that no longer exists in that same
directory — keeping it would make `selftest_restructured_paths` permanently red
and hide a genuine missing file.
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml


HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent   # model/ → materialize/ → team/ → repo
CANONICAL = Path("team/core/catalog.yaml")
CANONICAL_SCHEMA = Path("team/core/catalog.schema.json")


def _repo(repo_root=None) -> Path:
    return Path(repo_root).resolve() if repo_root else REPO


def catalog_path(repo_root=None, *, require=False) -> Path:
    """Return the canonical catalog path。"""
    root = _repo(repo_root)
    for rel in (CANONICAL,):
        path = root / rel
        if path.exists():
            return path
    path = root / CANONICAL
    if require:
        raise FileNotFoundError(str(path))
    return path


def schema_path(repo_root=None, *, require=False) -> Path:
    root = _repo(repo_root)
    for rel in (CANONICAL_SCHEMA,):
        path = root / rel
        if path.exists():
            return path
    path = root / CANONICAL_SCHEMA
    if require:
        raise FileNotFoundError(str(path))
    return path


def load(repo_root=None, *, normalize=False) -> dict:
    """Load the catalog document.

    `normalize=True` mirrors the lightweight convenience shape used by Team's
    materialize resolver: `labels.kind` is lifted to `kind`, and kind-specific
    payload blocks are exposed as top-level fields without mutating the file.
    """
    path = catalog_path(repo_root, require=True)
    with path.open(encoding="utf-8") as stream:
        doc = yaml.safe_load(stream) or {}
    if not normalize:
        return doc
    for item in doc.get("resources") or []:
        if not isinstance(item, dict):
            continue
        labels = item.get("labels") or {}
        kind = labels.get("kind")
        if not kind:
            continue
        item["kind"] = kind
        block = item.get(kind)
        if isinstance(block, dict):
            for key, value in block.items():
                item.setdefault(key, value)
    return doc


def resources(repo_root=None, *, kind=None, normalize=False) -> list[dict]:
    items = list((load(repo_root, normalize=normalize).get("resources") or []))
    if kind is None:
        return items
    return [item for item in items
            if isinstance(item, dict) and (item.get("labels") or {}).get("kind") == kind]


def names(repo_root=None, *, kind=None) -> set[str]:
    return {str(item.get("name")) for item in resources(repo_root, kind=kind)
            if isinstance(item, dict) and item.get("name")}


def append_text(text: str, repo_root=None) -> Path:
    """Append a YAML list item block to the catalog and return the touched path."""
    path = catalog_path(repo_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    current = path.read_text(encoding="utf-8") if path.exists() else "resources:\n"
    separator = "" if current.endswith("\n") else "\n"
    path.write_text(current + separator + text, encoding="utf-8")
    return path


def relpath(path: os.PathLike[str] | str, repo_root=None) -> str:
    return os.path.relpath(os.fspath(path), _repo(repo_root))
