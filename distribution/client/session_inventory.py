"""Shared, metadata-only inventory of local Claude Code and Codex sessions.

Activity consumes the cheap head/tail projection. Adoption consumes only the
descriptors and later reads explicitly selected project-scoped content through
its own checkpointed reader. Keeping those two data products separate is a
privacy boundary; sharing file discovery and format parsing is not.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path


HEAD_BYTES = 64 * 1024
TAIL_BYTES = 16 * 1024
SUPPORTED_ENGINES = frozenset({"claude-code", "codex"})


def session_files(roots, *, limit: int) -> list[Path]:
    found: list[tuple[int, Path]] = []
    for raw in roots or ():
        root = Path(raw).expanduser()
        if not root.is_dir():
            continue
        for path in root.rglob("*.jsonl"):
            try:
                found.append((path.stat().st_mtime_ns, path))
            except OSError:
                continue
    return [path for _stamp, path in sorted(found, reverse=True)[:limit]]


def _lines(path: Path, *, offset: int = 0, budget: int = HEAD_BYTES) -> list[str]:
    try:
        with path.open("rb") as stream:
            if offset:
                stream.seek(offset)
            blob = stream.read(budget)
    except OSError:
        return []
    lines = blob.decode("utf-8", "replace").splitlines()
    return lines[1:] if offset else lines


def _records(lines):
    for line in lines:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            yield value


def session_head(engine: str, path: str | Path) -> dict | None:
    selected = Path(path)
    session_id = cwd = branch = first_at = ""
    for record in _records(_lines(selected)):
        if engine == "claude-code":
            session_id = session_id or str(record.get("sessionId") or "")
            if record.get("type") in {"user", "assistant"}:
                cwd = cwd or str(record.get("cwd") or "")
                branch = branch or str(record.get("gitBranch") or "")
                first_at = first_at or str(record.get("timestamp") or "")
        elif engine == "codex" and record.get("type") == "session_meta":
            payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
            session_id = str(payload.get("id") or "")
            cwd = str(payload.get("cwd") or "")
            first_at = str(record.get("timestamp") or payload.get("timestamp") or "")
        if session_id and cwd:
            return {"session_id": session_id, "cwd": cwd, "git_branch": branch,
                    "first_at": first_at}
    return None


def _activity_row(engine: str, path: Path) -> dict | None:
    head = session_head(engine, path)
    if head is None:
        return None
    size = path.stat().st_size
    offset = max(0, size - TAIL_BYTES)
    last_at, turns = str(head["first_at"]), 0
    for record in _records(_lines(path, offset=offset, budget=TAIL_BYTES)):
        stamp = str(record.get("timestamp") or "")
        if engine == "claude-code":
            if record.get("type") != "user":
                continue
            turns += 1
        elif record.get("type") in {"user_message", "event_msg", "turn_context"}:
            turns += 1
        if stamp > last_at:
            last_at = stamp
    return {**head, "engine": engine, "last_at": last_at or str(head["first_at"]),
            "turns": turns, "size_bytes": size}


def collect(roots_by_engine, *, max_files: int = 2000,
            deadline_seconds: int = 30) -> tuple[list[dict], dict]:
    started = time.time()
    stats = {"files": 0, "read": 0, "skipped": 0, "truncated": False}
    rows: list[dict] = []
    for engine, roots in (roots_by_engine or {}).items():
        if engine not in SUPPORTED_ENGINES:
            continue
        for path in session_files(roots, limit=max_files):
            stats["files"] += 1
            if time.time() - started > deadline_seconds:
                stats["truncated"] = True
                break
            try:
                row = _activity_row(engine, path)
            except Exception:  # one corrupt session cannot abort machine inventory
                row = None
            if row is None:
                stats["skipped"] += 1
            else:
                stats["read"] += 1
                rows.append(row)
    return rows, stats


__all__ = ["SUPPORTED_ENGINES", "collect", "session_files", "session_head"]
