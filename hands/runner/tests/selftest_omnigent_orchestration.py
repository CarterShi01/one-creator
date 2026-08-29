#!/usr/bin/env python3
"""Runner coordinator over WorkExecution ordering and Hand Session control."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import tempfile

from oc_app.modules.execution.adapters import ObjectDbExecutionOrchestrationRepository
from oc_app.modules.execution.application import ExecutionActor, ExecutionOrchestrationApplication
from hands.control.adapters import ObjectDbHandsRepository
from hands.control.application import HandsActor, HandsApplication
from hands.control.domain import ManagedSessionBinding
from hands.control.domain import RuntimeSessionView
from hands.runner.oc_runner.execution_orchestration import run
from hands.runner.oc_runner.tool_policy import materialize


NOW = "2026-08-29T17:00:00Z"
ROLES = {
    "developer": "agent://dev", "reviewer": "agent://reviewer",
    "fixer": "agent://fixer",
}


class Provider:
    name = "omnigent"

    def __init__(self) -> None:
        self.archived: set[str] = set()
        self.failed_archives: set[str] = set()

    def get_session(self, ref: str) -> RuntimeSessionView:
        return RuntimeSessionView(
            provider=self.name, ref=ref, title=None, status="idle",
            agent_ref=None, agent_name=None, harness="codex-native",
            host_ref=None, runner_ref=None, runner_online=False,
            host_online=True, archived=ref in self.archived,
            parent_ref=None, root_ref=ref, provider_project_ref=None,
            pending_elicitations=0, created_at=1, updated_at=1,
            observed_at=NOW,
        )

    def archive_session(self, ref: str) -> RuntimeSessionView:
        if ref == "session_4" and ref not in self.failed_archives:
            self.failed_archives.add(ref)
            raise RuntimeError("simulated worker death during retention")
        self.archived.add(ref)
        return self.get_session(ref)


class App:
    def __init__(self, runtime: HandsApplication,
                 execution: ExecutionOrchestrationApplication) -> None:
        self.runtime = runtime
        self.execution = execution
        self.calls: list[tuple[str, dict]] = []

    def call(self, ref: str, arguments: dict) -> dict:
        values = deepcopy(arguments)
        self.calls.append((ref, values))
        values.pop("runner_id", None)
        if ref == "work-execution/create-orchestration":
            return self.execution.create(**values)
        if ref == "work-execution/orchestration-get":
            return self.execution.get(str(values["orchestration_id"]))
        if ref == "hands/managed-session-get":
            return self.runtime.managed_session(str(values["binding_id"]))
        if ref == "hands/archive-managed-session":
            identity = str(values.pop("binding_id"))
            return self.runtime.archive_managed_session(identity, **values)
        if ref == "hands/release-binding":
            identity = str(values.pop("binding_id"))
            return self.runtime.release_binding(identity, **values)
        if ref == "work-execution/append-orchestration-step":
            identity = str(values.pop("orchestration_id"))
            return self.execution.append_step(identity, **values)
        if ref == "work-execution/close-orchestration":
            identity = str(values.pop("orchestration_id"))
            return self.execution.close(identity, **values)
        raise AssertionError(ref)


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-runner-orchestration-") as directory:
        database = Path(directory) / "objects.sqlite3"
        repository = ObjectDbHandsRepository(database)
        execution_repository = ObjectDbExecutionOrchestrationRepository(database)
        workitem = {
            "ref": "workitem://alpha/wi-1", "project_ref": "project://alpha",
            "status": "active", "runtime": {"board_ref": "kanban://alpha/unit"},
            "execution_policy": {"allowed_role_refs": list(ROLES.values())},
        }
        provider = Provider()
        runtime = HandsApplication(
            provider, actor=lambda: HandsActor("founder", founder=True),
            repository=repository, clock=lambda: NOW,
        )
        execution = ExecutionOrchestrationApplication(
            repository=execution_repository,
            actor=lambda: ExecutionActor("founder", founder=True),
            clock=lambda: NOW,
            workitem_lookup=lambda ref: deepcopy(workitem),
            binding_lookup=lambda owner, identity: (
                value.model_dump(mode="json")
                if (value := repository.binding(owner, identity)) else None
            ),
            session_usage=lambda _ref: {},
            usage_provider_name=lambda: provider.name,
        )
        app = App(runtime, execution)
        cfg = {"hands": {
            "agent_mode": "session-bundle",
            "orchestration": {
                "enabled": True, "developer_role_ref": ROLES["developer"],
                "reviewer_role_ref": ROLES["reviewer"],
                "fixer_role_ref": ROLES["fixer"], "max_fixer_rounds": 1,
                "session_attempts": 2, "retention": "archive-release",
            },
        }}
        checkpoint: dict = {}
        writes: list[dict] = []

        def outer_writer(state: str, *, external_handle=None, cursor=None,
                         pending_request_id=None):
            checkpoint.update({
                "state": state, "external_handle": deepcopy(external_handle or {}),
                "cursor": cursor, "pending_request_id": pending_request_id,
            })
            writes.append(deepcopy(checkpoint))
            card["_checkpoint"] = deepcopy(checkpoint)
            return checkpoint

        card = {
            "id": "7", "board": "alpha/unit", "project": "alpha",
            "title": "multi session", "assignee": "dev",
            "run_id": "flow-m9", "_runner_id": "runner-1#prefect:flow-m9",
            "_checkpoint": {}, "_checkpoint_fn": outer_writer,
            "_tool_policy": materialize({
                "version": 1, "filesystem": "workspace-write", "shell": True,
                "network": False, "derived_from": {"kind": "engineering"},
            }, {"hands": {"agent_mode": "session-bundle"}}, "codex-omnigent"),
        }
        context = {"context": {"subject_ref": workitem["ref"]}}
        scripted = [
            (ROLES["developer"], "done", "implementation complete"),
            (ROLES["reviewer"], "done", json.dumps({
                "decision": "changes-requested", "summary": "fix the boundary",
            })),
            (ROLES["fixer"], "failed", "first fixer failed"),
            (ROLES["fixer"], "done", "boundary fixed"),
            (ROLES["reviewer"], "done", "not strict JSON"),
            (ROLES["reviewer"], "done", json.dumps({
                "decision": "accepted", "summary": "all checks pass",
            })),
        ]
        seen: list[dict] = []

        def single(stage_card, _context, _cfg, _app):
            role, signal, summary = scripted[len(seen)]
            assert stage_card["assignee"] == role
            assert stage_card["_execution_orchestration_stage"] is True
            seen.append({
                "role": role, "run_id": stage_card["run_id"],
                "prompt": stage_card["_execution_orchestration_prompt"],
                "filesystem": stage_card["_tool_policy"]["effective"]["policy"]["filesystem"],
            })
            index = len(seen)
            binding = ManagedSessionBinding(
                binding_id="rtb_" + f"{index:032x}",
                owner_ref="principal://founder", provider_session_ref=f"session_{index}",
                origin="automated", project_ref="project://alpha",
                workitem_ref=workitem["ref"], card_ref="card://alpha/unit/7",
                role_ref=role, executor_kind="codex-native",
                idempotency_key=f"stage:{index}", created_at=NOW,
            )
            repository.put_binding(binding)
            stage_card["_checkpoint_fn"](
                "terminal", external_handle={
                    "binding_id": binding.binding_id,
                    "provider_session_ref": binding.provider_session_ref,
                }, pending_request_id=None,
            )
            return {
                "sig": signal, "summary": summary,
                "reason": summary if signal != "done" else None,
                "binding_id": binding.binding_id,
                "provider_session_ref": binding.provider_session_ref,
            }

        try:
            run(card, context, cfg, app, single)
        except RuntimeError as error:
            assert str(error) == "simulated worker death during retention"
        else:
            raise AssertionError("retention kill point did not interrupt the first attempt")
        interrupted = execution.list(
            project_ref="project://alpha", include_released=True,
        )["data"][0]
        assert interrupted["state"] == "review-accepted"
        assert interrupted["relationship"] == "active"
        assert provider.archived == {"session_1", "session_2", "session_3"}

        resumed_after_retention_crash = deepcopy(card)
        resumed_after_retention_crash["_checkpoint"] = deepcopy(checkpoint)
        resumed_after_retention_crash["_checkpoint_fn"] = outer_writer
        result = run(
            resumed_after_retention_crash, context, cfg, app,
            lambda *_args: (_ for _ in ()).throw(AssertionError("must not rerun Session")),
        )
        assert result == {
            "sig": "done", "result": "multi-Session review accepted",
            "summary": "all checks pass",
            "orchestration_id": result["orchestration_id"],
            "retention": "archive-release",
        }
        assert len(seen) == 6
        assert len({row["run_id"] for row in seen}) == 6
        assert "fix the boundary" in seen[2]["prompt"]
        assert "boundary fixed" in seen[4]["prompt"]
        assert [row["filesystem"] for row in seen] == [
            "workspace-write", "read-only", "workspace-write",
            "workspace-write", "read-only", "read-only",
        ]

        ledger = execution.get(result["orchestration_id"])
        assert ledger["state"] == "review-accepted"
        assert ledger["relationship"] == "released"
        assert [row["outcome"] for row in ledger["steps"]] == [
            "produced", "changes-requested", "failed", "produced", "failed", "accepted",
        ]
        encoded = json.dumps(ledger)
        for raw in (
            "implementation complete", "fix the boundary", "first fixer failed",
            "boundary fixed", "not strict JSON", "all checks pass",
        ):
            assert raw not in encoded
        assert all(len(row["evidence_sha256"]) == 64 for row in ledger["steps"])
        assert ledger.get("workitem_acceptance_ref") is None
        assert provider.archived == {f"session_{index}" for index in range(1, 7)}
        assert all(
            repository.binding("principal://founder", row["binding_id"]).relationship
            == "released"
            for row in ledger["steps"]
        )

        # A Prefect restart reads the OC ledger and returns the accepted result;
        # it creates no Session and appends no duplicate step.
        resumed = deepcopy(card)
        resumed["_checkpoint"] = deepcopy(checkpoint)
        resumed["_checkpoint_fn"] = outer_writer
        call_count = len(app.calls)
        result2 = run(
            resumed, context, cfg, app,
            lambda *_args: (_ for _ in ()).throw(AssertionError("must not rerun")),
        )
        assert result2["sig"] == "done" and result2["summary"] == "all checks pass"
        assert result2["retention"] == "archive-release"
        assert len(app.calls) == call_count + 1
        assert app.calls[-1][0] == "work-execution/orchestration-get"
        assert writes, "every cursor transition must have a durable Prefect checkpoint"


if __name__ == "__main__":
    check()
    print("Omnigent M9 orchestration: multi-Session retries, review gate and restart pass")
