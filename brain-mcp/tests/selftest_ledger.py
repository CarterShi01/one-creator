#!/usr/bin/env python3
"""Offline red/green tests for the concern ledger (ADR 0095).

三条硬性质与验证面 §4 一致:**离线 · 确定性 · 零花费** —— 临时目录 store,不碰真实数据、
不起网络、不 import hermes_cli(故必须在 vendor-free 子集里)。

它守的是一类常规单测覆盖不到的东西:台账条目**必须锚定人当初写下的关注点**。
一条孤儿条目不会让任何东西崩,它只是悄悄把台账变回"agent 干了什么"的流水 ——
而那正是本台账存在的理由要消灭的。所以孤儿必须在**磁盘被改之前**弹回。

Run:  python3 brain-mcp/tests/selftest_ledger.py
"""

import copy
import os
import shutil
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
from workitem_errors import WorkItemConflict, WorkItemValidationError  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))            # 仓根:公民在这里
from domain import CitizenError  # noqa: E402

# G8 之后台账的实现是公民,它抛的是 `domain` 的族(声明层 import 不到 workitem_errors)。
# 两族都收 —— 这个文件现在同时测**旧 service 的读面**与**公民的写面**。
_REJECTIONS = (WorkItemValidationError, WorkItemConflict, CitizenError)
from workitem_service import WorkItemService  # noqa: E402
from workitem_store import WorkItemStore  # noqa: E402


results = []


def check(name, condition, detail=""):
    results.append(bool(condition))
    print(("PASS " if condition else "FAIL ") + name + (("  — %s" % detail) if detail else ""))


def rejects(name, call, needle=""):
    try:
        call()
    except _REJECTIONS as error:
        check(name, needle in str(error), "%s: %s" % (type(error).__name__, str(error)[:120]))
    else:
        check(name, False, "预期被拒,却成功了")


def authority():
    return {
        "project_refs": {"project://one-creator"},
        "goal_refs": {"goal://ship"},
        "role_refs": {"agent://cto", "agent://dev"},
        "hand_refs": {"hand://cc-core"},
        "workflow_refs": set(),
        "board_refs_by_project": {"project://one-creator": "kanban://one-creator"},
    }


def draft(with_ask=True):
    document = {
        "title": "OAuth login",
        "objective": "把登录接口重构成 OAuth",
        "project_ref": "project://one-creator",
        "goal_refs": ["goal://ship"],
        "success_criteria": ["登录不能变慢", "老 token 继续可用"],
        "constraints": ["不动生产库 schema"],
        "labels": {
            "kind": "feature", "intent": "build", "source": "founder",
            "impact": "medium", "urgency": "normal", "risk": "low",
            "horizon": "this-cycle", "tags": [],
        },
    }
    if with_ask:
        document["ask"] = {
            "verbatim": "把登录接口重构成 OAuth",
            "premises": ["现有 session 表可以照搬"],
            "not_this": ["不改前端登录页的视觉"],
        }
    return document


class Clock:
    """单调假时钟 —— `at` 是排序键,测"最新判定"就必须让它真的会变。"""

    def __init__(self):
        self.tick = 0

    def __call__(self):
        self.tick += 1
        return "2026-08-06T00:%02d:00Z" % self.tick


class FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def decorate(fn):
            self.tools[fn.__name__] = fn
            return fn
        return decorate


class FakeKanban:
    """够 bind_root + execution 用的最小假看板 —— 不碰 hermes_cli,保持 vendor-free。"""

    def ensure_board(self, slug):
        """`bind_root` 建卡前的板初始化(ADR 0112 收尾复查补的一步)。假板永远"已存在"。"""
        return {"ok": True, "already": True}

    def find_by_created_by(self, marker, board=None, include_archived=False):
        return {"cards": []}

    def create(self, title, **kwargs):
        return {"id": 42}

    def subgraph(self, root_id, board=None):
        return {"cards": [{"id": 42, "status": "triage", "depth": 0, "assignee": "dev"}]}


