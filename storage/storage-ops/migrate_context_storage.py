#!/usr/bin/env python3
"""Plan or apply the Task/Project Context storage convergence.

The operation is deliberately copy-first and conflict-closed.  Compatibility
readers keep legacy locations usable until a later, separately reviewed cleanup.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path


GENRES = frozenset({"product", "design", "adr", "research", "runbook", "reference"})


def _digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def _files(root: Path):
    if not root.is_dir():
        return
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise RuntimeError(f"symlink is not migrated: {path}")
        if path.is_file() and ".oc-storage" not in path.relative_to(root).parts:
            yield path


def _consider(source: Path, target: Path, *, kind: str, rows: list[dict]) -> None:
    if target.exists():
        if not target.is_file():
            rows.append({"kind": kind, "source": str(source), "target": str(target),
                         "action": "conflict", "reason": "target-not-file"})
        elif _digest(source) == _digest(target):
            rows.append({"kind": kind, "source": str(source), "target": str(target),
                         "action": "already-identical"})
        else:
            rows.append({"kind": kind, "source": str(source), "target": str(target),
                         "action": "conflict", "reason": "different-content"})
        return
    rows.append({"kind": kind, "source": str(source), "target": str(target),
                 "action": "copy"})


def plan(storage_root: Path, desk_principal: str | None) -> dict:
    root = storage_root.resolve()
    central = root / "durable/git/desk"
    rows: list[dict] = []
    legacy_desks = root / "durable/desks"
    principals = sorted(path.name for path in legacy_desks.iterdir() if path.is_dir()) \
        if legacy_desks.is_dir() else []
    if desk_principal:
        if "/" in desk_principal or desk_principal in {".", ".."}:
            raise ValueError("invalid desk principal")
        source = legacy_desks / desk_principal
        for path in _files(source) or ():
            _consider(path, central / path.relative_to(source), kind="legacy-desk", rows=rows)

    projects = root / "durable/git/projects"
    if projects.is_dir():
        for project in sorted(path for path in projects.iterdir() if path.is_dir()):
            old_docs = project / "docs"
            for path in _files(old_docs) or ():
                relative = path.relative_to(old_docs)
                if not relative.parts or relative.parts[0] not in GENRES:
                    continue
                target = central / "projects" / project.name / "documents" / relative
                _consider(path, target, kind="project-doc", rows=rows)
    return {
        "schema_version": "oc.context-storage-migration/1",
        "storage_root": str(root), "desk_principal": desk_principal,
        "unselected_legacy_desk_principals": [name for name in principals if name != desk_principal],
        "counts": {name: sum(row["action"] == name for row in rows)
                   for name in ("copy", "already-identical", "conflict")},
        "entries": rows,
    }


def apply(result: dict) -> dict:
    if result["counts"]["conflict"]:
        raise RuntimeError("migration has conflicts; resolve them before --apply")
    copied = 0
    for row in result["entries"]:
        if row["action"] != "copy":
            continue
        source, target = Path(row["source"]), Path(row["target"])
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        if _digest(source) != _digest(target):
            raise RuntimeError(f"copy verification failed: {target}")
        copied += 1
    return {**result, "applied": True, "copied": copied}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--storage-root", required=True, type=Path)
    parser.add_argument("--desk-principal")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    result = plan(args.storage_root, args.desk_principal)
    if args.apply:
        result = apply(result)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
