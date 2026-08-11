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
import citizen_reflect as REFLECT  # noqa: E402
import mutation_contract as MUTATION  # noqa: E402
import workitem_api  # noqa: E402
from workitem.manager import WorkItemManager  # noqa: E402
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


def _wire_fake_runtime():
    """给**反射式**写工具接上假运行期 —— 复用 `selftest_manager.py` 已有的那套。

    ★ 2026-08-10:G5 之后 `workitem_create/update/accept/cancel` 走反射 → `WorkItemManager`,
    **不再经 `service.create_with_root`**。而 manager 要 `WorkItem.__store__` 与
    `clock`/`context_unit`/`bind_root` 等端口 —— 本文件此前只给了 `FakeService`,
    于是 create 一上来就 `RuntimeError: clock 端口未注入`,被 `_shape` 包成
    `workitem-runtime-unavailable`,真因看不见。

    **不在这里另写一套假件**:`workitem/workitem-ops/selftest_manager.py` 已经有
    `MemoryRows`(内存版 InjectedStore)与 `FakeRuntime.ports()`,两个选测共用一份。
    """
    repo = os.path.dirname(os.path.dirname(HERE))          # tests → brain-mcp → repo
    ops = os.path.join(repo, "workitem", "workitem-ops")
    if ops not in sys.path:
        sys.path.insert(0, ops)
    import selftest_manager as HARNESS                       # noqa: PLC0415
    from workitem.manager import configure_ports             # noqa: PLC0415
    from workitem.model import WorkItem                      # noqa: PLC0415

    runtime = HARNESS.FakeRuntime()
    WorkItem.__store__.bind(HARNESS.MemoryRows())
    # 只覆盖 `authorities` 一格:共用 harness 的闭集是给 `selftest_manager` 的
    # (`project://oc`),而本文件的 fixture 用 `project://one-creator` 与 `agent://cto`。
    # **不改 harness 本身** —— 那会动到另一个选测的基准。
    ports = runtime.ports()
    ports["authorities"] = lambda: {
        "project_refs": ["project://one-creator"],
        "goal_refs": [],
        "role_refs": ["agent://cto"],
        "hand_refs": [], "workflow_refs": [],
    }
    configure_ports(**ports)
    return runtime


