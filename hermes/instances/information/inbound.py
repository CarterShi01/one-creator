"""Durable transport envelopes accepted by Information Hermes.

Connectors know only this transport contract.  InfoInteractionOfficer turns the
envelope into OC Information state through Contexture; the connector never
calls an OC domain API.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import threading


def canonical_envelope(value: object) -> dict:
    row = value if isinstance(value, dict) else {}
    transport = str(row.get("transport") or "").strip().lower()
    transport_event_id = str(row.get("transport_event_id") or "").strip()
    payload = row.get("payload")
    if not transport or not transport_event_id or not isinstance(payload, dict):
        raise ValueError("transport, transport_event_id and object payload are required")
    if len(transport) > 64 or len(transport_event_id) > 512:
        raise ValueError("transport identity is too long")
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(encoded.encode()) > 64 * 1024:
        raise ValueError("transport payload exceeds 64 KiB")
    envelope_id = "inbound_" + hashlib.sha256(
        f"{transport}\0{transport_event_id}".encode()
    ).hexdigest()[:24]
    return {
        "schema": "oc.information-inbound/1",
        "envelope_id": envelope_id,
        "transport": transport,
        "transport_event_id": transport_event_id,
        "event_type": str(row.get("event_type") or "message").strip().lower()[:64],
        "occurred_at": str(row.get("occurred_at") or "")[:64],
        "reply_ref": str(row.get("reply_ref") or "")[:1000],
        "payload": payload,
        "payload_digest": hashlib.sha256(encoded.encode()).hexdigest(),
        "state": "pending",
    }


class InboundSpool:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _path(self, envelope_id: str) -> Path:
        if not envelope_id.startswith("inbound_") or "/" in envelope_id:
            raise ValueError("invalid Information inbound id")
        return self.root / f"{envelope_id}.json"

    def put(self, envelope: dict) -> tuple[dict, bool]:
        path = self._path(str(envelope["envelope_id"]))
        with self._lock:
            if path.exists():
                current = json.loads(path.read_text(encoding="utf-8"))
                if current.get("payload_digest") != envelope.get("payload_digest"):
                    raise ValueError("Information inbound idempotency conflict")
                return current, False
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")
            temporary.replace(path)
        return envelope, True

    def pending(self, limit: int = 20) -> list[dict]:
        rows = []
        with self._lock:
            for path in sorted(self.root.glob("inbound_*.json")):
                row = json.loads(path.read_text(encoding="utf-8"))
                if row.get("state") == "pending":
                    rows.append(row)
                    if len(rows) >= limit:
                        break
        return rows

    def mark_dispatched(self, envelope_id: str, run: dict) -> dict:
        path = self._path(envelope_id)
        with self._lock:
            row = json.loads(path.read_text(encoding="utf-8"))
            row.update(state="dispatched", run_id=str(run.get("run_id") or ""),
                       session_id=str(run.get("session_id") or ""))
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
            temporary.replace(path)
        return row


__all__ = ["InboundSpool", "canonical_envelope"]
