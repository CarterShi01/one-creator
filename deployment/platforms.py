"""Small host facts shared by doctor and lifecycle executors."""

from __future__ import annotations

import platform


def normalize_architecture(value: str) -> str:
    value = value.lower()
    return {
        "x86_64": "amd64",
        "amd64": "amd64",
        "aarch64": "arm64",
        "arm64": "arm64",
    }.get(value, value)


def current_architecture() -> str:
    return normalize_architecture(platform.machine())
