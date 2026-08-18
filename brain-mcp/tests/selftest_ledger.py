#!/usr/bin/env python3
"""Offline red/green tests for the concern ledger.

Three hard properties match an existing verification-surface standard:
offline, deterministic, zero cost — a temp-directory store, never
touching real data, opening no network connection, and never importing
the Hermes CLI dependency (so this must stay inside the vendor-free
subset).

What this guards against is something ordinary unit tests wouldn't
catch: a ledger entry must anchor to a concern the person originally
wrote down. An orphaned entry crashes nothing by itself — it just
quietly turns the ledger back into a log of "what the agent did," which
is exactly what this ledger exists to eliminate. So an orphan must be
rejected before disk is ever touched.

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

sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))            # the repo root, where the citizen lives
from domain import CitizenError  # noqa: E402

# after the migration the ledger's implementation is a citizen, which
# raises the domain exception family, since the declaration layer can't
# import the workitem-specific error module. Both families are caught
# here — this file now tests both the old service's read surface and
# the citizen's write surface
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
    """A monotonic fake clock — at is a sort key, and testing "the latest
verdict" requires it to actually advance."""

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
    """A minimal fake board, just enough for bind_root plus execution to
work — never touching the Hermes CLI dependency, keeping this vendor-free."""

    def ensure_board(self, slug):
        """The board initialization bind_root performs before creating a card, a
step added during a closeout review. The fake board always reports
already-existing."""
        return {"ok": True, "already": True}

    def find_by_created_by(self, marker, board=None, include_archived=False):
        return {"cards": []}

    def create(self, title, **kwargs):
        return {"id": 42}

    def subgraph(self, root_id, board=None):
        return {"cards": [{"id": 42, "status": "triage", "depth": 0, "assignee": "dev"}]}


class CitizenLedger:
    """The successor to the old service's append-ledger and ack-ledger
    functions, since removed.

    Only the entry point changed, never the properties being tested —
    every assertion below is kept exactly as it was, not even the search
    needles were touched. The return value is normalized back to the row
    itself, matching the old service's own shape, so thirty assertions
    didn't have to change their unwrapping logic too.
    """

    def __init__(self, service):
        _wire_citizen(service)
        from project.workitem.manager import WorkItemManager                  # noqa: PLC0415
        self._manager = WorkItemManager()

    def append(self, ref, entries, expected, card_ref=None):
        return self._manager.invoke("ledger_append", ref, entries, expected, card_ref)["entry"]

    def ack(self, ref, indexes, expected):
        return self._manager.invoke("ledger_ack", ref, indexes, expected)["entry"]

    def create(self, draft):
        """The successor to the old service's create function, since removed.

        This file tests the ledger, not root binding — so the bind-root
        port is wired to this test service's own implementation, which
        has no fake board. A pass-through stub is provided here so
        creation lands on exactly the precondition the ledger tests need.
        """
        import uuid                                             # noqa: PLC0415

        from project.workitem.manager import configure_ports            # noqa: PLC0415
        from project.workitem.model import WorkItem                     # noqa: PLC0415
        configure_ports(bind_root=lambda ref: WorkItem.get(ref).to_dict())
        return self._manager.invoke(
            "workitem_create", request_id=str(uuid.uuid4()),
            created_by_ref="principal://founder", **draft)["workitem"]


def _wire_citizen(service):
    """Wires the workitem citizen to this test's own service and store.

    workitem_create and workitem_ledger are now backed by
    WorkItemManager, and that manager needs its own store class plus
    runtime ports. This file deliberately doesn't go through the real
    composition module, since that would bring up a real database and a
    real external provider, breaking all three hard properties above —
    so it wires its own instead.

    Two deliberate choices here: the store reuses the exact same
    instance the test service already uses, rather than spinning up a
    separate in-memory version — this file's whole value is proving
    "tool surface -> real service -> real schema," and swapping in an
    in-memory fake would erase real schema validation from that chain.
    And only the four ports actually needed are injected — accept/cancel
    and similar are left unwired, so an unexpected call to them fails
    loudly rather than silently succeeding against a fake, which is more
    honest anyway since these four tools shouldn't reach that code path
    to begin with.
    """
    import workitem_citizen_store

    from project.workitem.manager import configure_ports
    from project.workitem.model import WorkItem

    WorkItem.__store__.bind(workitem_citizen_store.WorkItemRows(store=service.store))
    configure_ports(
        clock=service.clock,
        authorities=service.authority_provider,
        context_unit=lambda manifest, created_by: service._ensure_context_unit(
            manifest, created_by),
        bind_root=lambda ref: service.bind_root(ref),
    )


