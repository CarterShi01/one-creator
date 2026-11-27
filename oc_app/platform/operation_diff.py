"""Bounded diff of immutable, owner-authorized version projections."""

from __future__ import annotations

import difflib
import json
import mimetypes
from typing import Any

from .file_history import digest_of

MAX_DIFF_BYTES = 256 * 1024
MAX_DIFF_LINES = 4000
MAX_DIFF_CELLS = 4_000_000
MAX_OUTPUT_BYTES = 96 * 1024
MAX_FIELDS = 500


def _newline(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    kinds = [name for name, count in (("crlf", crlf), ("lf", lf), ("cr", cr)) if count]
    return kinds[0] if len(kinds) == 1 else "mixed" if kinds else "none"


def _text(data: bytes | None) -> str | None:
    if data is None:
        return ""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return None if "\x00" in text else text


def _side(data: bytes | None, path: str) -> dict[str, Any]:
    if data is None:
        return {"exists": False, "digest": None, "size": 0}
    result: dict[str, Any] = {
        "exists": True, "digest": digest_of(data), "size": len(data),
        "media_type": mimetypes.guess_type(path)[0] or "application/octet-stream",
    }
    if len(data) <= MAX_DIFF_BYTES:
        text = _text(data)
        if text is not None:
            result.update(encoding="utf-8", newline=_newline(text),
                          final_newline=text.endswith(("\n", "\r")))
    return result


def _fields(before: Any, after: Any, *, before_exists: bool, after_exists: bool) -> tuple[list[dict[str, Any]], bool]:
    result: list[dict[str, Any]] = []
    truncated = False

    def walk(left: Any, right: Any, path: str, left_exists=True, right_exists=True):
        nonlocal truncated
        if truncated:
            return
        if left_exists == right_exists and (
            json.dumps(left, sort_keys=True, allow_nan=False)
            == json.dumps(right, sort_keys=True, allow_nan=False)
        ):
            return
        if len(result) >= MAX_FIELDS:
            truncated = True
            return
        if left_exists and right_exists and isinstance(left, dict) and isinstance(right, dict):
            for key in sorted(left.keys() | right.keys()):
                escaped = key.replace("~", "~0").replace("/", "~1")
                walk(left.get(key), right.get(key), path + "/" + escaped,
                     key in left, key in right)
            return
        result.append({
            "path": path or "/", "change": "add" if not left_exists else "remove" if not right_exists else "replace",
            "before_exists": left_exists, "after_exists": right_exists,
            "before": left if left_exists else None, "after": right if right_exists else None,
        })

    walk(before, after, "", before_exists, after_exists)
    return result, truncated


def compare_versions(before: bytes | None, after: bytes | None, *,
                     before_path: str, after_path: str,
                     projection: str = "file") -> dict[str, Any]:
    """The caller must authorize both paths/versions before loading either side.

    ``structured`` means JSON already normalized/redacted by the resource owner;
    arbitrary JSON-looking files are deliberately still compared as exact text.
    """
    result: dict[str, Any] = {
        "before": _side(before, before_path), "after": _side(after, after_path),
        "before_path": before_path, "after_path": after_path,
        "truncated": False, "limits": {
            "input_bytes": MAX_DIFF_BYTES, "input_lines": MAX_DIFF_LINES,
            "output_bytes": MAX_OUTPUT_BYTES,
        },
    }
    if max(len(before or b""), len(after or b"")) > MAX_DIFF_BYTES:
        return {**result, "kind": "too_large", "reason": "input_byte_budget"}
    if projection == "structured":
        try:
            left = json.loads(before) if before is not None else None
            right = json.loads(after) if after is not None else None
            fields, truncated = _fields(left, right, before_exists=before is not None, after_exists=after is not None)
        except (ValueError, RecursionError, TypeError):
            return {**result, "kind": "unavailable", "reason": "invalid_owner_projection"}
        encoded = json.dumps(fields, ensure_ascii=False).encode("utf-8")
        if len(encoded) > MAX_OUTPUT_BYTES:
            return {**result, "kind": "too_large", "reason": "structured_output_budget"}
        return {**result, "kind": "structured", "fields": fields, "truncated": truncated}
    left, right = _text(before), _text(after)
    if left is None or right is None:
        return {**result, "kind": "binary"}
    left_lines, right_lines = left.splitlines(keepends=True), right.splitlines(keepends=True)
    if max(len(left_lines), len(right_lines)) > MAX_DIFF_LINES:
        return {**result, "kind": "too_large", "reason": "input_line_budget"}
    if len(left_lines) * len(right_lines) > MAX_DIFF_CELLS:
        return {**result, "kind": "too_large", "reason": "comparison_budget"}
    lines, size, truncated = [], 0, False
    for line in difflib.unified_diff(left_lines, right_lines,
                                     fromfile=before_path if before is not None else "/dev/null",
                                     tofile=after_path if after is not None else "/dev/null"):
        rendered = line + ("\n\\ No newline at end of file\n"
                           if line and not line.endswith(("\n", "\r")) else "")
        amount = len(rendered.encode("utf-8"))
        if size + amount > MAX_OUTPUT_BYTES:
            truncated = True
            break
        lines.append(rendered)
        size += amount
    return {**result, "kind": "text", "unified": "".join(lines), "truncated": truncated}


__all__ = ["compare_versions", "MAX_DIFF_BYTES", "MAX_DIFF_LINES", "MAX_OUTPUT_BYTES"]
