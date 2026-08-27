"""Budgeted incremental readers for supported Session engines."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .normalize import evidence


def _text(value: object) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        content = value.get("content") or value.get("text")
        return _text(content)
    if isinstance(value, list):
        parts = [item.get("text") for item in value
                 if isinstance(item, dict) and item.get("type") in {"text", "output_text"}
                 and isinstance(item.get("text"), str)]
        return "\n".join(parts) if parts else None
    return None


def _event(engine: str, session_id: str, record: dict, segment_ref: str) -> dict | None:
    if engine == "claude-code" and record.get("type") in {"user", "assistant"}:
        role = "human" if record["type"] == "user" else "agent"
        return evidence(engine=engine, session_id=session_id,
                        occurred_at=str(record.get("timestamp") or ""), role=role,
                        text=_text(record.get("message")), segment_ref=segment_ref)
    if engine == "codex":
        kind, payload = record.get("type"), record.get("payload")
        payload = payload if isinstance(payload, dict) else {}
        event_type = str(payload.get("type") or kind or "")
        if event_type in {"user_message", "user"}:
            role = "human"
        elif event_type in {"agent_message", "assistant_message", "assistant"}:
            role = "agent"
        else:
            return None
        return evidence(engine=engine, session_id=session_id,
                        occurred_at=str(record.get("timestamp") or payload.get("timestamp") or ""),
                        role=role, text=_text(payload.get("message") or payload.get("text") or payload.get("content")),
                        segment_ref=segment_ref)
    return None


def _slice(path: Path, start: int, end: int) -> tuple[bytes, int, int]:
    with path.open("rb") as stream:
        aligned = True
        if start:
            stream.seek(start - 1)
            aligned = stream.read(1) == b"\n"
        stream.seek(start)
        blob = stream.read(max(0, end - start))
    if start and blob and not aligned:
        boundary = blob.find(b"\n")
        if boundary < 0:
            return b"", end, end
        start += boundary + 1
        blob = blob[boundary + 1:]
    # A cursor only advances across complete JSONL records.  The active last
    # line and a budget-cut line remain for the next pass instead of being
    # parsed as invalid and silently consumed.
    if blob and not blob.endswith(b"\n"):
        boundary = blob.rfind(b"\n")
        blob = b"" if boundary < 0 else blob[:boundary + 1]
    actual_end = start + len(blob)
    return blob, start, actual_end


def read_delta(descriptor: dict, cursor: dict | None = None, *, byte_budget: int = 262_144) -> dict:
    path = Path(str(descriptor["segment_path"])).resolve(strict=True)
    stat = path.stat()
    size = stat.st_size
    engine, session_id = str(descriptor["engine"]), str(descriptor["session_id"])
    if engine not in {"claude-code", "codex"}:
        raise ValueError(f"unsupported engine: {engine}")
    previous = dict(cursor or {})
    old_size = int(previous.get("observed_size") or 0)
    with path.open("rb") as stream:
        stream.seek(max(0, size - 4096))
        physical_tail_digest = hashlib.sha256(stream.read()).hexdigest()
        old_tail_digest = ""
        if previous and size >= old_size:
            stream.seek(max(0, old_size - 4096))
            old_tail_digest = hashlib.sha256(stream.read(old_size - max(0, old_size - 4096))).hexdigest()
    file_id = f"{stat.st_dev}:{stat.st_ino}"
    rewritten = bool(previous and (
        size < old_size
        or (previous.get("file_id") and previous.get("file_id") != file_id)
        or (size == old_size and int(previous.get("mtime_ns") or 0) != stat.st_mtime_ns)
        or (size >= old_size and previous.get("tail_digest")
            and previous.get("tail_digest") != old_tail_digest)
    ))
    initial = not previous or rewritten
    if initial:
        head = size
        backfill = max(0, size - byte_budget)
        start, end, direction = backfill, size, "head"
        next_head, next_backfill = size, backfill
    else:
        head = min(int(previous.get("head") or 0), size)
        backfill = min(int(previous.get("backfill") if "backfill" in previous else head), size)

        # New tail always wins over historical backfill.
        if size > head:
            start, end, direction = head, min(size, head + byte_budget), "head"
            next_head, next_backfill = end, backfill
        elif backfill > 0:
            start, end, direction = max(0, backfill - byte_budget), backfill, "backfill"
            next_head, next_backfill = head, start
        else:
            start = end = next_head = head
            next_backfill, direction = 0, "none"

    blob, actual_start, actual_end = _slice(path, start, end)
    if direction == "head":
        next_head = actual_end
        if initial:
            next_backfill = actual_start
    elif direction == "backfill":
        next_backfill = actual_start
    events, dropped = [], 0
    offset = actual_start
    for raw_line in blob.splitlines(keepends=True):
        line = raw_line.rstrip(b"\r\n")
        try:
            record = json.loads(line.decode("utf-8", "replace"))
        except (UnicodeDecodeError, ValueError):
            dropped += 1
            offset += len(raw_line)
            continue
        if not isinstance(record, dict):
            offset += len(raw_line)
            continue
        line_digest = hashlib.sha256(line).hexdigest()
        segment_ref = f"sha256:{hashlib.sha256(f'{descriptor['segment_id']}:{offset}:{line_digest}'.encode()).hexdigest()}"
        item = _event(engine, session_id, record, segment_ref)
        if item is not None:
            events.append(item)
        offset += len(raw_line)
    next_cursor = {
        "segment_id": descriptor["segment_id"],
        "head": next_head,
        "backfill": next_backfill,
        "observed_size": size,
        "mtime_ns": stat.st_mtime_ns,
        "file_id": file_id,
        "tail_digest": physical_tail_digest,
    }
    return {
        "schema": "oc.adoption.evidence-chunk/1",
        "engine": engine,
        "session_id": session_id,
        "direction": direction,
        "rewritten": rewritten,
        "events": events,
        "stats": {"bytes": len(blob), "events": len(events), "dropped": dropped},
        "candidate_cursor": next_cursor,
        "cursor_digest": hashlib.sha256(json.dumps(next_cursor, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
    }


__all__ = ["read_delta"]
