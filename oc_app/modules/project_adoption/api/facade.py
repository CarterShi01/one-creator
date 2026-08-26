"""Callable Project Adoption contract for its Contexture capability."""

from __future__ import annotations

from typing import Protocol


class ProjectAdoptionAPI(Protocol):
    def start(self, *, source_id: str, machine_ref: str, root_fingerprint: str,
              candidate_cursor_digest: str, scan_summary: dict | None = None) -> dict: ...
    def get(self, run_id: str) -> dict: ...
    def stage(self, *, run_id: str, candidate_cursor_digest: str,
              operations: list[dict], scan_summary: dict | None = None) -> dict: ...
    def abort(self, *, run_id: str, reason: str | None = None) -> dict: ...
    def apply(self, *, run_id: str, plan_digest: str) -> dict: ...
    def finalize(self, *, run_id: str, binding_ticket: str, binding_receipt: dict,
                 candidate_cursor_digest: str) -> dict: ...


__all__ = ["ProjectAdoptionAPI"]
