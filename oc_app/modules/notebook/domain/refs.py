from __future__ import annotations

import unicodedata
from urllib.parse import quote, unquote


def normalize_path(value: object) -> str:
    text = unicodedata.normalize("NFC", str(value or ""))
    if not text or text.startswith("/") or "\\" in text or "\x00" in text or not text.endswith(".md"): raise ValueError("invalid Notebook path")
    if any(part in {"", ".", ".."} or any(ord(char) < 32 for char in part) for part in text.split("/")): raise ValueError("invalid Notebook path")
    return text


def notebook_ref(path: object) -> str: return "notebook://" + "/".join(quote(part, safe="-._~") for part in normalize_path(path).split("/"))


def parse_notebook_ref(value: object) -> str:
    text = str(value or "")
    if not text.startswith("notebook://"): raise ValueError("invalid Notebook ref")
    parts = [unquote(part) for part in text[len("notebook://"):].lstrip("/").split("/")]
    if any("/" in part or "\\" in part for part in parts): raise ValueError("encoded path separator is forbidden")
    return normalize_path("/".join(parts))
