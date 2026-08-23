"""WorkExecution native controller scope and adapter wiring receipt."""

from __future__ import annotations

import asyncio
import tempfile
from types import SimpleNamespace

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.channels import OneCreatorChannels
from oc_app.domains.work_execution import WorkExecutionRole
from oc_app.domains.work_execution.controllers import role as role_controller
from oc_app.domains.work_execution.infrastructure import lease, run


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-work-execution-controller-") as directory:
        channels = OneCreatorChannels(storage_root=directory, principal="runner", allowed_projects=("demo",))
        api = SystemAPI(compile_parts(name="work-execution", roots=(WorkExecutionRole,), channels=channels).disclosure)
        original_observation, original_check = run.card_observation, run.check_run
        original_renew, original_complete, original_block = lease.renew, run.complete, run.block
        original_item = channels.workitem_repository.item
        original_commit = role_controller.commit_plan
        try:
            run.card_observation = lambda card_id, *, board: {"card": {"id": card_id}, "board": board}
            run.check_run = lambda card_id, run_id, *, board: {"alive": True, "card": card_id, "run_id": run_id, "board": board}
            lease.renew = lambda board, card_id, holder, run_id: {"ok": True, "holder": holder, "run_id": run_id}
            run.complete = lambda card_id, result, *, summary, expected_run_id, board, holder: {"ok": True, "completed": card_id, "holder": holder}
            run.block = lambda card_id, reason, *, expected_run_id, board, holder: {"ok": True, "blocked": card_id, "holder": holder}
            observed = await api.invoke_read_only("work-execution/card-observation", {"card_id": "T-1", "board": "demo/wi_unit"})
            alive = await api.invoke_read_only("work-execution/check-run", {"card_id": "T-1", "run_id": "run-1", "board": "demo/wi_unit"})
            assert observed["card"]["id"] == "T-1" and alive["alive"] is True
            renewed = await api.invoke("work-execution/renew-run", {"card_id": "T-1", "run_id": "run-1", "runner_id": "runner-a", "board": "demo/wi_unit"})
            completed = await api.invoke("work-execution/complete-card", {"card_id": "T-1", "run_id": "run-1", "runner_id": "runner-a", "result": "done", "board": "demo/wi_unit"})
            blocked = await api.invoke("work-execution/block-card", {"card_id": "T-1", "run_id": "run-1", "runner_id": "runner-a", "reason": "need approval", "board": "demo/wi_unit"})
            assert renewed["holder"] == {"user": "runner", "hand": "runner-a"}
            assert completed["completed"] == "T-1" and blocked["blocked"] == "T-1"
            channels.workitem_repository.item = lambda ref: SimpleNamespace(project_ref="project://demo")
            role_controller.commit_plan = lambda _channels, **kwargs: {"ok": True, **kwargs}
            planned = await api.invoke("work-execution/commit-plan", {
                "workitem_ref": "workitem://demo/wi-1", "subtasks": [{"title": "one"}],
                "planner_ref": "agent://planner", "workflow_ref": "workflow://native-check",
            })
            assert (planned["workitem_ref"] == "workitem://demo/wi-1"
                    and planned["workflow_ref"] == "workflow://native-check")
            try:
                await api.invoke_read_only("work-execution/check-run", {"card_id": "T-2", "run_id": "run-2", "board": "other/wi_unit"})
            except Exception as error:
                assert "not scoped" in str(error)
            else:
                raise AssertionError("unscoped project was accepted")
        finally:
            run.card_observation, run.check_run = original_observation, original_check
            lease.renew, run.complete, run.block = original_renew, original_complete, original_block
            channels.workitem_repository.item = original_item
            role_controller.commit_plan = original_commit


def main() -> int:
    asyncio.run(check())
    print("oc_app WorkExecution controller: native scoped observations pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
