"""Native Contexture receipt for WorkExecution HITL state projection."""

from __future__ import annotations

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.domains.work_execution import WorkExecutionRole
from oc_app.domains.work_execution.models import pending


async def check() -> None:
    request = pending.build_request(
        request_id="hitl-1", card="card://demo/root", board="board://demo",
        kind="permission", question="Approve this operation?", source="runner",
    )
    api = SystemAPI(compile_parts(name="work-execution", roots=(WorkExecutionRole,)).disclosure)
    result = await api.invoke_read_only("work-execution/parse-pending", {
        "notes": [{"id": "note-1", "created_at": "2026-08-23T00:00:00Z", "body": pending.request_body(request)}],
    })
    assert result["count"] == 1
    assert result["pending"][0]["request_id"] == "hitl-1"
    assert result["resolved_request_ids"] == []


def main() -> int:
    asyncio.run(check())
    print("oc_app WorkExecution: native HITL projection controller passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
