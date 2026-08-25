"""WorkExecution native controller scope and adapter wiring receipt."""

from __future__ import annotations

import asyncio
import tempfile
from types import SimpleNamespace

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.execution import WorkExecutionRole


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-work-execution-controller-") as directory:
        channels = OneCreatorChannels(storage_root=directory, principal="runner", allowed_projects=("demo",))
        api = SystemAPI(compile_parts(name="work-execution", roots=(WorkExecutionRole,), channels=channels).disclosure)
        original_engine = channels.execution_api.engine
        original_work_plan_api = channels.work_plan_api
        try:
            held = {"holder": "runner/runner-a", "run_id": "run-1", "expires_in_s": 30}
            channels.execution_api.engine = SimpleNamespace(
                card_observation=lambda card_id, *, board: {"card": {"id": card_id}, "board": board},
                check_run=lambda card_id, run_id, *, board: {"alive": True, "card": card_id, "run_id": run_id, "board": board},
                renew=lambda board, card_id, holder, run_id: {"ok": True, "holder": holder, "run_id": run_id},
                complete=lambda card_id, result, **facts: {"ok": True, "completed": card_id, "holder": facts["holder"]},
                block=lambda card_id, reason, **facts: {"ok": True, "blocked": card_id, "holder": facts["holder"]},
                held_by=lambda board, card_id: held,
                is_external_run=lambda run_id: False,
                split_runner_ref=lambda runner_id: (runner_id, None),
            )
            observed = await api.invoke_read_only("work-execution/card-observation", {"card_id": "T-1", "board": "demo/wi_unit"})
            alive = await api.invoke_read_only("work-execution/check-run", {"card_id": "T-1", "run_id": "run-1", "board": "demo/wi_unit"})
            assert observed["card"]["id"] == "T-1" and alive["alive"] is True
            renewed = await api.invoke("work-execution/renew-run", {"card_id": "T-1", "run_id": "run-1", "runner_id": "runner-a", "board": "demo/wi_unit"})
            completed = await api.invoke("work-execution/complete-card", {"card_id": "T-1", "run_id": "run-1", "runner_id": "runner-a", "result": "done", "board": "demo/wi_unit"})
            blocked = await api.invoke("work-execution/block-card", {"card_id": "T-1", "run_id": "run-1", "runner_id": "runner-a", "reason": "need approval", "board": "demo/wi_unit"})
            assert renewed["holder"] == {"user": "runner", "hand": "runner-a"}
            assert completed["completed"] == "T-1" and blocked["blocked"] == "T-1"
            channels._test_founder = True
            controlled = await api.invoke("work-execution/control-complete-card", {
                "card_id": "T-1", "run_id": "run-1", "result": "human accepted",
                "board": "demo/wi_unit",
            })
            controlled_block = await api.invoke("work-execution/control-block-card", {
                "card_id": "T-1", "run_id": "run-1", "reason": "human review",
                "board": "demo/wi_unit",
            })
            assert controlled["holder"] == "runner/runner-a"
            assert controlled_block["holder"] == "runner/runner-a"
            channels._test_founder = False
            try:
                await api.invoke("work-execution/control-complete-card", {
                    "card_id": "T-1", "run_id": "run-1", "result": "forbidden",
                    "board": "demo/wi_unit",
                })
            except Exception as error:
                assert isinstance(error.__cause__, PermissionError)
            else:
                raise AssertionError("non-founder took over a live Card run")
            channels.work_plan_api = SimpleNamespace(
                commit_plan=lambda workitem_ref, subtasks, planner_ref=None, workflow_ref=None: {
                    "ok": True, "workitem_ref": workitem_ref, "subtasks": subtasks,
                    "planner_ref": planner_ref, "workflow_ref": workflow_ref,
                }
            )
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
            channels.execution_api.engine = original_engine
            channels.work_plan_api = original_work_plan_api


def main() -> int:
    asyncio.run(check())
    print("oc_app WorkExecution controller: native scoped observations pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
