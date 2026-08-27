"""Metadata-only inventory for Claude Code and Codex Session files."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable

from distribution.client.project_root import ProjectRoot, resolve_project_root


DEFAULT_ROOTS = {
    "claude-code": (Path("~/.claude/projects"),),
    "codex": (Path("~/.codex/sessions"),),
}


def _records(path: Path, budget: int = 65_536) -> Iterable[dict]:
    try:
        with path.open("rb") as stream:
            blob = stream.read(budget)
    except OSError:
        return
    for line in blob.decode("utf-8", "replace").splitlines():
        try:
            value = json.loads(line)
        except (TypeError, ValueError):
            continue
        if isinstance(value, dict):
            yield value


def _metadata(engine: str, path: Path) -> tuple[str, str, str] | None:
    session_id = cwd = first_at = ""
    for record in _records(path):
        if engine == "claude-code":
            session_id = session_id or str(record.get("sessionId") or "")
            if record.get("type") in {"user", "assistant"}:
                cwd = cwd or str(record.get("cwd") or "")
                first_at = first_at or str(record.get("timestamp") or "")
        elif record.get("type") == "session_meta":
            payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
            session_id = str(payload.get("id") or "")
            cwd = str(payload.get("cwd") or "")
            first_at = str(record.get("timestamp") or payload.get("timestamp") or "")
        if session_id and cwd:
            return session_id, cwd, first_at
    return None


def _files(roots: Iterable[Path], *, max_files: int) -> list[Path]:
    found: list[tuple[int, Path]] = []
    for raw in roots:
        root = raw.expanduser()
        if not root.is_dir():
            continue
        for path in root.rglob("*.jsonl"):
            try:
                found.append((path.stat().st_mtime_ns, path))
            except OSError:
                continue
    return [path for _stamp, path in sorted(found, reverse=True)[:max_files]]


def inventory(root: str | Path | ProjectRoot, *, roots_by_engine: dict[str, Iterable[str | Path]] | None = None,
              max_files: int = 2_000) -> dict:
    subject = root if isinstance(root, ProjectRoot) else resolve_project_root(root)
    configured = roots_by_engine or DEFAULT_ROOTS
    descriptors, skipped, unrelated = [], 0, 0
    unsupported = sorted(set(configured) - {"claude-code", "codex"})
    for engine in ("claude-code", "codex"):
        roots = tuple(Path(item) for item in configured.get(engine, ()))
        for path in _files(roots, max_files=max_files):
            metadata = _metadata(engine, path)
            if metadata is None:
                skipped += 1
                continue
            session_id, cwd, first_at = metadata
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
