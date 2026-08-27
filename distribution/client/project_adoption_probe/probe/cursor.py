"""Candidate/committed cursor persistence with explicit CAS."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from distribution.client.state.layout import ClientLayout, atomic_private_write


class CursorConflictError(RuntimeError):
    pass


class CursorStore:
    def __init__(self, layout: ClientLayout | None = None) -> None:
        self.layout = (layout or ClientLayout.resolve()).ensure()

    def _path(self, source_id: str) -> Path:
        safe = hashlib.sha256(source_id.encode()).hexdigest()
        return self.layout.adoption_checkpoints / f"{safe}.json"

    def read(self, source_id: str) -> dict:
        try:
            return json.loads(self._path(source_id).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"schema": "oc.adoption.local-checkpoint/1", "source_id": source_id,
                    "candidate": {}, "committed": {}, "committed_digest": ""}

    def save_candidate(self, source_id: str, candidate: dict) -> dict:
        value = self.read(source_id)
        value["candidate"] = candidate
        value["candidate_digest"] = _digest(candidate)
        atomic_private_write(self._path(source_id), _encode(value))
        return value

    def commit(self, source_id: str, *, candidate_digest: str,
               expected_committed_digest: str, server_receipt: dict) -> dict:
        value = self.read(source_id)
        if value.get("candidate_digest") != candidate_digest:
            raise CursorConflictError("candidate cursor digest changed")
        if value.get("committed_digest", "") != expected_committed_digest:
            raise CursorConflictError("committed cursor digest changed")
        receipt_digest = server_receipt.get("receipt_digest")
        unsigned_receipt = {key: item for key, item in server_receipt.items()
                            if key != "receipt_digest"}
        if (server_receipt.get("schema") != "oc.adoption.commit-receipt/1"
                or not isinstance(receipt_digest, str)
                or receipt_digest != _digest(unsigned_receipt)
                or server_receipt.get("source_id") != source_id
                or server_receipt.get("cursor_digest") != candidate_digest
                or server_receipt.get("state") != "finalized"):
            raise CursorConflictError("server receipt does not authorize this cursor")
        value["committed"] = value["candidate"]
        value["committed_digest"] = candidate_digest
        value["server_receipt_digest"] = receipt_digest
        atomic_private_write(self._path(source_id), _encode(value))
        return value


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def _encode(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode()


__all__ = ["CursorConflictError", "CursorStore"]
