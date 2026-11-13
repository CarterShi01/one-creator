"""Message application use cases shared by HTTP and Contexture MCP."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

from ..api import MessageActor
from ..domain import (
    KINDS, PRIORITIES, STATES, canonical_message, effective_disposition, id_from_ref,
    message_ref as canonical_ref, principal_ref as canonical_principal_ref, timestamp,
)
from .ports import MessageRepository, PrincipalDirectory


@dataclass(slots=True)
class MessageApplication:
    repository: MessageRepository
    actor: Callable[[], MessageActor]
    clock: Callable[[], str]
    principal_exists: PrincipalDirectory
    notification_observer: Callable[[dict], object] | None = None
    audit: Callable[[dict], object] | None = None
    changes: ChangePublisher | None = None

    def _actor_ref(self) -> str:
        return canonical_principal_ref(self.actor().ref)

    def _view(self, message: dict, disposition: dict | None = None) -> dict:
        current = self.clock()
        return {
            "schema": "oc.message-view/1",
            "message": message,
            "disposition": disposition,
            "effective_disposition": effective_disposition(disposition, now=current),
            "observed_at": current,
        }

    def _owned(self, ref: str) -> tuple[dict, dict | None]:
        identity = id_from_ref(ref)
        message = self.repository.get(identity)
        actor_ref = self._actor_ref()
        if message is None or message.get("recipient_ref") != actor_ref:
            raise KeyError(identity)
        return message, self.repository.disposition(identity, actor_ref)

    def publish(self, producer_id: str, **command: object) -> dict:
        recipient = canonical_principal_ref(command.get("recipient_ref"))
        if not self.principal_exists(recipient):
            raise ValueError("recipient_ref is not an active Account principal")
        message = canonical_message(dict(command), producer_id=producer_id, now=self.clock())
        result = self.repository.put(message)
        if result["created"]:
            emit_change(self.changes, "message", result["message"]["ref"])
        if result["created"] and self.notification_observer is not None:
            try:
                self.notification_observer(result["message"])
            except Exception:
                pass
        return {"ok": True, "created": result["created"], "message": result["message"]}

    def resolve(self, producer_id: str, source_event_key: str,
                resolved_at: str = "") -> dict:
        return self._source_transition(
            producer_id, source_event_key, "resolved", resolved_at or self.clock(), "",
        )

    def withdraw(self, producer_id: str, source_event_key: str, reason_code: str,
                 withdrawn_at: str = "") -> dict:
        return self._source_transition(
            producer_id, source_event_key, "withdrawn", withdrawn_at or self.clock(), reason_code,
        )

    def _source_transition(self, producer_id: str, source_event_key: str,
                           state: str, at: str, reason_code: str) -> dict:
        producer = str(producer_id or "").strip()
        source = str(source_event_key or "").strip()
        if not producer or not source:
            raise ValueError("producer_id and source_event_key are required")
        message = self.repository.get_by_source(producer, source)
        if message is None:
            raise KeyError(source)
        result = self.repository.transition(
            message["message_id"], producer, state, timestamp(at, f"{state}_at"), reason_code,
        )
        emit_change(self.changes, "message", result["message"]["ref"], outcome=result)
        return {"ok": True, **result}

    def open_for(self, producer_id: str, message_type: str,
                 subject_ref: str) -> tuple[dict, ...]:
        return self.repository.open_for(
            str(producer_id or "").strip(), str(message_type or "").strip(),
            str(subject_ref or "").strip(),
        )

    def open(self, producer_id: str, message_type: str) -> tuple[dict, ...]:
        return self.repository.open(
            str(producer_id or "").strip(), str(message_type or "").strip(),
        )

    def list_messages(self, state: str = "open", kind: str = "", priority: str = "",
                      cursor: str = "", limit: int = 100,
                      include_snoozed: bool = False) -> dict:
        selected_state = str(state or "open").strip().lower()
        selected_kind = str(kind or "").strip().lower()
        selected_priority = str(priority or "").strip().lower()
        if selected_state not in {*STATES, "all"}:
            raise ValueError("state must be open, resolved, withdrawn or all")
        if selected_kind and selected_kind not in KINDS:
            raise ValueError("unknown Message kind")
        if selected_priority and selected_priority not in PRIORITIES:
            raise ValueError("unknown Message priority")
        bounded = max(1, min(int(limit), 200))
        actor_ref = self._actor_ref()
        rows, next_cursor = self.repository.list(
            actor_ref, selected_state, selected_kind, selected_priority, bounded,
            str(cursor or ""), bool(include_snoozed), self.clock(),
        )
        return {
            "ok": True,
            "schema": "oc.message-page/1",
            "messages": [self._view(message, disposition) for message, disposition in rows],
            "next_cursor": next_cursor or None,
            "source": {"ok": True, "state": "ready", "owner": "message"},
        }

    def get_message(self, message_ref: str) -> dict:
        message, disposition = self._owned(canonical_ref(message_ref))
        return {"ok": True, **self._view(message, disposition)}

    def mark_read(self, message_ref: str, expected_revision: int,
                  idempotency_key: str) -> dict:
        return self._disposition(message_ref, "read", expected_revision, idempotency_key)

    def snooze(self, message_ref: str, until: str, expected_revision: int,
               idempotency_key: str) -> dict:
        normalized_until = timestamp(until, "until")
        if normalized_until <= timestamp(self.clock(), "now"):
            raise ValueError("until must be in the future")
        return self._disposition(
            message_ref, "snooze", expected_revision, idempotency_key, normalized_until,
        )

    def acknowledge(self, message_ref: str, expected_revision: int,
                    idempotency_key: str) -> dict:
        return self._disposition(
            message_ref, "acknowledge", expected_revision, idempotency_key,
        )

    def _disposition(self, ref: str, operation: str, expected_revision: int,
                     idempotency_key: str, until: str = "") -> dict:
        identity = id_from_ref(ref)
        message, _ = self._owned("message://" + identity)
        actor_ref = self._actor_ref()
        result = self.repository.apply_disposition(
            identity, actor_ref, operation, int(expected_revision),
            str(idempotency_key or "").strip(), self.clock(), until,
        )
        emit_change(self.changes, "message", result["message"]["ref"], outcome=result)
        view = self._view(result["message"], result["disposition"])
        if self.audit is not None and not result.get("replayed"):
            try:
                self.audit({
                    "actor": actor_ref, "operation": operation, "message_ref": message["ref"],
                    "revision": result["disposition"]["revision"], "outcome": "applied",
                    "timestamp": self.clock(), "receipt_ref": result["receipt_ref"],
                })
            except Exception:
                # The command receipt is the transactional Message audit. The
                # cross-domain Audit projection is metadata-only and best effort.
                pass
        return {"ok": True, "changed": result["changed"], "replayed": result["replayed"],
                "receipt_ref": result["receipt_ref"], **view}


__all__ = ["MessageApplication"]
