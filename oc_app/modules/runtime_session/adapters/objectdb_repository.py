"""Central Object DB persistence for OC-owned runtime relationships only."""

from __future__ import annotations

import contextlib
import json
import sqlite3
from pathlib import Path

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from ..domain import (
    ManagedSessionBinding, RuntimeBindingConflict, RuntimeHostLink,
    RuntimeSessionIntent, RuntimeSessionOrchestration,
)


class ObjectDbRuntimeRepository:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = path

    @staticmethod
    def _binding(row) -> ManagedSessionBinding:
        return ManagedSessionBinding.model_validate_json(row["doc"])

    @staticmethod
    def _link(row) -> RuntimeHostLink:
        return RuntimeHostLink.model_validate_json(row["doc"])

    @staticmethod
    def _orchestration(row) -> RuntimeSessionOrchestration:
        return RuntimeSessionOrchestration.model_validate_json(row["doc"])

    def binding(self, owner_ref: str, binding_id: str) -> ManagedSessionBinding | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM runtime_session_binding WHERE owner_ref=? AND binding_id=?",
                (owner_ref, binding_id),
            ).fetchone()
        return self._binding(row) if row else None

    def binding_by_idempotency(self, owner_ref: str, key: str) -> ManagedSessionBinding | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM runtime_session_binding WHERE owner_ref=? AND idempotency_key=?",
                (owner_ref, key),
            ).fetchone()
        return self._binding(row) if row else None

    def binding_by_provider_ref(self, owner_ref: str, provider: str,
                                provider_ref: str) -> ManagedSessionBinding | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM runtime_session_binding "
                "WHERE owner_ref=? AND provider=? AND provider_session_ref=?",
                (owner_ref, provider, provider_ref),
            ).fetchone()
        return self._binding(row) if row else None

    def bindings(self, owner_ref: str, *, project_ref: str | None = None,
                 include_released: bool = False, limit: int = 200) -> list[ManagedSessionBinding]:
        clauses, values = ["owner_ref=?"], [owner_ref]
        if project_ref:
            clauses.append("project_ref=?"); values.append(project_ref)
        if not include_released:
            clauses.append("relationship != 'released'")
        values.append(max(1, min(int(limit), 500)))
        with contextlib.closing(connect(self._path)) as connection:
            rows = connection.execute(
                "SELECT doc FROM runtime_session_binding WHERE " + " AND ".join(clauses)
                + " ORDER BY created_at DESC LIMIT ?", tuple(values),
            ).fetchall()
        return [self._binding(row) for row in rows]

    def put_binding(self, binding: ManagedSessionBinding) -> None:
        document = binding.model_dump_json(exclude_none=True)
        try:
            with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
                connection.execute(
                    "INSERT INTO runtime_session_binding("
                    "owner_ref,binding_id,provider,provider_session_ref,origin,project_ref,workitem_ref,"
                    "card_ref,role_ref,conversation_ref,executor_kind,placement_json,autonomy,"
                    "agent_spec_revision,policy_revision,idempotency_key,relationship,"
                    "last_control_receipt_json,revision,created_at,released_at,doc) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        binding.owner_ref, binding.binding_id, binding.provider,
                        binding.provider_session_ref, binding.origin, binding.project_ref,
                        binding.workitem_ref, binding.card_ref, binding.role_ref,
                        binding.conversation_ref, binding.executor_kind,
                        json.dumps(binding.placement, ensure_ascii=False, sort_keys=True),
                        binding.autonomy, binding.agent_spec_revision, binding.policy_revision,
                        binding.idempotency_key, binding.relationship,
                        json.dumps(binding.last_control_receipt, ensure_ascii=False, sort_keys=True)
                        if binding.last_control_receipt is not None else None,
                        binding.revision, binding.created_at, binding.released_at, document,
                    ),
                )
        except sqlite3.IntegrityError as error:
            raise RuntimeBindingConflict("runtime binding identity or idempotency conflict") from error

    def update_binding(self, binding: ManagedSessionBinding, *, expected_revision: int) -> None:
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            result = connection.execute(
                "UPDATE runtime_session_binding SET relationship=?,last_control_receipt_json=?,"
                "revision=?,released_at=?,doc=? WHERE owner_ref=? AND binding_id=? AND revision=?",
                (
                    binding.relationship,
                    json.dumps(binding.last_control_receipt, ensure_ascii=False, sort_keys=True)
                    if binding.last_control_receipt is not None else None,
                    binding.revision, binding.released_at,
                    binding.model_dump_json(exclude_none=True), binding.owner_ref,
                    binding.binding_id, expected_revision,
                ),
            )
            if result.rowcount != 1:
                raise RuntimeBindingConflict("runtime binding revision conflict")

    def intent(self, owner_ref: str, key: str) -> RuntimeSessionIntent | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM runtime_session_intent WHERE owner_ref=? AND idempotency_key=?",
                (owner_ref, key),
            ).fetchone()
        return RuntimeSessionIntent.model_validate_json(row["doc"]) if row else None

    def reserve_intent(self, intent: RuntimeSessionIntent) -> tuple[RuntimeSessionIntent, bool]:
        """Atomically win one create attempt or return the existing reservation."""
        try:
            with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
                row = connection.execute(
                    "SELECT doc FROM runtime_session_intent WHERE owner_ref=? AND idempotency_key=?",
                    (intent.owner_ref, intent.idempotency_key),
                ).fetchone()
                if row is not None:
                    existing = RuntimeSessionIntent.model_validate_json(row["doc"])
                    if existing.intent_digest != intent.intent_digest:
                        raise RuntimeBindingConflict(
                            "runtime idempotency key already has a different intent digest"
                        )
                    return existing, False
                connection.execute(
                    "INSERT INTO runtime_session_intent(owner_ref,idempotency_key,intent_digest,provider,"
                    "state,provider_session_ref,binding_id,revision,created_at,updated_at,last_error_code,doc) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (intent.owner_ref, intent.idempotency_key, intent.intent_digest, intent.provider,
                     intent.state, intent.provider_session_ref, intent.binding_id, intent.revision,
                     intent.created_at, intent.updated_at, intent.last_error_code,
                     intent.model_dump_json(exclude_none=True)),
                )
                return intent, True
        except sqlite3.IntegrityError as error:
            raise RuntimeBindingConflict(
                "runtime create intent already exists under another idempotency key"
            ) from error

    def update_intent(self, intent: RuntimeSessionIntent, *, expected_revision: int) -> None:
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            result = connection.execute(
                "UPDATE runtime_session_intent SET state=?,provider_session_ref=?,binding_id=?,"
                "revision=?,updated_at=?,last_error_code=?,doc=? "
                "WHERE owner_ref=? AND idempotency_key=? AND revision=?",
                (intent.state, intent.provider_session_ref, intent.binding_id, intent.revision,
                 intent.updated_at, intent.last_error_code,
                 intent.model_dump_json(exclude_none=True), intent.owner_ref,
                 intent.idempotency_key, expected_revision),
            )
            if result.rowcount != 1:
                raise RuntimeBindingConflict("runtime intent revision conflict")

    def finalize_intent(self, binding: ManagedSessionBinding, *, expected_revision: int,
                        updated_at: str) -> tuple[ManagedSessionBinding, RuntimeSessionIntent]:
        """Atomically insert/adopt a Binding and mark its create Intent bound.

        The Provider call cannot share this transaction.  Once a Provider Session
        is known, however, the two OC-owned relationship records must never land
        independently: a crash between them would otherwise leave a durable
        Binding with an apparently pending Intent.
        """
        try:
            with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
                row = connection.execute(
                    "SELECT doc FROM runtime_session_intent "
                    "WHERE owner_ref=? AND idempotency_key=?",
                    (binding.owner_ref, binding.idempotency_key),
                ).fetchone()
                if row is None:
                    raise RuntimeBindingConflict("runtime create intent is missing")
                current = RuntimeSessionIntent.model_validate_json(row["doc"])
                existing_row = connection.execute(
                    "SELECT doc FROM runtime_session_binding "
                    "WHERE owner_ref=? AND idempotency_key=?",
                    (binding.owner_ref, binding.idempotency_key),
                ).fetchone()
                selected = self._binding(existing_row) if existing_row else binding
                if selected.provider_session_ref != binding.provider_session_ref:
                    raise RuntimeBindingConflict(
                        "runtime intent is already bound to another Provider Session"
                    )
                if current.state == "bound":
                    if current.binding_id != selected.binding_id:
                        raise RuntimeBindingConflict("bound runtime intent has a different binding")
                    return selected, current
                if current.revision != expected_revision:
                    raise RuntimeBindingConflict("runtime intent revision conflict")
                if existing_row is None:
                    document = selected.model_dump_json(exclude_none=True)
                    connection.execute(
                        "INSERT INTO runtime_session_binding("
                        "owner_ref,binding_id,provider,provider_session_ref,origin,project_ref,workitem_ref,"
                        "card_ref,role_ref,conversation_ref,executor_kind,placement_json,autonomy,"
                        "agent_spec_revision,policy_revision,idempotency_key,relationship,"
                        "last_control_receipt_json,revision,created_at,released_at,doc) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            selected.owner_ref, selected.binding_id, selected.provider,
                            selected.provider_session_ref, selected.origin, selected.project_ref,
                            selected.workitem_ref, selected.card_ref, selected.role_ref,
                            selected.conversation_ref, selected.executor_kind,
                            json.dumps(selected.placement, ensure_ascii=False, sort_keys=True),
                            selected.autonomy, selected.agent_spec_revision, selected.policy_revision,
                            selected.idempotency_key, selected.relationship,
                            json.dumps(selected.last_control_receipt, ensure_ascii=False, sort_keys=True)
                            if selected.last_control_receipt is not None else None,
                            selected.revision, selected.created_at, selected.released_at, document,
                        ),
                    )
                updated = current.model_copy(update={
                    "state": "bound", "provider_session_ref": selected.provider_session_ref,
                    "binding_id": selected.binding_id, "revision": current.revision + 1,
                    "updated_at": updated_at, "last_error_code": None,
                    "dispatch_state": "committed",
                })
                result = connection.execute(
                    "UPDATE runtime_session_intent SET state=?,provider_session_ref=?,binding_id=?,"
                    "revision=?,updated_at=?,last_error_code=?,doc=? "
                    "WHERE owner_ref=? AND idempotency_key=? AND revision=?",
                    (updated.state, updated.provider_session_ref, updated.binding_id,
                     updated.revision, updated.updated_at, updated.last_error_code,
                     updated.model_dump_json(exclude_none=True), updated.owner_ref,
                     updated.idempotency_key, expected_revision),
                )
                if result.rowcount != 1:
                    raise RuntimeBindingConflict("runtime intent revision conflict")
                return selected, updated
        except sqlite3.IntegrityError as error:
            raise RuntimeBindingConflict(
                "runtime binding identity, Provider Session, or idempotency conflict"
            ) from error
        except sqlite3.DatabaseError as error:
            raise RuntimeBindingConflict("runtime intent finalization transaction failed") from error

    def pending_intents(self, *, provider: str, limit: int = 100) -> list[RuntimeSessionIntent]:
        with contextlib.closing(connect(self._path)) as connection:
            rows = connection.execute(
                "SELECT doc FROM runtime_session_intent WHERE provider=? AND state IN ('requested','created') "
                "ORDER BY updated_at LIMIT ?", (provider, max(1, min(int(limit), 500))),
            ).fetchall()
        return [RuntimeSessionIntent.model_validate_json(row["doc"]) for row in rows]

    def host_link(self, owner_ref: str, provider: str, provider_host_ref: str) -> RuntimeHostLink | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM runtime_host_link WHERE owner_ref=? AND provider=? AND provider_host_ref=?",
                (owner_ref, provider, provider_host_ref),
            ).fetchone()
        return self._link(row) if row else None

    def host_links(self, owner_ref: str) -> list[RuntimeHostLink]:
        with contextlib.closing(connect(self._path)) as connection:
            rows = connection.execute(
                "SELECT doc FROM runtime_host_link WHERE owner_ref=? ORDER BY machine_ref",
                (owner_ref,),
            ).fetchall()
        return [self._link(row) for row in rows]

    def put_host_link(self, link: RuntimeHostLink) -> None:
        try:
            with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
                connection.execute(
                    "INSERT INTO runtime_host_link(owner_ref,provider,provider_host_ref,machine_ref,"
                    "paired_by,created_at,revision,doc) VALUES(?,?,?,?,?,?,?,?)",
                    (link.owner_ref, link.provider, link.provider_host_ref, link.machine_ref,
                     link.paired_by, link.created_at, link.revision,
                     link.model_dump_json(exclude_none=True)),
                )
        except sqlite3.IntegrityError as error:
            raise RuntimeBindingConflict("runtime Host or Machine is already linked") from error

    def update_host_link(self, link: RuntimeHostLink, *, expected_revision: int) -> None:
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            result = connection.execute(
                "UPDATE runtime_host_link SET machine_ref=?,paired_by=?,revision=?,doc=? "
                "WHERE owner_ref=? AND provider=? AND provider_host_ref=? AND revision=?",
                (link.machine_ref, link.paired_by, link.revision,
                 link.model_dump_json(exclude_none=True), link.owner_ref, link.provider,
                 link.provider_host_ref, expected_revision),
            )
            if result.rowcount != 1:
                raise RuntimeBindingConflict("runtime Host link revision conflict")

    def orchestration(self, owner_ref: str,
                      orchestration_id: str) -> RuntimeSessionOrchestration | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM runtime_session_orchestration "
                "WHERE owner_ref=? AND orchestration_id=?",
                (owner_ref, orchestration_id),
            ).fetchone()
        return self._orchestration(row) if row else None

    def orchestration_by_idempotency(
        self, owner_ref: str, key: str,
    ) -> RuntimeSessionOrchestration | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM runtime_session_orchestration "
                "WHERE owner_ref=? AND idempotency_key=?",
                (owner_ref, key),
            ).fetchone()
        return self._orchestration(row) if row else None

    def orchestrations(self, owner_ref: str, *, project_ref: str | None = None,
                       workitem_ref: str | None = None,
                       include_released: bool = False,
                       limit: int = 200) -> list[RuntimeSessionOrchestration]:
        clauses, values = ["owner_ref=?"], [owner_ref]
        if project_ref is not None:
            clauses.append("project_ref=?"); values.append(project_ref)
        if workitem_ref is not None:
            clauses.append("workitem_ref=?"); values.append(workitem_ref)
        if not include_released:
            clauses.append("relationship != 'released'")
        values.append(max(1, min(int(limit), 500)))
        with contextlib.closing(connect(self._path)) as connection:
            rows = connection.execute(
                "SELECT doc FROM runtime_session_orchestration WHERE "
                + " AND ".join(clauses) + " ORDER BY updated_at DESC LIMIT ?",
                tuple(values),
            ).fetchall()
        return [self._orchestration(row) for row in rows]

    def put_orchestration(self, value: RuntimeSessionOrchestration) -> None:
        try:
            with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
                connection.execute(
                    "INSERT INTO runtime_session_orchestration("
                    "owner_ref,orchestration_id,project_ref,workitem_ref,card_ref,state,relationship,"
                    "idempotency_key,revision,created_at,updated_at,doc) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (value.owner_ref, value.orchestration_id, value.project_ref,
                     value.workitem_ref, value.card_ref, value.state, value.relationship,
                     value.idempotency_key, value.revision, value.created_at,
                     value.updated_at, value.model_dump_json(exclude_none=True)),
                )
        except sqlite3.IntegrityError as error:
            raise RuntimeBindingConflict(
                "runtime orchestration identity or idempotency conflict"
            ) from error

    def update_orchestration(self, value: RuntimeSessionOrchestration, *,
                             expected_revision: int) -> None:
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            result = connection.execute(
                "UPDATE runtime_session_orchestration SET state=?,relationship=?,revision=?,updated_at=?,doc=? "
                "WHERE owner_ref=? AND orchestration_id=? AND revision=?",
                (value.state, value.relationship, value.revision, value.updated_at,
                 value.model_dump_json(exclude_none=True), value.owner_ref,
                 value.orchestration_id, expected_revision),
            )
            if result.rowcount != 1:
                raise RuntimeBindingConflict("runtime orchestration revision conflict")


__all__ = ["ObjectDbRuntimeRepository"]
