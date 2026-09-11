"""Transport-neutral reliable-message records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Mapping


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True, slots=True)
class OutboxMessage:
    message_id: str
    topic: str
    payload: Mapping[str, object]
    created_at: str
    attempts: int = 0
    lease_token: str | None = None

    def __post_init__(self) -> None:
        if not self.message_id.strip() or not self.topic.strip():
            raise ValueError("outbox message_id and topic are required")

    def canonical_payload(self) -> str:
        return json.dumps(self.payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


__all__ = ["OutboxMessage", "utc_now"]
