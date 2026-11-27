"""Synchronous postcommit evidence contract for resource-owning applications."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
import json
from typing import Any

from contexture import current_principal

from .change_operations import OperationEvidenceError
from .operation_context import current_operation

ChangeRecorder = Callable[..., dict]


@contextmanager
def owner_mutation_scope(*, actor: Callable[[], str], path: str,
                         parent_path: str | Callable[[], str | None] | None = None):
    """Fence one synchronous native write against finish/scope races."""
    context = current_operation()
    if context is None:
        yield
        return
    with context.journal.journal.store.locked(create=True):
        parent = parent_path() if callable(parent_path) else parent_path
        context.journal.require_owner_scope(actor=actor(), path=path, parent_path=parent)
        yield


def owner_actor(resolve: Callable[[], str] | None = None) -> str:
    if resolve is not None:
        return str(resolve()).removeprefix("principal://")
    principal = current_principal()
    if principal is None or not principal.subject:
        raise PermissionError("a committed owner projection needs its actual actor")
    return str(principal.subject).removeprefix("principal://")


def record_owner_change(
    recorder: ChangeRecorder | None, *, actor: str, path: str, resource_ref: str,
    before: dict | None, after: dict | None,
    before_version: dict | None = None, after_version: dict | None = None,
    idempotency_key: str | None = None,
    intent: str | None = None, owner_history_id: str | None = None,
    parent_path: str | None = None,
) -> dict | None:
    """Owners supply a whitelist projection, never raw account/lease records.

    Compare business fields before adding version metadata: native revision or
    timestamp movement alone is not a human change. Callback failures happen
    after the owner commit and must never be presented as a safe business retry.
    """
    if recorder is None or before == after:
        return None

    def content(fields: dict | None, version: dict | None) -> bytes | None:
        if fields is None:
            return None
        value: dict[str, Any] = {"schema": "oc.owner-projection/1", "fields": fields}
        if version is not None:
            value["version"] = version
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                          allow_nan=False).encode("utf-8")

    try:
        options: dict[str, Any] = {}
        if idempotency_key is not None:
            options["idempotency_key"] = idempotency_key
        if intent is not None:
            options["intent"] = "".join(" " if ord(char) < 32 else char for char in intent)[:500]
        if owner_history_id is not None:
            options["owner_history_id"] = owner_history_id
        if parent_path is not None:
            options["parent_path"] = parent_path
        revision = (after_version or {}).get("revision")
        if revision is not None and str(revision).isdigit() and int(revision) > 0:
            options["version_order"] = int(revision)
        return recorder(
            actor=actor, path=path, resource_ref=resource_ref,
            before=content(before, before_version), after=content(after, after_version),
            projection="structured", **options,
        )
    except OperationEvidenceError:
        raise
    except Exception as error:
        raise OperationEvidenceError(
            "resource owner committed its change but its version report is incomplete; do not blindly retry"
        ) from error


__all__ = ["ChangeRecorder", "owner_actor", "owner_mutation_scope", "record_owner_change"]
