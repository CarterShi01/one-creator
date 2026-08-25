"""A dead Prefect attempt converges from running to blocked, never replayed."""
from __future__ import annotations

import asyncio
import tempfile
from unittest.mock import patch

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.channels import OneCreatorChannels
from oc_app.domains.work_execution import WorkExecutionRole
from oc_app.domains.work_execution.controllers import role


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
        common = (
            patch.object(channels.activity_repository, "nodes", return_value=[]),
            patch.object(role, "_visible_boards", return_value=["demo/wi_unit"]),
            patch.object(role.run, "awaiting_hand_multi",
                         return_value={"awaiting": [CANDIDATE]}),
            patch.object(role, "_policies", return_value={
                "demo/wi_unit": {"autonomy": "mode-a", "allowed_hand_refs": (),
                                 "preferred_hand_refs": (), "tool_policy": {}}}),
            patch.object(role, "schedulable", return_value=[{"node_id": "runner-a"}]),
            patch.object(role.routing, "filter_by_placement",
                         side_effect=lambda cards, **_kwargs: (cards, {})),
            patch.object(role.lease, "owned_keys_multi", return_value=set()),
            patch.object(role.cards, "get", return_value=dict(CANDIDATE)),
            patch.object(role.cards, "set_status",
                         side_effect=lambda *args, **kwargs: changed.append((args, kwargs)) or {"ok": True}),
            patch.object(role.run, "emit_event",
                         side_effect=lambda *args, **kwargs: events.append((args, kwargs)) or {"ok": True}),
        )
        for item in common:
            item.start()
        try:
            with patch.object(role.prefect_execution, "verify", return_value={
                    "ok": False, "state": "FAILED", "reason": "flow-or-card-superseded"}):
                result = await api.invoke("work-execution/next-work", {
                    "project": "demo", "automated": True, "runner_id": f"runner-a#prefect:{NEW}",
                    "executor": "hermes", "hand_ref": "hand://runner-a", "limit": 1,
                })
            assert result["count"] == 0 and result["leased"][0]["stale"] is True
            assert changed[-1][0][1] == "blocked"
            assert events[-1][1]["payload"]["reason"] == "runner.prefect_not_live"

            changed.clear(); events.clear()
            with patch.object(role.prefect_execution, "verify", return_value={
                    "ok": False, "reason": "prefect-unavailable:ConnectionError"}):
                result = await api.invoke("work-execution/next-work", {
                    "project": "demo", "automated": True,
                    "runner_id": "runner-a#prefect:33333333-3333-4333-8333-333333333333",
                    "executor": "hermes", "hand_ref": "hand://runner-a", "limit": 1,
                })
            assert result["count"] == 0 and not changed and not events
        finally:
            for item in reversed(common):
                item.stop()


def main() -> int:
    asyncio.run(check())
    print("Runner stale Prefect convergence: dead blocks, unavailable stays fenced")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