class CitizenLedger:
    """`workitem_service.append_ledger` / `ack_ledger` 的继任者(ADR 0103 · G8 已删)。

    **只换入口,不换性质** —— 下面每一条断言原样保留,连 needle 都没动。
    返回值统一成**行本身**(旧 service 的形状),免得三十条断言跟着改壳。
    """

    def __init__(self, service):
        _wire_citizen(service)
        from workitem.manager import WorkItemManager                  # noqa: PLC0415
        self._manager = WorkItemManager()

    def append(self, ref, entries, expected, card_ref=None):
        return self._manager.invoke("ledger_append", ref, entries, expected, card_ref)["entry"]

    def ack(self, ref, indexes, expected):
        return self._manager.invoke("ledger_ack", ref, indexes, expected)["entry"]

    def create(self, draft):
        """`workitem_service.create` 的继任者(G8 已删)。

        本文件测的是**台账**,不是绑 root —— 所以 `bind_root` 端口在
        `_wire_citizen` 里接的是这份 service 自己的实现,而它没有假看板。
        这里给一个原样返回的桩,让建这一步落在台账要的前置上。
        """
        import uuid                                             # noqa: PLC0415

        from workitem.manager import configure_ports            # noqa: PLC0415
        from workitem.model import WorkItem                     # noqa: PLC0415
        configure_ports(bind_root=lambda ref: WorkItem.get(ref).to_dict())
        return self._manager.invoke(
            "workitem_create", request_id=str(uuid.uuid4()),
            created_by_ref="principal://founder", **draft)["workitem"]


def _wire_citizen(service):
    """把 workitem 公民绑到**本测试这一份** service/store 上(ADR 0103 · G5 之后)。

    ★ 2026-08-10:`workitem_create` / `workitem_ledger` 之下已经是
    `WorkItemManager`,而 manager 要 `WorkItem.__store__` 与运行期端口。
    本文件**不经 `app/wiring.py`**(那会拉起真 `oc.db` 与真 Hermes,毁掉
    「离线 · 确定性 · 零花费」三条),所以在这里自己接一份。

    两处刻意:
      · **store 复用 service 自己那份**(`WorkItemRows(store=...)`),不另起内存版
        —— 本文件的价值正是「工具面 → 真 service → 真 schema」,换成内存假件
        就把真 schema 校验这一格测没了。
      · **只注需要的四个端口**。`accept`/`cancel` 那几个不注 —— 没注入就响亮失败,
        比塞个假实现更诚实(这四个工具本来也不该走到那里)。
    """
    import workitem_citizen_store

    from workitem.manager import configure_ports
    from workitem.model import WorkItem

    WorkItem.__store__.bind(workitem_citizen_store.WorkItemRows(store=service.store))
    configure_ports(
        clock=service.clock,
        authorities=service.authority_provider,
        context_unit=lambda manifest, created_by: service._ensure_context_unit(
            manifest, created_by),
        bind_root=lambda ref: service.bind_root(ref),
    )