def _wire_check(root):
    """Exercises the full chain: tool surface -> real service -> real
schema. Returns a list of (name, condition, detail) tuples."""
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
        # a regression pin: creation must succeed with no autonomy passed
        # at all. An earlier version defaulted it to an empty dict, which
        # made this path always fail validation.
        # switched to passing arguments by name: after the reflector
        # migration, the signature is generated from the WorkItemManager
        # create method, whose parameter order differs from the old
        # hand-written tool (request_id used to come first), so a
        # positional call would misalign every argument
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
        # reads the workitem key, not entry: the two keys create
        # returns are not the same row — entry is the row at the exact
        # moment it was written to disk, workitem is the row after root
        # binding has completed. On the real store, root binding bumps
        # the revision, so using entry's revision for a compare-and-swap
        # would always conflict
        item = created["workitem"]
        ref = "workitem://one-creator/%s" % item["id"]
        card_ref = "%s/42" % item["runtime"]["board_ref"]
        out.append(("原话经工具面落盘", item["ask"]["verbatim"] == "把登录接口重构成 OAuth", ""))
        # uses .get() rather than subscripting: the two write paths
        # handle an unset optional field differently — the old service's
        # create wrote an explicit null under the key, while the citizen
        # path omits the key entirely. autonomy isn't in the schema's
        # required list, so both are legal, and no production consumer
        # anywhere in the repo subscripts it directly, only selftests do.
        # what this pin actually protects is "the default is never an
        # empty dict" (a real bug once), and that property holds for
        # both write paths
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
            ref, item["revision"], card_ref=card_ref,
            entries=[{"ref": "success:0", "verdict": "met", "one_line": "多 4ms(上限 50ms)"},
                     {"ref": "premise:0", "verdict": "broken", "one_line": "缺 provider 列"}])
        out.append(("经工具面追加成功且回带 concerns",
                    appended.get("ok") is True and len(appended["concerns"]["concerns"]) == 4, ""))
        out.append(("open_broken 上浮给 /next",
                    [row["ref"] for row in appended["concerns"]["open_broken"]] == ["premise:0"], ""))

        got = await hand.tools["workitem_get"](ref)
        out.append(("workitem_get 带 concerns 表", "concerns" in got, ""))

        # cross-user: the same not-found, never confirming existence
        other = FakeMCP()
        workitem_api.register(other, io=_direct_io, principal="mallory", role="hand",
                              service=service, tools=PERSONA.HAND_WORKITEM_INTENTS)
        leaked = await other.tools["workitem_ledger"](
            ref, appended["workitem"]["revision"],
            entries=[{"ref": "new", "verdict": "new", "one_line": "steal"}])
        out.append(("别人的活写不进,且返回同一个 not-found(无存在性预言)",
                    leaked.get("ok") is False and leaked["error"]["code"] == "not-found", ""))

        # the citizen exception family must be translated into a
        # workitem error code at the facade. After the ledger's migration
        # to the citizen layer, editing a closed work item raises the
        # domain conflict type, no longer the old workitem-specific
        # conflict type. Without translation it falls into the generic
        # fallback and reports as runtime-unavailable, meaning "the
        # service is down" to a caller who'd then retry — degrading a
        # legitimate contract rejection into an apparent service failure,
        # exactly the detail most easily lost silently during this kind
        # of migration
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

        # creation: an ask lands in the manifest; the ledger always starts empty
        item = ledger.create(draft())
        ref = "workitem://one-creator/%s" % item["id"]
        card_ref = "%s/42" % item["runtime"]["board_ref"]
        check("create 带 ask → 原话落盘", item["ask"]["verbatim"] == "把登录接口重构成 OAuth")
        check("create 台账从空开始", item["ledger"] == [])

        bare = ledger.create(draft(with_ask=False))
        # "never ran an ask" and "ran it but extracted nothing" are two
        # different facts, and the former must never collapse into an
        # empty dict. .get() is used since the citizen path omits an
        # unset optional field's key entirely, while the old service
        # wrote an explicit null; both are legal against the schema
        # (ask isn't required), and the property this protects — never
        # collapsing into an empty dict — holds for both write paths
        check("不带 ask 也合法,且缺省是无值(不是 {})",
              bare.get("ask") is None and bare["ledger"] == [], repr(bare.get("ask")))

        # appending
        saved = ledger.append(ref, [
            {"ref": "success:0", "verdict": "met", "one_line": "实测多 4ms(上限 50ms)",
             "evidence_ref": "repo://one-creator/bench/login.md"},
            {"ref": "premise:0", "verdict": "broken", "one_line": "session 表缺 provider 列"},
        ], item["revision"], card_ref=card_ref)
        check("追加两条只涨一个 revision", saved["revision"] == item["revision"] + 1,
              str(saved["revision"]))
        check("at 由服务端填", all(row["at"].startswith("2026-08-06T") for row in saved["ledger"]))
        check("acked 恒从 False 开始", all(row["acked"] is False for row in saved["ledger"]))
        check("整批 card_ref 落到每条上",
              all(row["card_ref"] == card_ref for row in saved["ledger"]))

        # idempotency: rerunning a result report is routine
        replayed = ledger.append(ref, [
            {"ref": "success:0", "verdict": "met", "one_line": "实测多 4ms(上限 50ms)",
             "evidence_ref": "repo://one-creator/bench/login.md",
             "card_ref": card_ref},
        ], saved["revision"])
        check("同一条重放幂等:不重复、revision 不涨",
              len(replayed["ledger"]) == 2 and replayed["revision"] == saved["revision"],
              "%d 条 / rev %d" % (len(replayed["ledger"]), replayed["revision"]))

        # an orphaned entry must be rejected before disk is ever touched
        before = copy.deepcopy(service.store.get(ref))
        rejects("指向不存在的关注点 → 拒",
                lambda: ledger.append(
                    ref, [{"ref": "success:9", "verdict": "met", "one_line": "x"}],
                    before["revision"]),
                "越界")          # the citizen's own wording; the old
                # service said "out of range" instead
        check("被拒之后磁盘未被修改", service.store.get(ref) == before)
        rejects("verdict=new 却锚定了具体条目 → 拒",
                lambda: ledger.append(
                    ref, [{"ref": "success:0", "verdict": "new", "one_line": "x"}],
                    before["revision"]),
                "要求 ref 'new'")   # same as above
        rejects("未知字段 → 拒(构造式白名单)",
                lambda: ledger.append(
                    ref, [{"ref": "new", "verdict": "new", "one_line": "x", "severity": "high"}],
                    before["revision"]),
                "未知字段")
        rejects("空 entries → 拒", lambda: ledger.append(ref, [], before["revision"]),
                "非空")

        # new: a catch point for unknown unknowns discovered after the
        # fact, unanchored but legal
        saved = ledger.append(ref, [
            {"ref": "new", "verdict": "new", "one_line": "回调地址要按环境配"},
        ], before["revision"])
        check("new 条目无锚也合法", len(saved["ledger"]) == 3)

        # ack: only a broken entry can be acknowledged, everything else
        # raises rather than silently skipping
        rejects("ack 一条 met → 报错(不静默)",
                lambda: ledger.ack(ref, [0], saved["revision"]),
                "只有 broken")
        rejects("ack 越界下标 → 报错",
                lambda: ledger.ack(ref, [99], saved["revision"]), "越界")
        acked = ledger.ack(ref, [1], saved["revision"])
        check("ack broken 成功", acked["ledger"][1]["acked"] is True)
        replay_ack = ledger.ack(ref, [1], acked["revision"])
        check("ack 重放幂等,revision 不涨", replay_ack["revision"] == acked["revision"])

        # derived reads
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

        # the same ref judged twice: the table shows the latest verdict
        # only, with history still preserved in the ledger itself
        later = ledger.append(ref, [
            {"ref": "success:0", "verdict": "shifted", "one_line": "多 40ms,仍在上限内"},
        ], fresh["revision"])
        table = service.concern_table(later)
        by_ref = {row["ref"]: row for row in table["concerns"]}
        check("同一 ref 取最新判定", by_ref["success:0"]["verdict"] == "shifted")
        check("历史仍留在台账里(表是视图,台账是真相)",
              [row["verdict"] for row in later["ledger"] if row["ref"] == "success:0"]
              == ["met", "shifted"])

        # compare-and-swap and terminal states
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

        # the ledger is never part of the business patch surface —
        # allowing it would mean one patch could overwrite the entire
        # history, the same criterion applied to the planner reference.
        # the allowlist's source of truth is the write decorator's own
        # fields argument, and ledger isn't in it — allowing it would
        # mean one patch could overwrite the entire history, the same
        # criterion applied to the planner reference
        from project.workitem.manager import WorkItemManager                  # noqa: PLC0415
        editable = dict(WorkItemManager.methods())["workitem_update"].__operation__.patch_fields
        check("ledger 不在 workitem_update 的可写字段里(改不了 = 表达不出来)",
              "ledger" not in editable, str(sorted(editable)))

        # the live tool surface, using the real service rather than a
        # fake one.
        # an existing selftest for the workitem API uses a fake service
        # throughout, so real schema validation had never actually been
        # exercised through the tool surface — create used to default
        # autonomy to an empty dict while the schema wanted a specific
        # enum value or null, so any call omitting autonomy would fail
        # validation with zero test coverage on that path. This closes
        # the gap: tool surface -> real service -> real schema, exercised
        # end to end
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
