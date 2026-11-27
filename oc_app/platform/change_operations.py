"""Persistent, authorized human change reports over immutable mutation evidence.

Cross-request association uses an explicit Operation id and call key. ContextVar
binding is only an in-process adapter around an already authenticated owner call.
It is not expected to survive HTTP, MCP, a thread boundary or a process restart.
"""

from __future__ import annotations

import base64
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import mimetypes
from typing import Any
from uuid import uuid4

from contexture import current_principal
from storage import normalize_relative_path

from .file_history import digest_of
from .operation_context import OperationContext, bind_operation, current_operation
from .operation_diff import MAX_DIFF_BYTES, compare_versions
from .operation_history import (
    MAX_CALLS, MAX_MUTATIONS, OperationConflict, OperationJournal, OperationLimit,
    has_commits, instant, operation_view, resource_deltas,
)

_ACTIVE = frozenset({"open", "partial", "failed"})
_ACTIONS = frozenset({"write", "upload", "append", "mkdir", "move", "trash"})
_SEGMENT_PAGE = 10


class OperationEvidenceError(RuntimeError):
    """The business effect happened, but its durable report is incomplete."""

    committed = True
    retry_safe = False

    def __init__(self, message: str, *, operation_id: str | None = None):
        super().__init__(message)
        self.operation_id = operation_id


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _path(value: str) -> str:
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError("invalid Operation resource path")
    result = normalize_relative_path(value)
    if any(part.startswith(".") for part in result.split("/")):
        raise ValueError("Operation resource paths cannot address hidden state")
    if result.split("/", 1)[0] not in {"projects", "team", "work", "agents"}:
        raise ValueError("unsupported Operation resource area")
    return result


def _covers(scope: list[str] | tuple[str, ...], path: str) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in scope)


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _error(error: Exception, *, committed=False, safe_message: str | None = None) -> dict:
    return {"type": type(error).__name__, "message": (safe_message if safe_message is not None else str(error))[:300],
            "committed": committed or bool(getattr(error, "committed", False))}


