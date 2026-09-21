"""Stable OC error categories for external Tool calls."""

from __future__ import annotations


class ExternalToolError(RuntimeError):
    def __init__(self, code: str, binding_id: str, detail: str) -> None:
        self.code = code
        self.binding_id = binding_id
        self.detail = detail
        super().__init__(f"external tool {binding_id}: {code} — {detail}")


__all__ = ["ExternalToolError"]
