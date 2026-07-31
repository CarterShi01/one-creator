#!/usr/bin/env python3
"""WorkItem MCP registration, tool subset, wire shape, and error mapping tests."""

import asyncio
import os
import sys
import typing


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
import workitem_api  # noqa: E402
from workitem_errors import WorkItemConflict  # noqa: E402


class FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def decorate(function):
            typing.get_type_hints(function)
            self.tools[function.__name__] = function
            return function
        return decorate


class FakeService:
    def __init__(self):
        self.calls = []

    def create_with_root(self, draft, created_by_ref, request_id):
        self.calls.append(("create", draft, created_by_ref, request_id))
        return {"workitem": {"id": "wi_test", "status": "active", "revision": 2},
                "deduped": False}

    def view(self, ref):
        self.calls.append(("get", ref))
        return {"workitem": {"id": "wi_test"}, "execution": {"known": True}}

    def list(self, project_ref):
        return {"items": [{"id": "wi_test"}], "errors": []}

    def update(self, ref, patch, revision):
        return {"id": "wi_test", "revision": revision + 1, **patch}

    def accept(self, ref, artifact_ref, revision, actor="workitem-runtime"):
        return {"workitem": {"id": "wi_test", "status": "accepted", "revision": revision + 1},
            "receipt": {"ok": True}}

    def cancel(self, ref, revision, actor="workitem-runtime"):
        return {"workitem": {"id": "wi_test", "status": "canceled"},
                "execution": {"archived": ["41"]}, "receipt": {"ok": True}}


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


def main():
    bot = FakeMCP()
    service = FakeService()
    workitem_api.register(
        bot, io=direct_io, principal="founder", role="cockpit-bot",
        service=service, tools={"workitem_create"})
    assert set(bot.tools) == {"workitem_create"}

    cockpit = FakeMCP()
    workitem_api.register(
        cockpit, io=direct_io, principal="founder", role="cockpit",
        service=service)
    expected = {
        "workitem_create", "workitem_get", "workitem_list", "workitem_update",
        "workitem_accept", "workitem_cancel",
    }
    assert set(cockpit.tools) == expected

    async def exercise():
        created = await bot.tools["workitem_create"](
            "7195853d-f6f1-4b98-a17a-5ca750e40b5d", "Title", "Objective",
            "project://one-creator", [], ["passes"], [],
            {"kind": "feature", "intent": "build", "source": "founder",
             "impact": "low", "urgency": "normal", "risk": "low",
             "horizon": "this-cycle", "tags": []},
            {"coordinator_role_ref": "agent://cto"})
        assert created["ok"] is True and created["workitem"]["id"] == "wi_test"
        assert service.calls[0][2] == "principal://founder"
        got = await cockpit.tools["workitem_get"]("workitem://one-creator/wi_test")
        assert got["ok"] is True and got["execution"]["known"] is True
        listed = await cockpit.tools["workitem_list"]("project://one-creator")
        assert listed["ok"] is True and len(listed["items"]) == 1
        updated = await cockpit.tools["workitem_update"](
            "workitem://one-creator/wi_test", {"title": "New"}, 2)
        assert updated["ok"] is True and updated["workitem"]["revision"] == 3
        accepted = await cockpit.tools["workitem_accept"](
            "workitem://one-creator/wi_test", "repo://one-creator/index.yaml", 3)
        assert accepted["workitem"]["status"] == "accepted" and accepted["receipt"]["ok"] is True
        canceled = await cockpit.tools["workitem_cancel"](
            "workitem://one-creator/wi_test", 2)
        assert canceled["ok"] is True and canceled["execution"]["archived"] == ["41"]

        class BrokenService(FakeService):
            def view(self, ref):
                raise WorkItemConflict("revision changed")

        broken_mcp = FakeMCP()
        workitem_api.register(
            broken_mcp, io=direct_io, principal="founder", role="cockpit",
            service=BrokenService(), tools={"workitem_get"})
        failed = await broken_mcp.tools["workitem_get"]("workitem://one-creator/wi_test")
        assert failed == {"ok": False, "error": {
            "code": "conflict", "message": "revision changed"}}

    asyncio.run(exercise())
    print("PASS WorkItem MCP surface/subsets/wire/errors")
    return 0


if __name__ == "__main__":
    sys.exit(main())