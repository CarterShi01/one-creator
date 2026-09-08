"""Ports and deterministic identities for Work planning evidence."""

from __future__ import annotations

import hashlib
import json
from typing import Protocol


class PlanReceiptRepository(Protocol):
    def append_commit(self, receipt: dict) -> dict: ...
    def append_change(self, event: dict) -> dict: ...
    def get_commit(self, project: str, plan_digest: str) -> dict | None: ...
    def list_changes(self, project: str, task_id: str, limit: int = 200) -> list[dict]: ...


def evidence_id(kind: str, payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return f"{kind}:{hashlib.sha256(encoded).hexdigest()}"


__all__ = ["PlanReceiptRepository", "evidence_id"]