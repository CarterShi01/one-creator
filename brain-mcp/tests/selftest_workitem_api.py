#!/usr/bin/env python3
"""WorkItem MCP registration, tool subset, wire shape, and error mapping tests."""

import asyncio
import os
import sys
import tempfile
import typing


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
import mutation_contract as MUTATION  # noqa: E402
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
    """★ `created_by_ref` 在 `workitem.schema.json` 里是**必填**的,所以 fake 也必须带 ——
    此前不带,于是 W2 的归属过滤一上来就把 fixture 全滤没了。fake 与 schema 不一致时,
    受害的永远是下一个改动:它会以为自己写错了。"""

    def __init__(self, owner_ref="principal://founder"):
        self.calls = []
        self.owner_ref = owner_ref

    def create_with_root(self, draft, created_by_ref, request_id):
        self.calls.append(("create", draft, created_by_ref, request_id))
        return {"workitem": {"id": "wi_test", "status": "active", "revision": 2,
                             "created_by_ref": created_by_ref},
                "deduped": False}

    def view(self, ref):
        self.calls.append(("get", ref))
        return {"workitem": {"id": "wi_test", "created_by_ref": self.owner_ref},
                "execution": {"known": True}}

    def list(self, project_ref):
        return {"items": [{"id": "wi_test", "created_by_ref": self.owner_ref},
                          {"id": "wi_other", "created_by_ref": "principal://somebody-else"}],
                "errors": []}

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
    tmp = tempfile.mkdtemp(prefix="oc-workitem-api-")
    saved_audit = os.environ.get("OC_MUTATION_AUDIT_LOG")
    os.environ["OC_MUTATION_AUDIT_LOG"] = os.path.join(tmp, "mutations.jsonl")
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
        # 非顺利路径 W2:整图作废(「这件事**达成了**,剩下的卡不做」)。
        # 与 `workitem_cancel`(「这件事**不做了**」)是两个不同的动作,别合并。
        "workitem_abandon",
        # ADR 0095:关注点台账。座舱与手都有 —— 它是给人的那一份摘要的写口。
        "workitem_ledger",
    }
    assert set(cockpit.tools) == expected, sorted(set(cockpit.tools) ^ expected)

    async def exercise():
        created = await bot.tools["workitem_create"](
            "7195853d-f6f1-4b98-a17a-5ca750e40b5d", "Title", "Objective",
            "project://one-creator", [], ["passes"], [],
            {"kind": "feature", "intent": "build", "source": "founder",
             "impact": "low", "urgency": "normal", "risk": "low",
             "horizon": "this-cycle", "tags": []},
            {"coordinator_role_ref": "agent://cto"},
            {"mode": "mode-b"})
        assert created["ok"] is True and created["workitem"]["id"] == "wi_test"
        assert service.calls[0][2] == "principal://founder"
        assert service.calls[0][1]["autonomy"] == {"mode": "mode-b"}, service.calls[0][1]
        got = await cockpit.tools["workitem_get"]("workitem://one-creator/wi_test")
        assert got["ok"] is True and got["execution"]["known"] is True
        listed = await cockpit.tools["workitem_list"]("project://one-creator")
        # ★ 实施计划 W2:list 按 owner 过滤 —— fixture 里有一件是别人的,不该出现。
        assert listed["ok"] is True and len(listed["items"]) == 1, listed
        assert listed["items"][0]["id"] == "wi_test"
        assert listed["filtered_not_mine"] == 1, listed
        updated = await cockpit.tools["workitem_update"](
            "workitem://one-creator/wi_test", {"title": "New"}, 2,
            approval_ref="records://approval:cockpit:workitem:wi_test-r2-update",
            approval_choice="once", approval_source="cockpit:workitem")
        assert updated["ok"] is True and updated["workitem"]["revision"] == 3
        rows = MUTATION.read()
        assert any(r.get("mutation") == "workitem_update"
                   and r.get("approval_ref") == "records://approval:cockpit:workitem:wi_test-r2-update"
                   and r.get("approval_choice") == "once"
                   and r.get("approval_source") == "cockpit:workitem"
                   for r in rows), rows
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

    # ── ★ 实施计划 W2:归属边界 ────────────────────────────────────────────
    #
    # 守两件事:① 别人的活读不到,且与"不存在"**逐字同貌**(不给存在性 oracle);
    #          ② 归属来自**请求身份**(contextvar),不来自参数也不来自注册期默认。
    import principal_ctx as PC

    async def ownership():
        mine = FakeMCP()
        workitem_api.register(mine, io=direct_io, principal="founder", role="cockpit",
                              service=FakeService(owner_ref="principal://carter"))

        # 无请求身份 → 回落注册期 principal("founder") → 这件 carter 的活读不到
        got = await mine.tools["workitem_get"]("workitem://one-creator/wi_test")
        assert got["ok"] is False and got["error"]["code"] == "not-found", got

        # 有请求身份且就是 owner → 读得到
        token = PC.set_current("carter")
        try:
            got = await mine.tools["workitem_get"]("workitem://one-creator/wi_test")
            assert got["ok"] is True and got["execution"]["known"] is True, got
            listed = await mine.tools["workitem_list"]("project://one-creator")
            assert [w["id"] for w in listed["items"]] == ["wi_test"], listed
        finally:
            PC.reset(token)

        # 有请求身份但不是 owner → 与"不存在"**逐字相同**的错误
        token = PC.set_current("tseme")
        try:
            stolen = await mine.tools["workitem_get"]("workitem://one-creator/wi_test")
            ghost = await mine.tools["workitem_get"]("workitem://one-creator/wi_nope")
            assert stolen["error"]["code"] == ghost["error"]["code"] == "not-found"
            assert stolen["error"]["message"] == ghost["error"]["message"], (stolen, ghost)
            listed = await mine.tools["workitem_list"]("project://one-creator")
            assert listed["items"] == [], listed
        finally:
            PC.reset(token)

        # 建活时归属**恒来自调用者**,参数指定不了
        token = PC.set_current("tseme")
        try:
            svc = FakeService()
            m2 = FakeMCP()
            workitem_api.register(m2, io=direct_io, principal="founder", role="cockpit",
                                  service=svc, tools={"workitem_create"})
            await m2.tools["workitem_create"](
                "7195853d-f6f1-4b98-a17a-5ca750e40b5d", "T", "O", "project://one-creator",
                [], ["passes"], [],
                {"kind": "feature", "intent": "build", "source": "founder", "impact": "low",
                 "urgency": "normal", "risk": "low", "horizon": "this-cycle", "tags": []},
                None, {"mode": "mode-a"})
            assert svc.calls[0][2] == "principal://tseme", svc.calls[0]
            assert svc.calls[0][1]["autonomy"] == {"mode": "mode-a"}, svc.calls[0][1]
        finally:
            PC.reset(token)

    asyncio.run(ownership())
    if saved_audit is None:
        os.environ.pop("OC_MUTATION_AUDIT_LOG", None)
    else:
        os.environ["OC_MUTATION_AUDIT_LOG"] = saved_audit
    print("PASS WorkItem MCP surface/subsets/wire/errors + W2 归属边界")
    return 0


if __name__ == "__main__":
    sys.exit(main())
