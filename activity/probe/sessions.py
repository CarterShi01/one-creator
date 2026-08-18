"""Read what agent sessions this machine holds, cheaply and without their bodies.

Measured on one real machine: 211 Claude Code session files totalling 122 MB. So
the rule that shapes this module is **never read a whole file**. Each session
yields its head (identity and start) and its tail (how far it got), plus `stat`;
everything else stays on disk.

What is extracted is metadata: working directory, git branch, session id,
timestamps, a turn count and a file size. The single body-derived field is the
first human line of a session in a directory that is *not* an OC project, which
exists because a person deciding "should this become a project" cannot decide
between two absolute paths. It is capped, optional, and never collected for a
directory that already has an anchor.

Both formats below were read from real files rather than documentation:

  Claude Code  ~/.claude/projects/<mangled-cwd>/<session>.jsonl
               `type:"user"` records carry cwd / gitBranch / sessionId / timestamp.
               The directory name is a lossy encoding of the path and is never
               parsed — the cwd inside the record is the only reliable source.

  Codex        ~/.codex/sessions/<yyyy>/<mm>/<dd>/rollout-<ts>-<id>.jsonl
               the first line is `type:"session_meta"` with payload.cwd / id.
"""

import json
import os
import time


HEAD_BYTES = 64 * 1024
TAIL_BYTES = 16 * 1024
HEAD_LINE_LIMIT = 200


def _iter_files(roots, limit):
    """Newest first, so a truncated scan keeps the sessions that still matter."""
    found = []
    for root in roots or []:
        base = os.path.expanduser(str(root))
        if not os.path.isdir(base):
            continue                        # a machine with only one engine is normal
        for directory, _subdirs, names in os.walk(base):
            for name in names:
                if not name.endswith(".jsonl"):
                    continue
                path = os.path.join(directory, name)
                try:
                    found.append((os.path.getmtime(path), path))
                except OSError:
                    continue
    found.sort(reverse=True)
    return [path for _mtime, path in found[:limit]]


def _head_lines(path, budget=HEAD_BYTES):
    try:
        with open(path, "rb") as stream:
            blob = stream.read(budget)
    except OSError:
        return []
    return blob.decode("utf-8", "replace").splitlines()


def _tail_lines(path, size, budget=TAIL_BYTES):
    if size <= budget:
        return _head_lines(path, budget)
    try:
        with open(path, "rb") as stream:
            stream.seek(size - budget)
            blob = stream.read(budget)
    except OSError:
        return []
    # The first line of a mid-file read is almost certainly cut in half.
    return blob.decode("utf-8", "replace").splitlines()[1:]


def _json_lines(lines):
    for line in lines:
        line = line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            yield json.loads(line)
        except ValueError:
            continue                        # a partial line at a read boundary


def _read_claude(path, size):
    head = list(_json_lines(_head_lines(path)))
    session_id = cwd = branch = first_at = head_line = ""
    for record in head:
        session_id = session_id or str(record.get("sessionId") or "")
        if record.get("type") == "user":
            cwd = cwd or str(record.get("cwd") or "")
            branch = branch or str(record.get("gitBranch") or "")
            first_at = first_at or str(record.get("timestamp") or "")
            if not head_line:
                head_line = _human_text(record.get("message"))
    if not (session_id and cwd):
        return None
    last_at = first_at
    turns = 0
    for record in _json_lines(_tail_lines(path, size)):
        if record.get("type") == "user":
            turns += 1
            last_at = str(record.get("timestamp") or last_at)
    return {"session_id": session_id, "engine": "claude-code", "cwd": cwd,
            "git_branch": branch, "first_at": first_at, "last_at": last_at or first_at,
            "turns": turns, "size_bytes": size, "head_line": head_line}


def _read_codex(path, size):
    head = list(_json_lines(_head_lines(path)))
    if not head:
        return None
    meta = next((record for record in head
                 if record.get("type") == "session_meta"), None)
    if meta is None:
        return None
    payload = meta.get("payload") or {}
    session_id = str(payload.get("id") or "")
    cwd = str(payload.get("cwd") or "")
    if not (session_id and cwd):
        return None
    first_at = str(meta.get("timestamp") or payload.get("timestamp") or "")
    last_at = first_at
    turns = 0
    for record in _json_lines(_tail_lines(path, size)):
        stamp = str(record.get("timestamp") or "")
        if stamp > last_at:
            last_at = stamp
        if record.get("type") in ("user_message", "event_msg", "turn_context"):
            turns += 1
    head_line = ""
    for record in head:
        if record.get("type") == "user_message":
            head_line = _human_text(record.get("payload") or record.get("message"))
            if head_line:
                break
    return {"session_id": session_id, "engine": "codex", "cwd": cwd,
            "git_branch": "", "first_at": first_at, "last_at": last_at or first_at,
            "turns": turns, "size_bytes": size, "head_line": head_line}


def _human_text(message):
    """Pull the first human line out of a message record, bounded.

    Deliberately conservative: only plain string content is taken. Structured
    content can carry tool results and file excerpts, and this field exists to
    show a person one recognisable sentence — not to reconstruct a transcript.
    """
    if isinstance(message, str):
        text = message
    elif isinstance(message, dict):
        content = message.get("content") or message.get("text") or ""
        text = content if isinstance(content, str) else ""
    else:
        text = ""
    text = " ".join(text.split())
    return text[:HEAD_LINE_LIMIT]


READERS = {"claude-code": _read_claude, "codex": _read_codex}


def collect(roots_by_engine, *, max_files=2000, deadline_seconds=30):
    """Return `(sightings, stats)` for this machine.

    A partial result is a normal outcome, not a failure: the caller reports what
    was gathered and says how much it skipped. Refusing to report anything
    because one file was unreadable would trade a complete answer for none.
    """
    started = time.time()
    stats = {"files": 0, "read": 0, "skipped": 0, "truncated": False}
    out = []
    for engine, roots in (roots_by_engine or {}).items():
        reader = READERS.get(engine)
        if reader is None:
            continue
        for path in _iter_files(roots, max_files):
            stats["files"] += 1
            if time.time() - started > deadline_seconds:
                stats["truncated"] = True
                break
            try:
                size = os.path.getsize(path)
                row = reader(path, size)
            except Exception:               # noqa: BLE001 -- one bad file must not end the scan
                row = None
            if row is None:
                stats["skipped"] += 1
                continue
            stats["read"] += 1
            out.append(row)
    return out, stats


__all__ = ["HEAD_LINE_LIMIT", "READERS", "collect"]