def main():
    tmp = tempfile.mkdtemp(prefix="oc-workitem-api-")
    runtime = _wire_fake_runtime()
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
    specs = {row["name"]: row for row in REFLECT.tool_specs(WorkItemManager)}
    for name in ("workitem_update", "workitem_accept", "workitem_cancel"):
        revision = specs[name]["inputSchema"]["properties"]["expected_revision"]
        assert revision["type"] == "integer", (name, revision)

    async def exercise():
        # ★ 2026-08-10:改成**按名传参**。原来是十个位置参数,而 G5 之后签名由
        #   `WorkItemManager.workitem_create` 反射产出,**参数次序与旧手写工具不同**
        #   (旧:request_id 在最前;新:project_ref 在最前、request_id 靠后)。
        #   位置调用于是整体错位 —— `project_ref` 收到 None,报 `unknown project_ref`。
        #   MCP 本来就是**按名**下发参数的,所以按名写既是修复,也更贴近真实调用。
        created = await bot.tools["workitem_create"](
            request_id="7195853d-f6f1-4b98-a17a-5ca750e40b5d",
            project_ref="project://one-creator",
            title="Title", objective="Objective",
            goal_refs=[], success_criteria=["passes"], constraints=[],
            labels={"kind": "feature", "intent": "build", "source": "founder",
                    "impact": "low", "urgency": "normal", "risk": "low",
                    "horizon": "this-cycle", "tags": []},
            execution_policy={"coordinator_role_ref": "agent://cto"},
            # ⚠️ `autonomy` 是**字符串闭集** `("mode-a","mode-b")`(model.py:189,
            #    schema 同),不是 dict。旧 fixture 传 `{"mode": "mode-b"}` ——
            #    走 FakeService 时没人校验,所以一直没露馅;走公民就当场红。
            autonomy="mode-b")
        # ★ 2026-08-10:G5 之后 create 走反射 → manager,**不再经 `service.create_with_root`**,
        #   所以断言从「fake service 被这样调过」改成**盯真正的产出**。守的性质没变:
        #   ① 归属恒来自调用者(`injected=created_by_ref`,参数指定不了)
        #   ② autonomy 原样落盘
        #   后者比原来更强 —— 它盯的是**写进去的东西**,不是中间调用的形状。
        # `entry` 是落盘那一刻的行,`workitem` 是 bind_root 之后的行 —— 后者才是
        # 建完的真实状态(真 store 上 bind_root 会顶 revision),后续 CAS 都用它。
        entry = created["workitem"]
        assert created["ok"] is True, created
        assert entry["created_by_ref"] == "principal://founder", entry
        assert entry["autonomy"] == "mode-b", entry
        got = await cockpit.tools["workitem_get"]("workitem://one-creator/wi_test")
        assert got["ok"] is True and got["execution"]["known"] is True
        listed = await cockpit.tools["workitem_list"]("project://one-creator")
        # ★ 实施计划 W2:list 按 owner 过滤 —— fixture 里有一件是别人的,不该出现。
        assert listed["ok"] is True and len(listed["items"]) == 1, listed
        assert listed["items"][0]["id"] == "wi_test"
        assert listed["filtered_not_mine"] == 1, listed
        # ★ 2026-08-10:写口这一段整体改成**打在真被建出来的那件**上。
        #   G5 之前 `FakeService` 是无状态的,`wi_test` 想改几次改几次、accept 完还能
        #   cancel。走公民之后底下是**真的存储 + 真的状态机**:
        #     · 地址得是 create 真写进去的那个(否则 `CitizenNotFound`)
        #     · revision 得顺着涨(CAS 前置)
        #     · accept 之后是终态,**同一件再 cancel 落不下去**(`from_=("active",)`)
        #   所以 cancel 另建一件。读口(get/list)仍走 `FakeService` 的 `wi_test`,不变。
        ref = "workitem://one-creator/%s" % entry["id"]
        rev = entry["revision"]
        updated = await cockpit.tools["workitem_update"](
            workitem_ref=ref, title="New", expected_revision=rev,
            approval_ref="records://approval:cockpit:workitem:wi_test-r2-update",
            approval_choice="once", approval_source="cockpit:workitem")
        # `@write` 的返回是 `{"ok", "entry"}`(与 create 同型),没有 `workitem` 键
        #  —— 那是 `@transition` 才有的(accept/cancel 额外裹了收据与执行结果)。
        assert updated["ok"] is True, updated
        assert updated["entry"]["revision"] == rev + 1, updated
        assert updated["entry"]["title"] == "New", updated
        rows = MUTATION.read()
        assert any(r.get("mutation") == "workitem_update"
                   and r.get("approval_ref") == "records://approval:cockpit:workitem:wi_test-r2-update"
                   and r.get("approval_choice") == "once"
                   and r.get("approval_source") == "cockpit:workitem"
                   for r in rows), rows
        artifact_ref = "%s/artifact-index.yaml" % entry["context"]["root_ref"]
        accepted = await cockpit.tools["workitem_accept"](
            workitem_ref=ref, artifact_index_ref=artifact_ref,
            expected_revision=rev + 1)
        assert accepted["workitem"]["status"] == "accepted", accepted
        assert accepted["workitem"]["artifact_index_ref"] == artifact_ref, accepted
        # 收据断言从「fake 说 ok」改成**盯 outcome** —— 共用 harness 的 receipt 端口
        # 回的是 `{"outcome": ...}`。守的性质更准:盖的是「accepted」这一章。
        assert accepted["receipt"]["outcome"] == "accepted", accepted

        # cancel 另建一件 —— 上面那件已 accepted(终态)。
        runtime.cancel_result = {"archived": ["41"]}
        second = await bot.tools["workitem_create"](
            request_id="0f1c2d3e-4a5b-6c7d-8e9f-0a1b2c3d4e5f",
            project_ref="project://one-creator",
            title="Second", objective="To be canceled",
            goal_refs=[], success_criteria=["passes"], constraints=[],
            labels={"kind": "feature", "intent": "build", "source": "founder",
                    "impact": "low", "urgency": "normal", "risk": "low",
                    "horizon": "this-cycle", "tags": []},
            execution_policy={"coordinator_role_ref": "agent://cto"},
            autonomy="mode-b")
        assert second["ok"] is True, second
        canceled = await cockpit.tools["workitem_cancel"](
            workitem_ref="workitem://one-creator/%s" % second["workitem"]["id"],
            expected_revision=second["workitem"]["revision"])
        assert canceled["ok"] is True, canceled
        assert canceled["workitem"]["status"] == "canceled", canceled
        # 归档结果**原样透出** —— 这条守的是「子图作废的产出不被吞掉」。
        assert canceled["execution"]["archived"] == ["41"], canceled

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
            # ★ request_id 换一个新的:走真存储之后 `mode="create"` 的**幂等**是真的,
            #   沿用上面那条会命中去重、原样回那件 founder 的活,这条断言就假绿了。
            owned = await m2.tools["workitem_create"](
                request_id="b7c9e1a2-3d4f-5061-7283-94a5b6c7d8e9",
                project_ref="project://one-creator", title="T", objective="O",
                goal_refs=[], success_criteria=["passes"], constraints=[],
                labels={"kind": "feature", "intent": "build", "source": "founder",
                        "impact": "low", "urgency": "normal", "risk": "low",
                        "horizon": "this-cycle", "tags": []},
                execution_policy=None, autonomy="mode-a")
            # 断言从「fake 被这样调过」改成**盯落盘的那行**:注册时 principal 写的是
            # `founder`,而当前请求身份是 `tseme` —— 落下去的必须是后者。
            # 这比原来强:原来只证明"传给了 service",现在证明"写进去了"。
            assert owned["ok"] is True, owned
            assert owned["workitem"]["created_by_ref"] == "principal://tseme", owned["workitem"]
            assert owned["workitem"]["autonomy"] == "mode-a", owned["workitem"]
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
