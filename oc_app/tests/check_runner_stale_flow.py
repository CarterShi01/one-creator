"""A dead Prefect attempt converges from running to blocked, never replayed."""
from __future__ import annotations

import asyncio
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.execution import WorkExecutionRole
from oc_app.modules.execution.domain import routing


OLD = "11111111-1111-4111-8111-111111111111"
NEW = "22222222-2222-4222-8222-222222222222"
CANDIDATE = {"id": "1", "board": "demo/wi_unit", "title": "stale",
             "assignee": "developer", "status": "running", "run_id": OLD}


async def check() -> None:
    changed: list[tuple] = []
    events: list[tuple] = []
    with tempfile.TemporaryDirectory(prefix="oc-runner-stale-") as directory:
        channels = OneCreatorChannels(storage_root=directory, principal="runner",
                                      allowed_projects=("demo",))
        api = SystemAPI(compile_parts(name="runner-stale", roots=(WorkExecutionRole,),
                                      channels=channels).disclosure)
        application = channels.execution_api
        originals = (application.engine, application.work_plan_api,
                     application.workitem_api, application.activity)
        verdict = {"ok": False, "state": "FAILED", "reason": "flow-or-card-superseded"}
        application.engine = SimpleNamespace(
            awaiting_hand_multi=lambda boards, limit: {"awaiting": [dict(CANDIDATE)]},
            owned_keys_multi=lambda cards, holder: set(),
            split_runner_ref=lambda value: tuple(str(value).partition("#prefect:")[::2]),
            is_external_run=lambda value: bool(value),
            verify_external=lambda run_id, board, card_id: dict(verdict),
            emit_event=lambda *args, **kwargs: events.append((args, kwargs)) or {"ok": True},
            prioritize_owned_multi=lambda cards, holder: cards,
            split_and_acquire_multi=lambda cards, holder: (cards, []),
        )
        application.work_plan_api = SimpleNamespace(
            card_context=lambda card_id, board: dict(CANDIDATE),
            set_card_status=lambda *args, **kwargs: changed.append((args, kwargs)) or {"ok": True},
            annotate=lambda *args, **kwargs: True,
        )
        application.workitem_api = SimpleNamespace(
            list_workitems=lambda project=None: {"workitems": [{
                "status": "active", "created_by_ref": "principal://runner",
                "runtime": {"board_ref": "kanban://demo/wi_unit"},
                "autonomy": "mode-a", "execution_policy": {
                    "allowed_hand_refs": [], "preferred_hand_refs": [], "tool_policy": {},
                },
            }]}
        )
        application.activity = SimpleNamespace(schedulable_nodes=lambda: [])
        try:
            routed: list[str] = []
            def route(cards, **facts):
                routed.append(facts["runner_id"])
                return cards, {}

            with patch.object(routing, "filter_by_placement",
                              side_effect=route):
                result = await api.invoke("work-execution/next-work", {
                    "project": "demo", "automated": True, "runner_id": f"runner-a#prefect:{NEW}",
                    "executor": "hermes", "hand_ref": "hand://runner-a", "limit": 1,
                })
            assert result["count"] == 0 and result["leased"][0]["stale"] is True
            assert routed[-1] == "runner-a"
            assert changed[-1][0][1] == "blocked"
            assert events[-1][1]["payload"]["reason"] == "runner.prefect_not_live"

            changed.clear(); events.clear()
            verdict.clear(); verdict.update({
                "ok": False, "reason": "prefect-unavailable:ConnectionError"
            })
            with patch.object(routing, "filter_by_placement",
                              side_effect=route):
                result = await api.invoke("work-execution/next-work", {
                    "project": "demo", "automated": True,
                    "runner_id": "runner-a#prefect:33333333-3333-4333-8333-333333333333",
                    "executor": "hermes", "hand_ref": "hand://runner-a", "limit": 1,
                })
            assert result["count"] == 0 and not changed and not events
        finally:
            (application.engine, application.work_plan_api,
             application.workitem_api, application.activity) = originals


def main() -> int:
    asyncio.run(check())
    print("Runner stale Prefect convergence: dead blocks, unavailable stays fenced")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