class ChangeOperations:
    """Application service; ``authorize(path, action)`` must consult live owners.

    ``action`` is ``read`` (list/detail), ``version`` (each old/new content side)
    or ``write`` (scope and retry validation; the owner also authorizes its write).
    A mixed-scope report is hidden in its entirety if any scope is no longer
    readable. This deliberately avoids leaking its intent, paths or total count.
    """

    def __init__(self, *, history: Any, tenant_id: str,
                 authorize: Callable[[str, str], None], project_api: Any = None,
                 clock: Callable[[], str] | None = None, changes: Any = None):
        if not tenant_id or not callable(authorize):
            raise ValueError("Operation history needs a tenant and live authorization")
        self.history, self.tenant_id = history, tenant_id
        self.authorize, self.project_api = authorize, project_api
        self.clock, self.changes = clock or _now, changes
        self.journal = OperationJournal(history, self.clock)
        previous = getattr(history, "operations", None)
        if previous is not None and previous is not self:
            raise ValueError("FileHistory is already bound to an Operation journal")
        history.operations = self

    def _identity(self, actor: str | None = None) -> dict:
        principal = current_principal()
        if principal is None:
            if not actor:
                raise PermissionError("authenticated Operation caller required")
            subject, client, kind, credential = actor, "", "internal", ""
        else:
            subject = str(principal.subject or "")
            if not subject:
                raise PermissionError("authenticated Operation subject required")
            if actor and actor.removeprefix("principal://") != subject.removeprefix("principal://"):
                raise PermissionError("Operation actor does not match the caller")
            claims = principal.claims if isinstance(principal.claims, Mapping) else {}
            client, kind = str(principal.client_id or ""), str(claims.get("credential_kind") or "")
            credential = str(claims.get("credential_id") or claims.get("hand") or "")
        return {
            "tenant": self.tenant_id,
            "principal": "principal://" + subject.removeprefix("principal://"),
            "client_id": client, "credential_kind": kind,
            "binding": _fingerprint([client, kind, credential]),
        }

    def _owned(self, operation_id: str, actor: str | None = None) -> dict:
        row = self.journal.get(operation_id)
        if row["identity"] != self._identity(actor):
            raise PermissionError("Operation belongs to another caller or credential")
        return row

    def _readable(self, row: dict, action="read") -> None:
        if row["identity"]["tenant"] != self.tenant_id:
            raise FileNotFoundError("Operation not found")
        principal = current_principal()
        if (row.get("private_until_mutation") and not row["mutations"] and principal is not None
                and "principal://" + str(principal.subject).removeprefix("principal://")
                != row["identity"]["principal"]):
            raise FileNotFoundError("Operation not found")
        try:
            for path in row["scope"]:
                self.authorize(path, action)
            for mutation in row["mutations"]:
                self.authorize(mutation["path"], action)
                if mutation.get("target"):
                    self.authorize(mutation["target"], action)
        except KeyError:
            raise FileNotFoundError("Operation resource no longer exists") from None

    def _active(self, row: dict) -> None:
        if row["status"] not in _ACTIVE or row.get("finished_at") is not None:
            raise OperationConflict("Operation is finished; begin a new intent")
        if instant(row["expires_at"]) <= instant(self.clock()):
            raise OperationConflict("Operation lease expired; read or explicitly resume it")

    def _context(self, row: dict, call_key="") -> OperationContext:
        return OperationContext(self, row["id"], row["intent"], tuple(row["scope"]),
                                row["started_at"], call_key)

    def require_owner_scope(self, *, actor: str, path: str, parent_path: str | None = None) -> None:
        """Trusted owner preflight; actual business permissions stay with that owner."""
        context = current_operation()
        if context is None:
            return
        if context.journal is not self:
            raise PermissionError("Operation journal mismatch")
        with self.journal.store.locked(create=True):
            row = self._owned(context.operation_id, actor)
            self._active(row)
            if not _covers(row["scope"], _path(path)) and not (
                parent_path is not None and _covers(row["scope"], _path(parent_path))
            ):
                raise PermissionError("native mutation is outside this Operation's scope")

    def begin(self, intent: str, scope: list[str], *, source: str = "explicit",
              parent_ref: str | None = None) -> dict:
        return operation_view(self._begin(intent, scope, source=source, parent_ref=parent_ref))

    def _begin(self, intent: str, scope: list[str], *, source: str,
               parent_ref: str | None = None, actor: str | None = None,
               authorize_action: str | None = "read") -> dict:
        if (not isinstance(intent, str) or not 1 <= len(intent.strip()) <= 500
                or any(ord(char) < 32 and char not in "\n\t" for char in intent)):
            raise ValueError("intent must contain 1..500 characters")
        if not isinstance(scope, list) or not 1 <= len(scope) <= 100:
            raise ValueError("scope must contain 1..100 explicit resource paths")
        if not isinstance(source, str) or not 1 <= len(source) <= 100:
            raise ValueError("invalid Operation source")
        if parent_ref is not None and (not isinstance(parent_ref, str) or len(parent_ref) > 500):
            raise ValueError("invalid Operation parent ref")
        paths = sorted({_path(path) for path in scope})
        if authorize_action is not None:
            for path in paths:
                self.authorize(path, authorize_action)
        return self.journal.begin(identity=self._identity(actor), intent=intent.strip(),
                                  scope=paths, source=source, parent_ref=parent_ref)

    def operations(self, path: str = "", *, limit: int = 50,
                   cursor: str | None = None) -> dict:
        self._identity()
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        prefix = _path(path) if path else ""
        if cursor:
            self.journal.path(cursor)
        self.recover()
        entries, skipping = [], bool(cursor)
        with self.journal.store.locked(shared=True):
            for row in self.journal.rows():
                if skipping:
                    if row["id"] == cursor:
                        skipping = False
                    continue
                try:
                    self._readable(row)
                except (PermissionError, FileNotFoundError):
                    continue
                if (row.get("owner_batch") and row["status"] == "completed"
                        and not row["mutations"] and not row["errors"]):
                    continue
                if prefix and not any(
                    _covers([prefix], item) or _covers([item], prefix)
                    for item in row["scope"]
                ):
                    continue
                if len(entries) == limit:
                    return {"operations": entries, "next_cursor": entries[-1]["id"]}
                entries.append(operation_view(row))
        return {"operations": entries, "next_cursor": None}

    def operation(self, operation_id: str) -> dict:
        self._identity()
        self.recover()
        with self.journal.store.locked(shared=True):
            row = self.journal.get(operation_id)
            try:
                self._readable(row)
            except (PermissionError, FileNotFoundError):
                raise FileNotFoundError("Operation not found") from None
            return operation_view(row, detail=True)

    def finish(self, operation_id: str, *, outcome: str = "completed",
               error: str = "", _actor: str | None = None) -> dict:
        if outcome not in {"completed", "failed", "interrupted"}:
            raise ValueError("outcome must be completed, failed or interrupted")
        if not isinstance(error, str) or len(error) > 1000:
            raise ValueError("error must contain at most 1000 characters")
        with self.journal.store.locked(create=True):
            row = self._owned(operation_id, _actor)
            self._readable(row)
            if row["finished_at"] is not None:
                return operation_view(row, detail=True)
            if error:
                row["errors"].append({"type": "OperationFailure", "message": error[:300],
                                      "committed": has_commits(row)})
            unresolved = any(item["state"] in {"prepared", "uncertain"} for item in row["mutations"])
            incomplete = any(item["state"] == "applied" for item in row["mutations"])
            if outcome == "interrupted" or unresolved:
                row["status"] = "interrupted"
            elif outcome == "failed" or row["errors"] or incomplete:
                row["status"] = "partial" if has_commits(row) else "failed"
            else:
                row["status"] = "completed"
            row["finished_at"] = self.clock()
            try:
                self.journal.save(row, renew=False)
            except Exception as failure:
                if has_commits(row):
                    raise OperationEvidenceError("business changes committed but the Operation finish was not saved") from failure
                raise
        self._notify(row)
        return operation_view(row, detail=True)

    def resume(self, operation_id: str) -> dict:
        self.recover()
        with self.journal.store.locked(create=True):
            row = self._owned(operation_id)
            self._readable(row)
            if row["status"] != "interrupted":
                raise OperationConflict("only an interrupted Operation can be resumed")
            if any(item["state"] == "uncertain" for item in row["mutations"]):
                raise OperationConflict("unresolved mutation evidence must not be blindly retried")
            row["status"] = "partial" if row["errors"] and has_commits(row) else "open"
            row["finished_at"] = None
            self.journal.save(row)
        return operation_view(row, detail=True)

    @contextmanager
    def batch(self, *, intent: str, scope: list[str], actor: str | None = None,
              source: str = "owner-batch", operation_id: str | None = None,
              authorize_action: str = "write") -> Iterator[dict]:
        """Bind one trusted synchronous owner batch; never hold a lock over its body.

        A new batch authorizes write *intent*, so a host may allow an exact new
        Project root only after checking Project.create. Actual mutations retain
        their owner checks; list/version reads never use that creation exception.
        Nested batches join the bound Operation and may not widen its scope.
        """
        if not isinstance(scope, list) or not 1 <= len(scope) <= 100:
            raise ValueError("batch scope must contain 1..100 resource paths")
        if actor is not None and not isinstance(actor, str):
            raise ValueError("batch actor must be the current principal's string id/ref")
        if authorize_action not in {"read", "write"}:
            raise ValueError("batch intent authorization must be read or write")
        paths = sorted({_path(path) for path in scope})
        existing = current_operation()
        if existing is not None and (existing.journal is not self or (
                operation_id is not None and operation_id != existing.operation_id)):
            raise PermissionError("batch Operation binding mismatch")
        selected = existing.operation_id if existing is not None else operation_id
        owns_finish = selected is None
        with self.journal.store.locked(create=True):
            if selected is None:
                row = self._begin(intent, paths, source=source, actor=actor, authorize_action=authorize_action)
                row["owner_batch"] = True
                row["private_until_mutation"] = True
                self.journal.save(row)
            else:
                row = self._owned(selected, actor)
                self._active(row)
                for path in paths:
                    if not _covers(row["scope"], path):
                        raise PermissionError("nested batch cannot widen the Operation scope")
                    self.authorize(path, authorize_action)
        handle = operation_view(row)
        with bind_operation(self._context(row, existing.call_key if existing is not None else "")):
            try:
                yield handle
            except BaseException as error:
                committed = False
                try:
                    with self.journal.store.locked(create=True):
                        failed = self.journal.get(row["id"])
                        committed = has_commits(failed) or bool(getattr(error, "committed", False))
                        evidence = _error(
                            error, committed=committed,
                            safe_message="Owner batch did not complete; inspect the owner's authorized result for details",
                        )
                        if failed["errors"] and all(failed["errors"][-1].get(key) == evidence[key]
                                                    for key in ("type", "message")):
                            failed["errors"][-1]["committed"] = committed
                        else:
                            failed["errors"].append(evidence)
                        interrupted = (not isinstance(error, Exception)
                                       or getattr(error, "code", "") == "commit_unknown"
                                       or any(item["state"] in {"prepared", "uncertain"} for item in failed["mutations"]))
                        failed["status"] = "interrupted" if interrupted else "partial" if committed else "failed"
                        if owns_finish:
                            failed["finished_at"] = self.clock()
                        self.journal.save(failed, renew=not owns_finish)
                    handle.update(operation_view(failed))
                    self._notify(failed)
                except Exception:
                    if isinstance(error, Exception) and committed:
                        raise OperationEvidenceError(
                            "owner batch has committed effects but its failure report could not be saved; do not blindly retry"
                        ) from error
                    raise
                if isinstance(error, Exception) and committed and not getattr(error, "committed", False):
                    raise OperationEvidenceError(
                        "owner batch partially committed; inspect its Operation before retrying",
                        operation_id=row["id"],
                    ) from error
                raise
            else:
                if not owns_finish:
                    return
                with self.journal.store.locked(create=True):
                    finished = self.journal.get(row["id"])
                    unresolved = any(item["state"] in {"prepared", "uncertain"} for item in finished["mutations"])
                    incomplete = any(item["state"] == "applied" for item in finished["mutations"])
                    finished["status"] = (
                        "interrupted" if unresolved else
                        ("partial" if has_commits(finished) else "failed") if finished["errors"] or incomplete else
                        "completed")
                    finished["finished_at"] = self.clock()
                    try:
                        self.journal.save(finished, renew=False)
                    except Exception as error:
                        if has_commits(finished):
                            raise OperationEvidenceError(
                                "owner batch committed but its finish was not saved; do not blindly retry"
                            ) from error
                        raise
                handle.update(operation_view(finished))
                self._notify(finished)

    owner_scope = batch

    @contextmanager
    def owner_call(self, *, actor: str, path: str, intent: str,
                   target: str | None = None) -> Iterator[None]:
        existing = current_operation()
        if existing is not None:
            if existing.journal is not self:
                raise PermissionError("Operation journal mismatch")
            row = self._owned(existing.operation_id, actor)
            self._active(row)
            for item in (path, target):
                if item and not _covers(row["scope"], _path(item)):
                    raise PermissionError("resource is outside the Operation scope")
            try:
                yield
            except Exception as error:
                self.fail_current(error)
                raise
            return
        paths = [_path(path)] + ([_path(target)] if target else [])
        row = self._begin(intent, paths, source="single-call", actor=actor)
        with bind_operation(self._context(row)):
            try:
                yield
            except Exception as error:
                self.fail_current(error)
                self.finish(row["id"], outcome="failed", _actor=actor)
                raise
            else:
                self.finish(row["id"], _actor=actor)

    def prepare(self, *, actor: str, op: str, path: str,
                before: str | None, after: str | None,
                before_exists: bool, after_exists: bool, target: str | None = None,
                kind: str = "file", projection: str = "file",
                resource_ref: str | None = None, size: int | None = None) -> dict:
        context = current_operation()
        if context is None or context.journal is not self:
            raise RuntimeError("mutation evidence requires an owner Operation boundary")
        path, target = _path(path), _path(target) if target else None
        with self.journal.store.locked(create=True):
            row = self._owned(context.operation_id, actor)
            self._active(row)
            for item in (path, target):
                if item:
                    if not _covers(row["scope"], item):
                        raise PermissionError("resource is outside the Operation scope")
                    self.authorize(item, "write")
            if len(row["mutations"]) >= MAX_MUTATIONS:
                raise OperationLimit("Operation exceeds 1000 mutations; finish and begin another intent")
            if kind == "file" and ((before_exists and before is None) or (after_exists and after is None)):
                raise OperationLimit("a complete immutable file version is required before changing this resource")
            for digest in {before, after} - {None}:
                self.history.content(digest)
            latest = self.history.latest(path)
            mutation = {
                "id": "mut_" + uuid4().hex, "operation_id": row["id"],
                "call_key": context.call_key, "op": op, "path": path, "target": target,
                "before": before, "after": after, "before_exists": before_exists,
                "after_exists": after_exists, "state": "prepared", "kind": kind,
                "projection": projection, "size": size, "prepared_at": self.clock(),
                "version_order": self.history.reserve_order(path, target),
                "resource_ref": resource_ref or "space://" + path,
                "previous_history_id": latest["id"] if latest else None,
            }
            row["mutations"].append(mutation)
            self.journal.save(row)
            return deepcopy(mutation)

    def applied(self, mutation: dict) -> None:
        def update(item):
            item.update(state="applied", applied_at=self.clock())
        self.journal.mutation(mutation["operation_id"], mutation["id"], update)

    def recorded(self, mutation: dict, entry: dict) -> None:
        def update(item):
            item.update(state="committed", history_id=entry["id"])
        row = self.journal.mutation(mutation["operation_id"], mutation["id"], update)
        self._notify(row)

    def fail_current(self, error: Exception) -> None:
        context = current_operation()
        if context is None or context.journal is not self:
            return
        def update(row):
            evidence = _error(error)
            for item in row["mutations"]:
                if item.get("call_key", "") == context.call_key and item["state"] == "prepared":
                    item["state"] = "uncertain" if evidence["committed"] else "failed"
                    item["error"] = evidence
            if len(row["errors"]) < MAX_CALLS:
                row["errors"].append(evidence)
            row["status"] = "partial" if has_commits(row) else "failed"
        row = self.journal.update(context.operation_id, update)
        self._notify(row)

    def apply(self, operation_id: str, mutation_key: str, action: str, project: str,
              path: str, *, body: str = "", expected_etag: str | None = None,
              target: str = "", encoding: str = "utf-8", title: str = "") -> dict:
        """One retry-safe call to a real Project owner, not a second file API."""
        if action not in _ACTIONS or self.project_api is None:
            raise ValueError("unsupported Project Operation action")
        if not isinstance(mutation_key, str) or not 1 <= len(mutation_key) <= 200:
            raise ValueError("mutation_key must contain 1..200 characters")
        if not isinstance(project, str) or "/" in project or "\\" in project or not project:
            raise ValueError("invalid Project slug")
        path = normalize_relative_path(path)
        target = normalize_relative_path(target) if target else ""
        full = _path(f"projects/{project}/{path}")
        full_target = _path(f"projects/{project}/{target}") if target else None
        if not isinstance(body, str) or len(body.encode("utf-8")) > 12 * 1024 * 1024:
            raise OperationLimit("Operation call exceeds its 12 MiB body budget")
        if action == "move" and not target:
            raise ValueError("move requires target")
        if action in {"move", "trash"} and not expected_etag:
            raise ValueError(f"{action} requires expected_etag")
        fingerprint = _fingerprint([action, project, path, body, expected_etag, target, encoding, title])
        with self.journal.store.locked(create=True):
            row = self._owned(operation_id)
            self._readable(row)
            for item in (full, full_target):
                if item:
                    if not _covers(row["scope"], item):
                        raise PermissionError("resource is outside the Operation scope")
                    self.authorize(item, "write")
            previous = row["calls"].get(mutation_key)
            if previous:
                if previous["fingerprint"] != fingerprint:
                    raise OperationConflict("mutation_key was already used for a different request")
                if previous["state"] != "completed":
                    raise OperationConflict("previous call did not complete; inspect its evidence before retrying")
                return {"operation_id": operation_id, "mutation_key": mutation_key,
                        "result": deepcopy(previous["result"]), "replayed": True, "changed": False}
            self._active(row)
            if len(row["calls"]) >= MAX_CALLS:
                raise OperationLimit("Operation exceeds 500 owner calls")
            row["calls"][mutation_key] = {"fingerprint": fingerprint, "state": "running"}
            self.journal.save(row)
            with bind_operation(self._context(row, mutation_key)):
                try:
                    result = self._project_call(action, project, path, body=body,
                                                expected_etag=expected_etag, target=target,
                                                encoding=encoding, title=title)
                except Exception as error:
                    self.fail_current(error)
                    row = self.journal.get(operation_id)
                    row["calls"][mutation_key].update(state="failed", error=_error(error))
                    self.journal.save(row)
                    raise
                row = self.journal.get(operation_id)
                row["calls"][mutation_key].update(state="completed", result=result)
                try:
                    self.journal.save(row)
                except Exception as failure:
                    if has_commits(row):
                        incomplete = OperationEvidenceError(
                            "owner changes committed but the call receipt was not saved; inspect the Operation before retrying"
                        )
                        try:
                            self.fail_current(incomplete)
                        except Exception:
                            pass  # The durable intent remains recoverable if storage is still unavailable.
                        raise incomplete from failure
                    raise
        return {"operation_id": operation_id, "mutation_key": mutation_key,
                "result": result, "replayed": False}

    def _project_call(self, action, project, path, *, body, expected_etag, target, encoding, title):
        api, ref = self.project_api, f"project://{project}"
        if action == "write":
            return api.write_resource(ref, ref=path, body=body, expected_etag=expected_etag)
        if action == "upload":
            return api.upload_resource(ref, ref=path, content=body, encoding=encoding,
                                       expected_etag=expected_etag)
        if action == "append":
            return api.append_resource(ref, destination=path, body=body, title=title or None,
                                       expected_etag=expected_etag)
        if action == "mkdir":
            return api.mkdir_resource(ref, path=path)
        if action == "move":
            return api.move_resource(ref, source=path, target=target, expected_etag=expected_etag)
        return api.trash_resource(ref, path=path, expected_etag=expected_etag)

    def _delta(self, operation_id: str, delta_id: str) -> tuple[dict, dict]:
        row = self.journal.get(operation_id)
        try:
            self._readable(row)
        except (PermissionError, FileNotFoundError):
            raise FileNotFoundError("Operation not found") from None
        delta = next((item for item in resource_deltas(row) if item["id"] == delta_id), None)
        if delta is None:
            raise FileNotFoundError("Resource delta not found")
        return row, delta

    def _content(self, segment: dict, side: str) -> bytes | None:
        path = segment["before_path" if side == "before" else "after_path"]
        self.authorize(path, "version")
        if not segment[side + "_exists"]:
            return None
        digest = segment[side]
        if not digest:
            raise FileNotFoundError("owner did not preserve this version")
        return self.history.content(digest)

    def diff(self, operation_id: str, delta_id: str, *, segment: int = 0) -> dict:
        self._identity()
        if type(segment) is not int or segment < 0:
            raise ValueError("segment must be a nonnegative integer")
        with self.journal.store.locked(shared=True):
            _, delta = self._delta(operation_id, delta_id)
            if segment >= len(delta["segments"]):
                raise FileNotFoundError("diff segment not found")
            results = []
            budget = MAX_DIFF_BYTES * 2
            for index in range(segment, min(segment + _SEGMENT_PAGE, len(delta["segments"]))):
                edge = delta["segments"][index]
                if edge["state"] != "committed":
                    value = {"kind": "unavailable", "reason": (
                        "history_link_incomplete" if edge["state"] == "applied" else "mutation_commit_unconfirmed"),
                             "truncated": False}
                elif delta["kind"] == "directory":
                    for side in ("before", "after"):
                        self.authorize(edge[side + "_path"], "version")
                    value = {"kind": "metadata", "before_path": edge["before_path"],
                             "after_path": edge["after_path"],
                             "before": {"exists": edge["before_exists"], "digest": None, "size": 0},
                             "after": {"exists": edge["after_exists"], "digest": None, "size": 0},
                             "truncated": False}
                else:
                    try:
                        before, after = self._content(edge, "before"), self._content(edge, "after")
                    except (FileNotFoundError, ValueError):
                        value = {"kind": "unavailable", "reason": "version_evidence_unavailable",
                                 "truncated": False}
                    else:
                        amount = len(before or b"") + len(after or b"")
                        if amount > budget and results:
                            break
                        budget -= min(amount, budget)
                        value = compare_versions(before, after, before_path=edge["before_path"],
                                                 after_path=edge["after_path"],
                                                 projection=delta["projection"])
                results.append({"index": index, "mutation_ids": edge["mutation_ids"], **value})
            next_index = segment + len(results)
            return {
                "operation_id": operation_id, "delta_id": delta_id,
                "interleaved": delta["interleaved"], "net_change": delta["net_change"],
                "segments": results,
                "next_segment": next_index if next_index < len(delta["segments"]) else None,
            }

    def version_content(self, operation_id: str, delta_id: str, *, side: str, segment=0) -> tuple[bytes, dict]:
        self._identity()
        if side not in {"before", "after"} or type(segment) is not int or segment < 0:
            raise ValueError("invalid version side or segment")
        with self.journal.store.locked(shared=True):
            _, delta = self._delta(operation_id, delta_id)
            if segment >= len(delta["segments"]):
                raise FileNotFoundError("version segment not found")
            edge = delta["segments"][segment]
            if edge["state"] != "committed" or delta["kind"] == "directory":
                raise FileNotFoundError("confirmed file version unavailable")
            data = self._content(edge, side)
            if data is None:
                raise FileNotFoundError("this side of the change does not exist")
            path = edge[side + "_path"]
            return data, {"path": path, "digest": edge[side], "size": len(data),
                          "media_type": mimetypes.guess_type(path)[0] or "application/octet-stream"}

    def version(self, operation_id: str, delta_id: str, *, side: str, segment=0) -> dict:
        data, info = self.version_content(operation_id, delta_id, side=side, segment=segment)
        view = data[:MAX_DIFF_BYTES]
        return {**info, "truncated": len(view) != len(data),
                "content_base64": base64.b64encode(view).decode("ascii")}

    def record_projection(self, *, actor: str, path: str, resource_ref: str,
                          before: bytes | None, after: bytes | None,
                          projection: str = "structured",
                          idempotency_key: str | None = None,
                          version_order: int | None = None, intent: str | None = None,
                          owner_history_id: str | None = None, parent_path: str | None = None) -> dict:
        """Trusted owner hook for normalized, redacted structured versions.

        This is deliberately not an HTTP/MCP mutation: only the resource owner
        can attest that a domain commit happened and choose its safe projection.
        """
        if projection not in {"structured", "file"}:
            raise ValueError("unsupported owner projection")
        if before == after:
            try:
                self._identity(actor)
                self.authorize(_path(path), "read")
            except Exception as error:
                raise OperationEvidenceError("domain commit happened but its projection could not be authorized") from error
            return {"changed": False}
        return self._record_projection_once(
            actor=actor, path=path, resource_ref=resource_ref, before=before, after=after,
            projection=projection, idempotency_key=idempotency_key or "unkeyed:" + uuid4().hex,
            version_order=version_order, intent=intent, owner_history_id=owner_history_id,
            parent_path=parent_path,
        )

    def _record_projection_once(self, *, actor: str, path: str, resource_ref: str,
                                before: bytes | None, after: bytes | None,
                                projection: str, idempotency_key: str,
                                version_order: int | None, intent: str | None,
                                owner_history_id: str | None, parent_path: str | None) -> dict:
        """Repair/report one proven native commit without replaying its business command."""
        row, finish = None, False
        try:
            if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 1000:
                raise ValueError("invalid native change idempotency key")
            if version_order is not None and (type(version_order) is not int or version_order < 1):
                raise ValueError("invalid native version order")
            if owner_history_id is not None and (not isinstance(owner_history_id, str)
                                                  or not 1 <= len(owner_history_id) <= 500):
                raise ValueError("invalid owner history reference")
            path = _path(path)
            identity = self._identity(actor)
            key = _fingerprint([self.tenant_id, identity["principal"], path, idempotency_key])
            before_digest = digest_of(before) if before is not None else None
            after_digest = digest_of(after) if after is not None else None
            fingerprint = _fingerprint([resource_ref, projection, before_digest, after_digest, version_order,
                                        owner_history_id])
            with self.journal.store.locked(create=True):
                # The trusted owner already authorized and committed. Recording
                # must not require the writer to gain separate snapshot-export
                # rights; every list/detail/version read still reauthorizes.
                predecessor = None
                for candidate in self.journal.rows():
                    if candidate["identity"]["tenant"] != self.tenant_id:
                        continue
                    for item in candidate["mutations"]:
                        if (item["path"] == path and item.get("kind") == "resource"
                                and item["state"] == "committed"
                                and (version_order is None or item["version_order"] < version_order)
                                and (predecessor is None or item["version_order"] > predecessor["version_order"])):
                            predecessor = item
                    if candidate["identity"]["tenant"] == self.tenant_id and key in candidate.get("projection_keys", {}):
                        row = candidate
                if row is not None:
                    if row["projection_keys"][key] != fingerprint:
                        raise OperationConflict("native change key was reused for different version evidence")
                else:
                    context = current_operation()
                    if context is not None:
                        if context.journal is not self:
                            raise PermissionError("native change Operation journal mismatch")
                        row = self._owned(context.operation_id, actor)
                        self._active(row)
                        if not _covers(row["scope"], path):
                            if parent_path is None or not _covers(row["scope"], _path(parent_path)):
                                raise PermissionError("native resource is outside the Operation scope")
                            # A trusted domain owner attests the actual parent of
                            # a just-created/changed resource (e.g. a Task in this
                            # Project). No transport can supply this attachment.
                            self.authorize(parent_path, "read")
                            row["scope"] = sorted({*row["scope"], path})
                    else:
                        row = self._begin(intent or f"更新 {path}", [path], source="owner-commit",
                                          actor=actor, authorize_action=None)
                        finish = True
                    row.setdefault("projection_keys", {})[key] = fingerprint
                    self.journal.save(row)
                mutation = next((item for item in row["mutations"] if item.get("call_key") == key), None)
                if mutation is not None and mutation["state"] == "committed":
                    return self._projection_receipt(mutation)
                # The native owner has just proved this exact committed subject.
                # Unlike an uncertain file intent, a replay can safely repair its
                # evidence even after another credential of the same actor calls.
                for data in (before, after):
                    if data is not None:
                        self.history.content(self.history.keep(data))
                if mutation is None:
                    if len(row["mutations"]) >= MAX_MUTATIONS:
                        raise OperationLimit("Operation exceeds 1000 mutations")
                    mutation = {
                        "id": "mut_" + key[:32], "operation_id": row["id"], "call_key": key,
                        "op": "update", "path": path, "target": None,
                        "before": before_digest, "after": after_digest,
                        "before_exists": before is not None, "after_exists": after is not None,
                        "state": "committed", "kind": "resource", "projection": projection,
                        "resource_ref": resource_ref, "prepared_at": self.clock(), "applied_at": self.clock(),
                        "evidence_id": "native:" + key[:32],
                        "previous_evidence_id": predecessor.get("evidence_id") if predecessor else None,
                        "owner_history_id": owner_history_id,
                        "version_order": version_order or self.history.reserve_order(path),
                    }
                    row["mutations"].append(mutation)
                else:
                    mutation.update(state="committed", applied_at=self.clock())
                self.journal.save(row, renew=row["finished_at"] is None)
                self._notify(row)
                if finish:
                    self.finish(row["id"], _actor=actor)
                return self._projection_receipt(mutation)
        except Exception as error:
            if row is not None:
                try:
                    row = self.journal.get(row["id"])
                    row["errors"].append(_error(error, committed=True))
                    row["status"] = "partial"
                    if finish:
                        row["finished_at"] = self.clock()
                    self.journal.save(row, renew=False)
                    self._notify(row)
                except Exception:
                    pass
            if isinstance(error, OperationEvidenceError):
                raise
            raise OperationEvidenceError(
                "native owner committed its change but its version report is incomplete; do not blindly retry",
                operation_id=row["id"] if row is not None else None,
            ) from error

    @staticmethod
    def _projection_receipt(mutation: dict) -> dict:
        return {
            "id": mutation.get("evidence_id") or mutation.get("history_id") or mutation["id"],
            "operation_id": mutation["operation_id"], "mutation_id": mutation["id"],
            "path": mutation["path"], "before": mutation["before"], "after": mutation["after"],
            "kind": "resource",
        }

    def recover(self) -> dict:
        """Reconcile expired calls, never infer success from a timeout/disk read.

        A durable applied marker or legacy mutation id proves a commit. A
        prepared-only intent is uncertain even if current bytes happen to match;
        another writer could have produced them. Already captured versions stay
        readable as evidence, not as a fabricated successful diff.
        """
        recovered, interrupted = 0, 0
        with self.journal.store.locked(create=True):
            for row in self.journal.rows():
                if row["identity"]["tenant"] != self.tenant_id:
                    continue
                expired = row["finished_at"] is None and instant(row["expires_at"]) <= instant(self.clock())
                repair_finished = row["finished_at"] is not None and any(
                    item["state"] == "applied" for item in row["mutations"])
                if not expired and not repair_finished:
                    continue
                for mutation in row["mutations"]:
                    if mutation["state"] not in {"prepared", "applied"}:
                        continue
                    entry = self.history.for_mutation(mutation["id"])
                    if entry is None and mutation["state"] == "applied":
                        try:
                            entry = self.history.record(
                                actor=row["identity"]["principal"], op=mutation["op"], path=mutation["path"],
                                target=mutation.get("target"), before=mutation.get("before"),
                                after=mutation.get("after"), size=mutation.get("size"),
                                operation_id=row["id"], mutation_id=mutation["id"],
                                occurred_at=mutation.get("applied_at"), recovered=True,
                                version_order=mutation.get("version_order"),
                            )
                        except Exception as error:
                            mutation["recovery_error"] = _error(error, committed=True)
                            continue
                    if entry is not None:
                        mutation.update(state="committed", history_id=entry["id"], recovered=True)
                        recovered += 1
                    else:
                        mutation.update(state="uncertain", recovery_reason="no_durable_commit_marker")
                if expired:
                    for call in row["calls"].values():
                        if call["state"] == "running":
                            call["state"] = "interrupted"
                    row.update(status="interrupted", finished_at=self.clock())
                    row["errors"].append({"type": "OperationInterrupted",
                                          "message": "Operation lease expired without a confirmed finish",
                                          "committed": has_commits(row)})
                    interrupted += 1
                self.journal.save(row, renew=False)
        return {"recovered_mutations": recovered, "interrupted_operations": interrupted}

    def _notify(self, row: dict) -> None:
        if self.changes is None:
            return
        from .change_emission import emit_change
        emit_change(self.changes, "space", row["scope"][0], scope={
            "origin": "operation-history", "read_path": "/v1/change-history/operation",
            "query": {"id": row["id"]}, "aggregate": True,
        })


__all__ = ["ChangeOperations", "OperationConflict", "OperationEvidenceError", "OperationLimit"]
