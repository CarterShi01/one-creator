"""Read/preview half of the Project Adoption application workflow."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from ..domain import AdoptionOperation, AdoptionPlan, AdoptionRun
from .ports import AdoptionRepository


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def _identifier(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


@dataclass(slots=True)
class ProjectAdoptionApplication:
    repository: AdoptionRepository
    actor_ref: Callable[[], str]
    clock: Callable[[], str] = _now
    goal_api: Any = None
    project_api: Any = None
    project_intent_api: Any = None
    workitem_api: Any = None
    memory_api: Any = None

    def start(self, *, source_id: str, machine_ref: str, root_fingerprint: str,
              candidate_cursor_digest: str, scan_summary: dict | None = None) -> dict:
        owner = self.actor_ref()
        active = self.repository.active(source_id, owner)
        if active is not None:
            if active.root_fingerprint != root_fingerprint or active.machine_ref != machine_ref:
                raise PermissionError("source identity does not match the active Adoption run")
            return active.model_dump(mode="json")
        stamp = self.clock()
        run = AdoptionRun(
            run_id=_identifier("ar"), owner_ref=owner, source_id=source_id,
            machine_ref=machine_ref, root_fingerprint=root_fingerprint,
            candidate_cursor_digest=candidate_cursor_digest,
            scan_summary=scan_summary or {},
            server_checkpoint=self.repository.checkpoint(source_id, owner),
            revision=1, created_at=stamp, updated_at=stamp,
        )
        self.repository.put(run, expected_revision=None)
        return run.model_dump(mode="json")

    def get(self, run_id: str) -> dict:
        return self.repository.run(run_id, self.actor_ref()).model_dump(mode="json")

    def stage(self, *, run_id: str, candidate_cursor_digest: str,
              operations: list[dict], scan_summary: dict | None = None) -> dict:
        current = self.repository.run(run_id, self.actor_ref())
        if current.state not in {"started", "scanned", "staged", "awaiting_review", "needs_rebase"}:
            raise RuntimeError(f"cannot stage Adoption run in state {current.state}")
        if not operations:
            raise ValueError("an explicit skip_evidence operation is required for a no-op preview")
        plan_id = _identifier("ap")
        order = {
            "reuse_area": 10, "create_area": 11,
            "reuse_goal": 20, "create_goal": 21, "update_goal": 22,
            "link_project": 30, "create_project": 31, "update_project": 32,
            "create_intent": 40, "update_intent": 41, "link_intents": 42, "accept_intent": 43,
            "create_workitem": 50, "update_workitem": 51,
            "append_project_memory": 60, "skip_evidence": 70, "bind_project": 80,
        }
        sorted_operations = sorted(enumerate(operations), key=lambda item: (order.get(str(item[1].get("action")), 999), item[0]))
        normalized = []
        for index, (_original, raw) in enumerate(sorted_operations):
            value = dict(raw)
            value["operation_id"] = f"op_{uuid.uuid5(uuid.UUID(plan_id[3:]), str(index)).hex}"
            normalized.append(AdoptionOperation.model_validate(value))
        stamp = self.clock()
        unsigned = {
            "schema_version": "oc.adoption.plan/1", "plan_id": plan_id,
            "run_id": run_id, "candidate_cursor_digest": candidate_cursor_digest,
            "operations": [item.model_dump(mode="json") for item in normalized],
            "scan_summary": scan_summary or current.scan_summary, "staged_at": stamp,
        }
        plan = AdoptionPlan.model_validate({**unsigned, "plan_digest": _digest(unsigned)})
        self._validate_plan_shape(plan)
        self._validate_revisions(plan, allow_unconfigured=True)
        updated = current.model_copy(update={
            "state": "awaiting_review", "candidate_cursor_digest": candidate_cursor_digest,
            "scan_summary": plan.scan_summary, "plan": plan, "revision": current.revision + 1,
            "updated_at": stamp,
        })
        self.repository.put(updated, expected_revision=current.revision)
        return updated.model_dump(mode="json")

    def apply(self, *, run_id: str, plan_digest: str) -> dict:
        current = self.repository.run(run_id, self.actor_ref())
        if current.plan is None or current.plan.plan_digest != plan_digest:
            raise ValueError("apply digest is not the frozen reviewed Adoption plan")
        if current.state == "awaiting_local_finalize":
            return self._refresh_binding_ticket(current)
        if current.state not in {"awaiting_review", "failed_retriable", "applying"}:
            raise RuntimeError(f"cannot apply Adoption run in state {current.state}")
        existing = self._receipts(current)
        if not existing:
            try:
                self._validate_revisions(current.plan)
            except Exception:
                rebased = current.model_copy(update={"state": "needs_rebase",
                                                     "revision": current.revision + 1,
                                                     "updated_at": self.clock()})
                self.repository.put(rebased, expected_revision=current.revision)
                raise
        if current.state != "applying":
            applying = current.model_copy(update={"state": "applying",
                                                  "revision": current.revision + 1,
                                                  "updated_at": self.clock()})
            self.repository.put(applying, expected_revision=current.revision)
            current = applying
        try:
            for operation in current.plan.operations:
                prior = existing.get(operation.operation_id)
                if prior is not None and prior.get("outcome") == "ok":
                    continue
                started = {
                    "operation_id": operation.operation_id, "action": operation.action,
                    "outcome": "started", "plan_id": current.plan.plan_id,
                }
                prior, newly_started = self.repository.begin_operation(
                    current.run_id, operation.operation_id, started, at=self.clock())
                if (prior.get("plan_id"), prior.get("action")) != (
                        current.plan.plan_id, operation.action):
                    raise RuntimeError("operation attempt does not belong to the frozen plan")
                existing[operation.operation_id] = prior
                result = self._dispatch(
                    operation, current.plan.plan_id, recovering=not newly_started)
                receipt = {"operation_id": operation.operation_id, "action": operation.action,
                           "outcome": "ok", "result": result}
                self.repository.complete_operation(current.run_id, operation.operation_id,
                                                   receipt, at=self.clock())
                existing[operation.operation_id] = receipt
            ticket = self._issue_binding(current)
        except Exception as error:
            failed = current.model_copy(update={
                "state": "failed_retriable", "operation_receipts": list(existing.values()),
                "revision": current.revision + 1, "updated_at": self.clock(),
            })
            self.repository.put(failed, expected_revision=current.revision)
            raise RuntimeError(f"Adoption apply is retriable after {type(error).__name__}") from error
        waiting = current.model_copy(update={
            "state": "awaiting_local_finalize", "operation_receipts": list(existing.values()),
            "binding": self._binding_metadata(ticket),
            "revision": current.revision + 1, "updated_at": self.clock(),
        })
        self.repository.put(waiting, expected_revision=current.revision)
        return {"run": waiting.model_dump(mode="json"), "binding_ticket": ticket["ticket"]}

    def finalize(self, *, run_id: str, binding_ticket: str, binding_receipt: dict,
                 candidate_cursor_digest: str) -> dict:
        current = self.repository.run(run_id, self.actor_ref())
        if current.state == "finalized":
            return dict(current.server_checkpoint or {})
        if current.state != "awaiting_local_finalize" or current.plan is None or current.binding is None:
            raise RuntimeError(f"cannot finalize Adoption run in state {current.state}")
        if candidate_cursor_digest != current.plan.candidate_cursor_digest:
            raise ValueError("candidate cursor differs from the reviewed Adoption plan")
        if binding_receipt.get("ticket_id") != current.binding.get("ticket_id"):
            raise ValueError("binding receipt is not for the Adoption run's latest ticket")
        verified = self.project_api.record_binding_receipt(
            ticket=binding_ticket, receipt=binding_receipt)
        project_ref = str(verified.get("project_ref") or "")
        unsigned = {
            "schema": "oc.adoption.commit-receipt/1", "state": "finalized",
            "run_id": current.run_id, "source_id": current.source_id,
            "cursor_digest": candidate_cursor_digest, "project_ref": project_ref,
            "plan_digest": current.plan.plan_digest,
            "binding_receipt_digest": verified.get("receipt_digest"),
            "committed_at": self.clock(),
        }
        checkpoint = {**unsigned, "receipt_digest": _digest(unsigned)}
        finalized = current.model_copy(update={
            "state": "finalized", "binding": None, "server_checkpoint": checkpoint,
            "revision": current.revision + 1, "updated_at": unsigned["committed_at"],
        })
        self.repository.finalize(finalized, checkpoint, expected_revision=current.revision)
        return checkpoint

    @staticmethod
    def _binding_metadata(ticket: dict) -> dict:
        return {key: value for key, value in ticket.items() if key != "ticket"}

    def _issue_binding(self, current: AdoptionRun) -> dict:
        if current.plan is None:
            raise RuntimeError("Adoption binding needs a frozen plan")
        bind = next(item for item in current.plan.operations if item.action == "bind_project")
        project_slug = str(
            bind.target_ref or bind.payload.get("project_ref") or ""
        ).removeprefix("project://")
        return self.project_api.issue_binding(
            project_slug=project_slug, root_fingerprint=current.root_fingerprint,
            machine_ref=current.machine_ref, target_id=str(bind.payload["target_id"]),
            expected_state_digest=str(bind.payload["expected_state_digest"]),
            request_digest=current.plan.plan_digest,
            workflow_ref=f"adoption://{current.run_id}",
        )

    def _refresh_binding_ticket(self, current: AdoptionRun) -> dict:
        ticket = self._issue_binding(current)
        refreshed = current.model_copy(update={
            "binding": self._binding_metadata(ticket),
            "revision": current.revision + 1, "updated_at": self.clock(),
        })
        self.repository.put(refreshed, expected_revision=current.revision)
        return {"run": refreshed.model_dump(mode="json"), "binding_ticket": ticket["ticket"]}

    def abort(self, *, run_id: str, reason: str | None = None) -> dict:
        current = self.repository.run(run_id, self.actor_ref())
        if current.operation_receipts:
            raise RuntimeError("an Adoption run with business receipts cannot be aborted")
        if current.state not in {"started", "scanned", "staged", "awaiting_review", "needs_rebase"}:
            raise RuntimeError(f"cannot abort Adoption run in state {current.state}")
        updated = current.model_copy(update={"state": "aborted", "abort_reason": reason,
                                             "revision": current.revision + 1,
                                             "updated_at": self.clock()})
        self.repository.put(updated, expected_revision=current.revision)
        return updated.model_dump(mode="json")

    def _receipts(self, run: AdoptionRun) -> dict[str, dict]:
        values = {}
        if run.plan is not None:
            for operation in run.plan.operations:
                found = self.repository.receipt(run.run_id, operation.operation_id)
                if found is not None:
                    values[operation.operation_id] = found
        return values

    @staticmethod
    def _validate_plan_shape(plan: AdoptionPlan) -> None:
        changing = {
            "create_area", "create_goal", "update_goal", "create_project", "update_project",
            "create_intent", "update_intent", "link_intents", "accept_intent",
            "create_workitem", "update_workitem", "append_project_memory",
        }
        if not any(item.action in changing for item in plan.operations) and not any(
                item.action == "skip_evidence" for item in plan.operations):
            raise ValueError("a no-op Adoption preview needs an explicit skip_evidence decision")
        for operation in plan.operations:
            action, payload = operation.action, operation.payload
            if action.startswith("create_") and action not in {"create_intent", "create_workitem"}:
                slug = str(payload.get("slug") or "")
                if not slug or operation.target_ref != f"{action.removeprefix('create_')}://{slug}":
                    raise ValueError(f"{action} target_ref must match payload.slug")
            if action in {"reuse_area", "reuse_goal", "link_project", "update_goal",
                          "update_project", "update_intent", "link_intents",
                          "accept_intent", "update_workitem"} and not operation.target_ref:
                raise ValueError(f"{action} needs target_ref")
            if action.startswith("update_") and operation.expected_revision is None:
                raise ValueError(f"{action} needs expected_revision")
            if action == "create_area":
                if not payload.get("why"):
                    raise ValueError("create_area needs why")
                if {"budget", "status"} & set(payload):
                    raise ValueError("Adoption may not change Area budget/status")
            if action in {"create_goal", "update_goal"} and "status" in payload:
                raise ValueError("Adoption may not change Goal status")
            if action == "create_goal" and not all(payload.get(key) for key in ("why", "area")):
                raise ValueError("create_goal needs why and an active area")
            if action in {"create_project", "update_project"}:
                if {"status", "exposure"} & set(payload):
                    raise ValueError("Adoption may not change Project status/exposure")
                if action == "create_project" and not payload.get("area"):
                    raise ValueError("create_project needs an active area")
            if action == "bind_project":
                if not payload.get("target_id"):
                    raise ValueError("bind_project needs target_id")
                state = str(payload.get("expected_state_digest") or "")
                if len(state) != 64 or any(char not in "0123456789abcdef" for char in state):
                    raise ValueError("bind_project needs a valid expected_state_digest")
            if action == "append_project_memory" and not payload.get("body"):
                raise ValueError("append_project_memory needs body")
            if action == "skip_evidence" and not payload.get("reason"):
                raise ValueError("skip_evidence needs an explicit reason")

    def _validate_revisions(self, plan: AdoptionPlan, *, allow_unconfigured: bool = False) -> None:
        for operation in plan.operations:
            if operation.action == "create_area":
                if self.goal_api is None and allow_unconfigured:
                    continue
                self._require_absent(
                    lambda: self.goal_api.get_area(str(operation.payload.get("slug") or "")),
                    operation.payload.get("slug"),
                )
                continue
            if operation.action == "create_goal":
                if self.goal_api is None and allow_unconfigured:
                    continue
                self._require_absent(
                    lambda: self.goal_api.get_goal(str(operation.payload.get("slug") or "")),
                    operation.payload.get("slug"),
                )
                area = self.goal_api.get_area(str(operation.payload.get("area") or ""))
                if area.get("status") != "active":
                    raise RuntimeError("a new Goal needs an existing active Area")
                continue
            if operation.action == "create_project":
                if self.project_api is None and allow_unconfigured:
                    continue
                self._require_absent(
                    lambda: self.project_api.get_project(str(operation.payload.get("slug") or "")),
                    operation.payload.get("slug"),
                )
                if self.goal_api is not None:
                    area = self.goal_api.get_area(str(operation.payload.get("area") or ""))
                    if area.get("status") != "active":
                        raise RuntimeError("a new Project needs an existing active Area")
                continue
            expected = operation.expected_revision
            if operation.action in {"reuse_area"}:
                if self.goal_api is None and allow_unconfigured:
                    continue
                actual = self.goal_api.get_area(str(operation.target_ref).removeprefix("area://"))
            elif operation.action in {"reuse_goal", "update_goal"}:
                if self.goal_api is None and allow_unconfigured:
                    continue
                actual = self.goal_api.get_goal(str(operation.target_ref).removeprefix("goal://"))
            elif operation.action in {"link_project", "update_project"}:
                if self.project_api is None and allow_unconfigured:
                    continue
                actual = self.project_api.get_project(str(operation.target_ref).removeprefix("project://"))
            elif operation.action in {"update_intent", "link_intents", "accept_intent"}:
                if self.project_intent_api is None and allow_unconfigured:
                    continue
                actual = self.project_intent_api.get_node(str(operation.target_ref))
            elif operation.action == "update_workitem":
                if self.workitem_api is None and allow_unconfigured:
                    continue
                actual = self.workitem_api.get_workitem(str(operation.target_ref))
            else:
                continue
            if expected is not None and int(actual.get("revision") or 0) != expected:
                raise RuntimeError(f"revision conflict: {operation.target_ref}")

    @staticmethod
    def _is_not_found(error: Exception) -> bool:
        return isinstance(error, KeyError) or error.__class__.__name__.endswith("NotFoundError")

    def _require_absent(self, reader: Callable[[], dict], target: object) -> None:
        try:
            reader()
        except Exception as error:
            if self._is_not_found(error):
                return
            raise
        raise RuntimeError(f"create target already exists: {target}")

    @staticmethod
    def _matches(current: dict, desired: dict) -> bool:
        ignored = {"expected_revision", "request_id"}
        return all(key in current and current[key] == value
                   for key, value in desired.items() if key not in ignored)

    def _recover_upsert(self, *, reader: Callable[[], dict], writer: Callable[[], dict],
                        desired: dict, expected_revision: int | None,
                        recovering: bool) -> dict:
        try:
            current = reader()
        except Exception as error:
            if self._is_not_found(error):
                if expected_revision is not None:
                    raise RuntimeError("update target disappeared after review") from error
                return writer()
            raise
        if not recovering:
            return writer()
        revision = int(current.get("revision") or 0)
        completed_revision = 1 if expected_revision is None else expected_revision + 1
        if revision == completed_revision and self._matches(current, desired):
            return {"deduped": True, "revision": revision, "object": current}
        if expected_revision is not None and revision == expected_revision:
            return writer()
        raise RuntimeError("recovering operation does not match current object state")

    def _dispatch(self, operation: AdoptionOperation, plan_id: str, *, recovering: bool) -> dict:
        payload = dict(operation.payload)
        action = operation.action
        request_id = str(uuid.uuid5(uuid.UUID(plan_id[3:]), operation.operation_id))
        if action == "reuse_area":
            return self.goal_api.get_area(str(operation.target_ref).removeprefix("area://"))
        if action == "create_area":
            slug = str(payload["slug"])
            return self._recover_upsert(
                reader=lambda: self.goal_api.get_area(slug),
                writer=lambda: self.goal_api.upsert_area(**payload), desired=payload,
                expected_revision=None, recovering=recovering,
            )
        if action == "reuse_goal":
            return self.goal_api.get_goal(str(operation.target_ref).removeprefix("goal://"))
        if action in {"create_goal", "update_goal"}:
            if action == "update_goal": payload.setdefault("expected_revision", operation.expected_revision)
            slug = str(payload["slug"])
            return self._recover_upsert(
                reader=lambda: self.goal_api.get_goal(slug),
                writer=lambda: self.goal_api.upsert_goal(**payload), desired=payload,
                expected_revision=operation.expected_revision if action == "update_goal" else None,
                recovering=recovering,
            )
        if action == "link_project":
            return self.project_api.get_project(str(operation.target_ref).removeprefix("project://"))
        if action in {"create_project", "update_project"}:
            if action == "update_project": payload.setdefault("expected_revision", operation.expected_revision)
            slug = str(payload["slug"])
            return self._recover_upsert(
                reader=lambda: self.project_api.get_project(slug),
                writer=lambda: self.project_api.upsert_project(**payload), desired=payload,
                expected_revision=operation.expected_revision if action == "update_project" else None,
                recovering=recovering,
            )
        if action == "create_intent":
            payload.setdefault("request_id", request_id)
            return self.project_intent_api.create_node(**payload)
        if action == "update_intent":
            return self.project_intent_api.patch_node(
                node_ref=str(operation.target_ref), expected_revision=int(operation.expected_revision or 0), **payload)
        if action == "link_intents":
            return self.project_intent_api.replace_links(
                node_ref=str(operation.target_ref), expected_revision=int(operation.expected_revision or 0), **payload)
        if action == "accept_intent":
            return self.project_intent_api.transition_node(
                node_ref=str(operation.target_ref), expected_revision=int(operation.expected_revision or 0), to="accepted")
        if action == "create_workitem":
            payload.setdefault("request_id", request_id)
            return self.workitem_api.create_workitem(**payload)
        if action == "update_workitem":
            return self.workitem_api.update_workitem(
                workitem_ref=str(operation.target_ref), expected_revision=int(operation.expected_revision or 0), **payload)
        if action == "append_project_memory":
            project = str(operation.target_ref or payload.pop("project_ref", "")).removeprefix("project://")
            marker = f"<!-- adoption:{operation.operation_id} -->"
            uri = f"memory://project/{project}"
            try:
                document = self.memory_api.read(uri)
                existing = document.get("content", document.get("body", ""))
            except FileNotFoundError:
                existing = ""
            if marker in existing:
                return {"deduped": True, "uri": uri}
            return self.memory_api.append(uri, marker + "\n" + str(payload["body"]), payload.get("title"))
        if action in {"skip_evidence", "bind_project"}:
            return {"recorded": True}
        raise ValueError(f"unsupported Adoption operation: {action}")


__all__ = ["ProjectAdoptionApplication"]
