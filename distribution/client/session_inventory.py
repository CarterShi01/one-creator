"""Shared, metadata-only inventory of local Claude Code and Codex sessions.

Project Adoption reads only descriptors and later reads explicitly selected
project-scoped content through its own checkpointed reader.
"""

from __future__ import annotations

import json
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


__all__ = ["SUPPORTED_ENGINES", "session_files", "session_head"]
