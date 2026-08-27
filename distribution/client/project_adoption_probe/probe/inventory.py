"""Metadata-only inventory for Claude Code and Codex Session files."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Iterable

from distribution.client.project_root import ProjectRoot, resolve_project_root
from distribution.client.session_inventory import SUPPORTED_ENGINES, session_files, session_head


DEFAULT_ROOTS = {
    "claude-code": (Path("~/.claude/projects"),),
    "codex": (Path("~/.codex/sessions"),),
}


def inventory(root: str | Path | ProjectRoot, *, roots_by_engine: dict[str, Iterable[str | Path]] | None = None,
              max_files: int = 2_000) -> dict:
    subject = root if isinstance(root, ProjectRoot) else resolve_project_root(root)
    configured = roots_by_engine or DEFAULT_ROOTS
    descriptors, skipped, unrelated = [], 0, 0
    unsupported = sorted(set(configured) - SUPPORTED_ENGINES)
    for engine in ("claude-code", "codex"):
        roots = tuple(Path(item) for item in configured.get(engine, ()))
        for path in session_files(roots, limit=max_files):
            metadata = session_head(engine, path)
            if metadata is None:
                skipped += 1
                continue
            session_id = str(metadata["session_id"])
            cwd = str(metadata["cwd"])
            first_at = str(metadata["first_at"])
            if not subject.contains(cwd):
                unrelated += 1
                continue
            stat = path.stat()
            segment_id = hashlib.sha256(f"{engine}\0{path.resolve()}".encode()).hexdigest()
            descriptors.append({
                "engine": engine,
                "session_id": session_id,
                "cwd": str(Path(cwd).expanduser().resolve()),
                "segment_id": segment_id,
                "segment_path": str(path.resolve()),
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "first_at": first_at,
            })
    descriptors.sort(key=lambda item: (item["mtime_ns"], item["session_id"]), reverse=True)
    return {
        "schema": "oc.adoption.inventory/1",
        "project_root": str(subject.root),
        "root_fingerprint": subject.fingerprint,
        "anchor_state": subject.anchor_state,
        "project": subject.slug,
        "sessions": descriptors,
        "stats": {"matched": len(descriptors), "unrelated": unrelated, "skipped": skipped,
                  "unsupported_engines": unsupported},
    }


__all__ = ["DEFAULT_ROOTS", "inventory"]