def _wire_check(root):
    """工具面 → 真 service → 真 schema。返回 [(name, condition, detail)]。"""
    import asyncio

    import persona as PERSONA
    import workitem_api

    out = []
    service = WorkItemService(WorkItemStore(root=os.path.join(root, "wire")),
                              authority_provider=authority, kanban=FakeKanban())
    _wire_citizen(service)
    hand = FakeMCP()
    workitem_api.register(hand, io=_direct_io, principal="carter", role="hand",
                          service=service, tools=PERSONA.HAND_WORKITEM_INTENTS)
    out.append(("手面恰好四件(intake 三件 + 台账)",
                set(hand.tools) == {"workitem_create", "workitem_get",
                                    "workitem_list", "workitem_ledger"},
                str(sorted(hand.tools))))

    async def exercise():
        # ★ 回归钉:**不传 autonomy** 必须能建成。此前默认 `{}` 让这条路径必然 validation 失败。
        # ★ 2026-08-10:改**按名传参**。G5 之后签名由 `WorkItemManager.workitem_create`
        #   反射产出,参数次序与旧手写工具不同(旧 request_id 在最前),位置调用会整体错位。
        created = await hand.tools["workitem_create"](
            request_id="7195853d-f6f1-4b98-a17a-5ca750e40b5d",
            project_ref="project://one-creator",
            title="OAuth login", objective="重构成 OAuth",
            goal_refs=["goal://ship"], success_criteria=["登录不能变慢"],
            constraints=["不动生产库 schema"],
            labels={"kind": "feature", "intent": "build", "source": "founder",
                    "impact": "medium", "urgency": "normal", "risk": "low",
                    "horizon": "this-cycle", "tags": []},
            ask={"verbatim": "把登录接口重构成 OAuth",
                 "premises": ["现有 session 表可以照搬"],
                 "not_this": ["不改前端登录页的视觉"]})
        out.append(("不传 autonomy 也能建成(schema 要的是字符串枚举/null,不是 {})",
                    created.get("ok") is True, str(created.get("error"))))
        if created.get("ok") is not True:
            return
        # ⚠️ 取 `workitem` 不是 `entry`:`workitem_create` 回的两个键**不是同一行** ——
        #   `entry` 是落盘那一刻的行,`workitem` 是 `bind_root` 绑完 root Card **之后**的行。
        #   真 store 上 bind_root 会把 revision 顶掉,拿 `entry` 的 revision 去 CAS 必冲突。
        item = created["workitem"]
        ref = "workitem://one-creator/%s" % item["id"]
        out.append(("原话经工具面落盘", item["ask"]["verbatim"] == "把登录接口重构成 OAuth", ""))
        # ★ 用 `.get()` 而不是下标:两条写路径对**可选字段缺省**的落法不同 ——
        #   旧 `workitem_service.create` 显式写 `"autonomy": None`(键在、值 null),
        #   公民路径**整个键不落**。schema 里 autonomy 不在 `required`,两种都合法,
        #   全仓也没有生产消费者下标取它(只有选测)。这条钉的性质是
        #   **「缺省不是 {}」**(当初的真 bug),那个性质两条路径都成立。
        out.append(("autonomy 缺省不是 {}(缺省 = 无值)",
                    item.get("autonomy") is None, repr(item.get("autonomy"))))

        both = await hand.tools["workitem_ledger"](
            ref, item["revision"], entries=[{"ref": "new", "verdict": "new", "one_line": "x"}],
            ack=[0])
        out.append(("entries 与 ack 不得同时给",
                    both.get("ok") is False and both["error"]["code"] == "bad_request", ""))
        neither = await hand.tools["workitem_ledger"](ref, item["revision"])
        out.append(("entries 与 ack 不得都不给",
                    neither.get("ok") is False and neither["error"]["code"] == "bad_request", ""))

        appended = await hand.tools["workitem_ledger"](
            ref, item["revision"], card_ref="kanban://one-creator/42",
            entries=[{"ref": "success:0", "verdict": "met", "one_line": "多 4ms(上限 50ms)"},
                     {"ref": "premise:0", "verdict": "broken", "one_line": "缺 provider 列"}])
        out.append(("经工具面追加成功且回带 concerns",
                    appended.get("ok") is True and len(appended["concerns"]["concerns"]) == 4, ""))
        out.append(("open_broken 上浮给 /next",
                    [row["ref"] for row in appended["concerns"]["open_broken"]] == ["premise:0"], ""))

        got = await hand.tools["workitem_get"](ref)
        out.append(("workitem_get 带 concerns 表", "concerns" in got, ""))

        # 跨用户:同一个 not-found,不做存在性预言
        other = FakeMCP()
        workitem_api.register(other, io=_direct_io, principal="mallory", role="hand",
                              service=service, tools=PERSONA.HAND_WORKITEM_INTENTS)
        leaked = await other.tools["workitem_ledger"](
            ref, appended["workitem"]["revision"],
            entries=[{"ref": "new", "verdict": "new", "one_line": "steal"}])
        out.append(("别人的活写不进,且返回同一个 not-found(无存在性预言)",
                    leaked.get("ok") is False and leaked["error"]["code"] == "not-found", ""))

        # ★ 公民异常族**必须**在门面上翻成 workitem 错误码。
        #   G8 把台账搬进公民之后,「改一件已关掉的活」抛的是 `domain.ConflictError`,
        #   而不再是 `WorkItemConflict`。不翻的话它会掉进兜底、报成
        #   `workitem-runtime-unavailable`(= "服务挂了",调用方会去重试)——
        #   错误码从**契约拒绝**退化成**服务故障**,是这次搬迁最容易悄悄丢的一格。
        row = copy.deepcopy(service.store.get(ref))
        row["status"] = "canceled"
        row["revision"] += 1
        service.store.replace(ref, row, row["revision"] - 1)
        closed = await hand.tools["workitem_ledger"](
            ref, row["revision"],
            entries=[{"ref": "new", "verdict": "new", "one_line": "关掉之后还想写"}])
        out.append(("终态经门面追加 → conflict(不是 runtime-unavailable)",
                    closed.get("ok") is False and closed["error"]["code"] == "conflict",
                    str(closed.get("error"))))

    asyncio.run(exercise())
    return out


async def _direct_io(fn, *args, **kwargs):
    return fn(*args, **kwargs)


