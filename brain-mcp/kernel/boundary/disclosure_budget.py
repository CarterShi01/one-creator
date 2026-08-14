"""Byte-budget helpers shared by owner Resources and ContextPack disclosure."""
from __future__ import annotations


DEFAULT_RESOURCE_BUDGET = 256 * 1024


def trim_text(value, byte_budget=DEFAULT_RESOURCE_BUDGET):
    if type(byte_budget) is not int or byte_budget < 1:
        raise ValueError("byte_budget must be a positive integer")
    raw = str(value or "").encode("utf-8")
    if len(raw) <= byte_budget:
        return raw.decode("utf-8"), False, len(raw)
    text = raw[:byte_budget].decode("utf-8", "ignore")
    return text, True, len(text.encode("utf-8"))


__all__ = ["DEFAULT_RESOURCE_BUDGET", "trim_text"]
