"""Stable Notebook refs and path validation."""

from __future__ import annotations

import unicodedata
from urllib.parse import quote, unquote


def normalize_path(value) -> str:
    text = unicodedata.normalize("NFC", str(value or ""))
    if not text or text.startswith("/") or "\\" in text or "\x00" in text:
        raise ValueError("invalid Notebook path")
    parts = text.split("/")
    if any(part in ("", ".", "..") or any(ord(ch) < 32 for ch in part)
           for part in parts):
        raise ValueError("invalid Notebook path")
    if not text.endswith(".md"):
        raise ValueError("Notebook documents must be Markdown")
    return text


def notebook_ref(path) -> str:
    return "notebook://%s" % "/".join(
        quote(part, safe="-._~") for part in normalize_path(path).split("/"))


def parse_notebook_ref(value) -> str:
    text = str(value or "")
    if not text.startswith("notebook://"):
        raise ValueError("invalid Notebook ref")
    raw = text[len("notebook://"):].lstrip("/")
    parts = [unquote(part) for part in raw.split("/")]
    if any("/" in part or "\\" in part for part in parts):
        raise ValueError("encoded path separator is forbidden")
    return normalize_path("/".join(parts))