def main():
    root = tempfile.mkdtemp(prefix="oc-ledger-")
    try:
        clock = Clock()
        service = WorkItemService(WorkItemStore(root=root),
                                  authority_provider=authority, clock=clock)
        ledger = CitizenLedger(service)

        # ── 建:ask 落进 manifest,ledger 恒从空开始 ──────────────────────────
        item = ledger.create(draft())
        ref = "workitem://one-creator/%s" % item["id"]
        check("create 带 ask → 原话落盘", item["ask"]["verbatim"] == "把登录接口重构成 OAuth")
        check("create 台账从空开始", item["ledger"] == [])

        bare = ledger.create(draft(with_ask=False))
        # "没跑过 /ask" 与 "跑了但什么都没抽出来" 是两回事,别把前者压成 {}。
        # `.get()`:公民对**可选字段缺省**是整个键不落(旧 service 显式写 null)。
        # 两种都合 schema(`ask` 不在 required),守的性质是「不被压成 {}」——
        # "没跑过 /ask" 与 "跑了但什么都没抽出来" 是两回事,那条两边都成立。
        check("不带 ask 也合法,且缺省是无值(不是 {})",
              bare.get("ask") is None and bare["ledger"] == [], repr(bare.get("ask")))

        # ── 追加 ───────────────────────────────────────────────────────────
        saved = ledger.append(ref, [
            {"ref": "success:0", "verdict": "met", "one_line": "实测多 4ms(上限 50ms)",
             "evidence_ref": "repo://one-creator/bench/login.md"},
            {"ref": "premise:0", "verdict": "broken", "one_line": "session 表缺 provider 列"},
        ], item["revision"], card_ref="kanban://one-creator/42")
        check("追加两条只涨一个 revision", saved["revision"] == item["revision"] + 1,
              str(saved["revision"]))
        check("at 由服务端填", all(row["at"].startswith("2026-08-06T") for row in saved["ledger"]))
        check("acked 恒从 False 开始", all(row["acked"] is False for row in saved["ledger"]))
        check("整批 card_ref 落到每条上",
              all(row["card_ref"] == "kanban://one-creator/42" for row in saved["ledger"]))

        # ── 幂等:重跑 /result 是常态 ────────────────────────────────────────
        replayed = ledger.append(ref, [
            {"ref": "success:0", "verdict": "met", "one_line": "实测多 4ms(上限 50ms)",
             "evidence_ref": "repo://one-creator/bench/login.md",
             "card_ref": "kanban://one-creator/42"},
        ], saved["revision"])
        check("同一条重放幂等:不重复、revision 不涨",
              len(replayed["ledger"]) == 2 and replayed["revision"] == saved["revision"],
              "%d 条 / rev %d" % (len(replayed["ledger"]), replayed["revision"]))

        # ── 孤儿条目必须在磁盘被改之前弹回 ──────────────────────────────────
        before = copy.deepcopy(service.store.get(ref))
        rejects("指向不存在的关注点 → 拒",
                lambda: ledger.append(
                    ref, [{"ref": "success:9", "verdict": "met", "one_line": "x"}],
                    before["revision"]),
                "越界")          # 公民的措辞;旧 service 说 "out of range"
        check("被拒之后磁盘未被修改", service.store.get(ref) == before)
        rejects("verdict=new 却锚定了具体条目 → 拒",
                lambda: ledger.append(
                    ref, [{"ref": "success:0", "verdict": "new", "one_line": "x"}],
                    before["revision"]),
                "要求 ref 'new'")   # 同上
        rejects("未知字段 → 拒(构造式白名单)",
                lambda: ledger.append(
                    ref, [{"ref": "new", "verdict": "new", "one_line": "x", "severity": "high"}],
                    before["revision"]),
                "未知字段")
        rejects("空 entries → 拒", lambda: ledger.append(ref, [], before["revision"]),
                "非空")

        # ── new:unknown unknowns 的事后捕获口,无锚但合法 ───────────────────
        saved = ledger.append(ref, [
            {"ref": "new", "verdict": "new", "one_line": "回调地址要按环境配"},
        ], before["revision"])
        check("new 条目无锚也合法", len(saved["ledger"]) == 3)

        # ── ack:只有 broken 能 ack,其余报错而不是静默跳过 ───────────────────
        rejects("ack 一条 met → 报错(不静默)",
                lambda: ledger.ack(ref, [0], saved["revision"]),
                "只有 broken")
        rejects("ack 越界下标 → 报错",
                lambda: ledger.ack(ref, [99], saved["revision"]), "越界")
        acked = ledger.ack(ref, [1], saved["revision"])
        check("ack broken 成功", acked["ledger"][1]["acked"] is True)
        replay_ack = ledger.ack(ref, [1], acked["revision"])
        check("ack 重放幂等,revision 不涨", replay_ack["revision"] == acked["revision"])

        # ── 派生读 ─────────────────────────────────────────────────────────
        check("open_concerns 扣掉已 ack 的", service.open_concerns(acked) == [])
        fresh = ledger.append(ref, [
            {"ref": "constraint:0", "verdict": "broken", "one_line": "必须加一列才能上线"},
        ], acked["revision"])
        opened = service.open_concerns(fresh)
        check("open_concerns 只回未 ack 的 broken",
              len(opened) == 1 and opened[0]["ref"] == "constraint:0", str(opened))

        table = service.concern_table(fresh)
        by_ref = {row["ref"]: row for row in table["concerns"]}
        check("concern_table 展平四个来源",
              {"success:0", "success:1", "constraint:0", "premise:0", "not_this:0"} <= set(by_ref),
              str(sorted(by_ref)))
        check("每条带上人当初的原话", by_ref["success:0"]["text"] == "登录不能变慢")
        check("没被判过的条目 verdict 为空", by_ref["success:1"]["verdict"] is None)
        check("unanswered 列出没被判过的", "success:1" in table["unanswered"])
        check("new 条目单列在 surfaced", len(table["surfaced"]) == 1)

        # 同一个 ref 判两次 → 表里取**最新**那条,历史仍在 ledger 里
        later = ledger.append(ref, [
            {"ref": "success:0", "verdict": "shifted", "one_line": "多 40ms,仍在上限内"},
        ], fresh["revision"])
        table = service.concern_table(later)
        by_ref = {row["ref"]: row for row in table["concerns"]}
        check("同一 ref 取最新判定", by_ref["success:0"]["verdict"] == "shifted")
        check("历史仍留在台账里(表是视图,台账是真相)",
              [row["verdict"] for row in later["ledger"] if row["ref"] == "success:0"]
              == ["met", "shifted"])

        # ── CAS 与终态 ─────────────────────────────────────────────────────
        stale = copy.deepcopy(service.store.get(ref))
        rejects("过期 revision → 冲突",
                lambda: ledger.append(
                    ref, [{"ref": "new", "verdict": "new", "one_line": "y"}], 1),
                "revision")
        check("冲突后磁盘未变", service.store.get(ref) == stale)

        terminal = copy.deepcopy(stale)
        terminal["status"] = "canceled"
        terminal["revision"] += 1
        service.store.replace(ref, terminal, stale["revision"])
        rejects("终态 WorkItem 拒追加",
                lambda: ledger.append(
                    ref, [{"ref": "new", "verdict": "new", "one_line": "z"}],
                    terminal["revision"]),
                "terminal")
        rejects("终态 WorkItem 拒 ack",
                lambda: ledger.ack(ref, [0], terminal["revision"]), "terminal")

        # ── ledger 不在业务 patch 面 ────────────────────────────────────────
        # 放进去 = 一次 patch 能覆盖整段历史,与 planner_ref 同一条判据。
        # 同上:白名单的真相源是 `@write(fields=)`,`ledger` 不在里面 ——
        # 放进去 = 一次 patch 能覆盖整段历史,与 planner_ref 同一条判据。
        from workitem.manager import WorkItemManager                  # noqa: PLC0415
        editable = dict(WorkItemManager.methods())["workitem_update"].__operation__.patch_fields
        check("ledger 不在 workitem_update 的可写字段里(改不了 = 表达不出来)",
              "ledger" not in editable, str(sorted(editable)))

        # ── 线上工具面(真 service,不是 FakeService)────────────────────────
        # ★ 既有 `selftest_workitem_api` 全程用 FakeService,于是**真校验从没被工具面跑过** ——
        #   `workitem_create` 把 `autonomy` 默认成 `{}`(schema 要的是 "mode-a"/"mode-b"/null),
        #   任何不传 autonomy 的调用都会 validation 失败,而这条路径没有任何测试覆盖。
        #   这里补上:工具面 → 真 service → 真 schema 走一遍。
        wire = _wire_check(root)
        for name, condition, detail in wire:
            check(name, condition, detail)

        failed = results.count(False)
        print("PASS ledger selftest (%d checks)" % len(results) if not failed
              else "FAIL %d/%d checks" % (failed, len(results)))
        return 1 if failed else 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
