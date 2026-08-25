"""Application handlers for WorkItem aggregate mutations.

Runtime sagas (Backlog root creation, artifact checking, receipts and harvest)
remain host ports and are intentionally not smuggled into these pure services.
The aggregate writes below nevertheless preserve the legacy identity, derived
policy, append-only ledger, CAS, and server-owned runtime boundaries.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from oc_app.kernel import ContextConfig

from ..domain.entities import Ask, WorkItem
from ..domain.errors import WorkItemDomainError
from ..domain.execution_policy import ExecutionPolicy, compile_tool_policy
from ..domain.labels import Labels
from ..domain.ledger import LedgerEntry
from ..domain.refs import derive_workitem_id, make_workitem_ref
from ..domain.runtime import RuntimeBinding
from .ports import WorkItemRepository


def create_workitem(repository: WorkItemRepository, *, project_ref: str, title: str, objective: str,
                    labels: Labels | dict[str, Any], created_by_ref: str, request_id: str | None,
                    now: Callable[[], str], project_exists: Callable[[str], bool],
                    goal_exists: Callable[[str], bool], goal_refs: list[str] | None = None,
                    success_criteria: list[str] | None = None, constraints: list[str] | None = None,
                    execution_policy: ExecutionPolicy | dict[str, Any] | None = None,
                    autonomy: str | None = None, ask: Ask | dict[str, Any] | None = None) -> dict:
    """Create a UUID5-idempotent WorkItem with its deterministic Work Unit."""

    if not project_exists(project_ref):
        raise WorkItemDomainError(f"unknown project_ref: {project_ref}")
    normalized_labels = Labels.model_validate(labels)
    goals = list(goal_refs or [])
    missing = sorted(ref for ref in goals if not goal_exists(ref))
    if missing:
        raise WorkItemDomainError(f"unknown goal_refs: {missing}")
    workitem_id = derive_workitem_id(created_by_ref, request_id)
    ref = make_workitem_ref(project_ref, workitem_id)
    try:
        existing = repository.item(ref)
    except KeyError:
        existing = None
    normalized_policy = _policy(execution_policy, normalized_labels, autonomy)
    normalized_ask = Ask.model_validate(ask) if ask is not None else None
    if existing is not None:
        requested = {"project_ref": project_ref, "title": title, "objective": objective, "goal_refs": goals,
                     "success_criteria": list(success_criteria or []), "constraints": list(constraints or []),
                     "labels": normalized_labels, "execution_policy": normalized_policy, "autonomy": autonomy,
                     "ask": normalized_ask, "created_by_ref": created_by_ref}
        if all(getattr(existing, key) == value for key, value in requested.items()):
            return {"ok": True, "created": False, "deduped": True, "ref": ref, "revision": existing.revision}
        raise WorkItemDomainError("request_id resolves to a different WorkItem")
    project = project_ref.removeprefix("project://")
    unit = f"{workitem_id}-{_title_slug(title)}"
    unit_ref = f"work://{project}/{unit}"
    timestamp = _timestamp(now)
    candidate = WorkItem(ref=ref, id=workitem_id, project_ref=project_ref, title=title, objective=objective,
                         goal_refs=goals, success_criteria=list(success_criteria or []), constraints=list(constraints or []),
                         ask=normalized_ask, labels=normalized_labels, context=_context(unit_ref), execution_policy=normalized_policy,
                         runtime=RuntimeBinding(board_ref=f"kanban://{project}/{unit}", binding_state="pending"),
                         created_by_ref=created_by_ref, created_at=timestamp, updated_at=timestamp, revision=1, autonomy=autonomy)
    repository.put(candidate, expected_revision=None)
    return {"ok": True, "created": True, "deduped": False, "ref": ref, "revision": 1}


def update_workitem(repository: WorkItemRepository, *, workitem_ref: str, expected_revision: int,
                    now: Callable[[], str], goal_exists: Callable[[str], bool], **changes: Any) -> dict:
    """CAS-update only editable business fields and recompile tool policy."""

    current = _active(repository, workitem_ref)
    allowed = {"title", "objective", "goal_refs", "success_criteria", "constraints", "labels", "execution_policy", "autonomy", "ask"}
    unknown = set(changes) - allowed
    if unknown:
        raise WorkItemDomainError(f"unknown editable WorkItem fields: {sorted(unknown)}")
    values = current.model_dump(mode="json")
    for key, value in changes.items():
        if value is not None:
            values[key] = value.model_dump(mode="json") if hasattr(value, "model_dump") else value
    goals = values["goal_refs"]
    missing = sorted(ref for ref in goals if not goal_exists(ref))
    if missing:
        raise WorkItemDomainError(f"unknown goal_refs: {missing}")
    labels = Labels.model_validate(values["labels"])
    values["labels"] = labels.model_dump(mode="json")
    values["execution_policy"] = _policy(values.get("execution_policy"), labels, values.get("autonomy")).model_dump(mode="json")
    values.update({"revision": expected_revision + 1, "updated_at": _timestamp(now)})
    candidate = WorkItem.model_validate(values)
    repository.put(candidate, expected_revision=expected_revision)
    return {"ok": True, "ref": candidate.ref, "revision": candidate.revision}


def append_ledger(repository: WorkItemRepository, *, workitem_ref: str, entries: list[dict[str, Any]] | None,
                  expected_revision: int, now: Callable[[], str], card_ref: str | None = None) -> dict:
    """Append de-duplicated concern observations; never mutate prior history."""

    current = _active(repository, workitem_ref)
    allowed = {"ref", "verdict", "one_line", "evidence_ref", "card_ref"}
    rows: list[LedgerEntry] = []
    timestamp = _timestamp(now)
    seen = {(entry.ref, entry.verdict, entry.one_line, entry.card_ref) for entry in current.ledger}
    for raw in entries or []:
        if not isinstance(raw, dict):
            continue
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise WorkItemDomainError(f"ledger entry has unknown fields: {unknown}")
        entry = LedgerEntry(ref=raw.get("ref"), verdict=raw.get("verdict"), one_line=raw.get("one_line"),
                            evidence_ref=raw.get("evidence_ref"), card_ref=raw.get("card_ref") or card_ref,
                            acked=False, at=timestamp)
        identity = (entry.ref, entry.verdict, entry.one_line, entry.card_ref)
        if identity not in seen:
            seen.add(identity)
            rows.append(entry)
    if not rows:
        return {"ok": True, "deduped": True, "ref": current.ref, "revision": current.revision, "appended": 0}
    values = current.model_dump(mode="json")
    values["ledger"] += [entry.model_dump(mode="json") for entry in rows]
    values.update({"revision": expected_revision + 1, "updated_at": _timestamp(now)})
    candidate = WorkItem.model_validate(values)
    repository.put(candidate, expected_revision=expected_revision)
    return {"ok": True, "deduped": False, "ref": candidate.ref, "revision": candidate.revision, "appended": len(rows)}


def acknowledge_ledger(repository: WorkItemRepository, *, workitem_ref: str, indexes: list[int] | None,
                       expected_revision: int, now: Callable[[], str]) -> dict:
    current = _active(repository, workitem_ref)
    values = current.model_dump(mode="json")
    selected = list(indexes or [])
    if len(selected) != len(set(selected)) or any(not isinstance(index, int) or isinstance(index, bool) or index < 0 or index >= len(values["ledger"]) for index in selected):
        raise WorkItemDomainError("ledger indexes must be unique valid positions")
    for index in selected:
        if values["ledger"][index]["verdict"] != "broken":
            raise WorkItemDomainError("only broken ledger entries may be acknowledged")
        values["ledger"][index]["acked"] = True
    values.update({"revision": expected_revision + 1, "updated_at": _timestamp(now)})
    candidate = WorkItem.model_validate(values)
    repository.put(candidate, expected_revision=expected_revision)
    return {"ok": True, "ref": candidate.ref, "revision": candidate.revision}


def record_planner(repository: WorkItemRepository, *, workitem_ref: str, planner_ref: str | None,
                   now: Callable[[], str]) -> dict:
    current = _active(repository, workitem_ref)
    if current.planner_ref == planner_ref:
        return {"ok": True, "deduped": True, "ref": current.ref, "revision": current.revision}
    values = current.model_dump(mode="json")
    values.update({"planner_ref": planner_ref, "revision": current.revision + 1, "updated_at": _timestamp(now)})
    candidate = WorkItem.model_validate(values)
    repository.put(candidate, expected_revision=current.revision)
    return {"ok": True, "deduped": False, "ref": candidate.ref, "revision": candidate.revision}


def bind_runtime(repository: WorkItemRepository, *, workitem_ref: str, binding_state: str,
                 root_card_ref: str | None, last_error: str | None, expected_revision: int,
                 now: Callable[[], str]) -> dict:
    """Persist a runtime saga outcome; identical retried result is idempotent."""

    current = repository.item(workitem_ref)
    runtime = current.runtime.model_copy(update={"binding_state": binding_state, "root_card_ref": root_card_ref, "last_error": last_error})
    if current.runtime == runtime:
        return {"ok": True, "deduped": True, "ref": current.ref, "revision": current.revision}
    values = current.model_dump(mode="json")
    values.update({"runtime": runtime.model_dump(mode="json"), "revision": expected_revision + 1, "updated_at": _timestamp(now)})
    candidate = WorkItem.model_validate(values)
    try:
        repository.put(candidate, expected_revision=expected_revision)
    except Exception:
        after = repository.item(workitem_ref)
        if after.runtime == runtime:
            return {"ok": True, "deduped": True, "ref": after.ref, "revision": after.revision}
        raise
    return {"ok": True, "deduped": False, "ref": candidate.ref, "revision": candidate.revision}


def accept_workitem(repository: WorkItemRepository, *, workitem_ref: str, artifact_index_ref: str,
                    expected_revision: int, now: Callable[[], str], card_done: Callable[[WorkItem], bool],
                    orphan_gate: Callable[[], list[str]], artifact_index: Callable[[str, str], dict[str, Any]],
                    receipt: Callable[[WorkItem, str, str, list[str | None]], Any], harvest: Callable[[WorkItem], Any],
                    retire_context: Callable[[WorkItem], Any] | None = None) -> dict:
    """Accept after all legacy runtime evidence gates have passed.

    The transaction changes only the WorkItem.  Receipt/harvest/retirement are
    post-commit effects with the same failure treatment as the legacy manager:
    harvest and retirement are visible warnings, whereas missing evidence
    blocks the transition before it is committed.
    """

    current = _active(repository, workitem_ref)
    if not card_done(current):
        raise WorkItemDomainError("root Card must be done before WorkItem acceptance")
    problems = orphan_gate()
    if problems:
        raise WorkItemDomainError(str(problems[0]))
    expected_index = f"{_work_unit(current)}/artifact-index.yaml"
    if artifact_index_ref != expected_index:
        raise WorkItemDomainError("Artifact Index must be artifact-index.yaml in the WorkItem Work Unit")
    index = artifact_index(workitem_ref, artifact_index_ref)
    if index.get("workitem_ref") != workitem_ref:
        raise WorkItemDomainError("Artifact Index belongs to another WorkItem")
    values = current.model_dump(mode="json")
    values.update({"status": "accepted", "artifact_index_ref": artifact_index_ref,
                   "revision": expected_revision + 1, "updated_at": _timestamp(now)})
    candidate = WorkItem.model_validate(values)
    repository.put(candidate, expected_revision=expected_revision)
    saved = repository.item(workitem_ref)
    receipt_value = receipt(saved, "accepted", "workitem-runtime", [saved.runtime.root_card_ref, artifact_index_ref])
    try:
        harvest_value = harvest(saved)
    except Exception as error:  # visible but not a rollback of a successful close
        harvest_value = {"error": f"{type(error).__name__}: {error}"}
    return {"ok": True, "ref": saved.ref, "state": saved.status, "revision": saved.revision,
            "receipt": receipt_value, "harvest": harvest_value, "retired": _retire(saved, retire_context)}


def cancel_workitem(repository: WorkItemRepository, *, workitem_ref: str, expected_revision: int,
                    now: Callable[[], str], cancel_subgraph: Callable[[WorkItem], dict[str, Any]],
                    receipt: Callable[[WorkItem, str, str, list[str | None]], Any],
                    retire_context: Callable[[WorkItem], Any] | None = None) -> dict:
    """Cancel the execution graph first, then atomically mark the WorkItem."""

    current = _active(repository, workitem_ref)
    execution = cancel_subgraph(current)
    if execution.get("error") or execution.get("failed"):
        raise WorkItemDomainError(execution.get("error") or f"failed to archive Cards: {execution['failed']}")
    values = current.model_dump(mode="json")
    values.update({"status": "canceled", "revision": expected_revision + 1, "updated_at": _timestamp(now)})
    candidate = WorkItem.model_validate(values)
    repository.put(candidate, expected_revision=expected_revision)
    saved = repository.item(workitem_ref)
    receipt_value = receipt(saved, "canceled", "workitem-runtime", [saved.runtime.root_card_ref])
    return {"ok": True, "ref": saved.ref, "state": saved.status, "revision": saved.revision,
            "execution": execution, "receipt": receipt_value, "retired": _retire(saved, retire_context)}


def _policy(value: ExecutionPolicy | dict[str, Any] | None, labels: Labels, autonomy: str | None) -> ExecutionPolicy:
    policy = ExecutionPolicy.model_validate(value or {})
    return policy.model_copy(update={"tool_policy": compile_tool_policy(labels, autonomy)})


def _title_slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:48].strip("-") or "workitem"


def _context(unit_ref: str) -> ContextConfig:
    return ContextConfig.model_validate({"version": 1, "environment": {"session_policy": "current", "memory_scopes": ["project"],
        "desk_policy": "explicit-refs", "notebook_policy": "explicit-refs", "inheritance": ["project", "goals"], "explicit_refs": []},
        "sources": [{"id": "work-unit", "kind": "work-unit", "ref": unit_ref, "required": True}], "sinks": [], "channels": []})


def default_workitem_context(unit_ref: str) -> dict[str, Any]:
    """Return the canonical persisted ContextConfig for a new WorkItem.

    Fixtures and importers need the same domain-owned default as creation,
    without reaching into a legacy model or this module's private helper.
    """
    from ..domain.refs import default_workitem_context as _default_context
    return _default_context(unit_ref)


def _active(repository: WorkItemRepository, ref: str) -> WorkItem:
    current = repository.item(ref)
    if current.status != "active":
        raise WorkItemDomainError("terminal WorkItem is immutable")
    return current


def _work_unit(item: WorkItem) -> str:
    sources = [binding.ref for binding in item.context.sources
               if binding.id == "work-unit" and binding.kind == "work-unit" and binding.required and not binding.disabled]
    if len(sources) != 1 or sources[0] is None:
        raise WorkItemDomainError("WorkItem context has no unique Work Unit")
    return sources[0]


def _retire(item: WorkItem, callback: Callable[[WorkItem], Any] | None) -> Any:
    if callback is None:
        return {"ok": False, "error": "retire_context port is not configured"}
    try:
        return callback(item)
    except Exception as error:
        return {"ok": False, "error": f"{type(error).__name__}: {str(error)[:180]}"}


def _timestamp(now: Callable[[], str]) -> str:
    value = str(now())
    if not value:
        raise WorkItemDomainError("clock returned an empty timestamp")
    return value
