#!/usr/bin/env python3
"""Format and state machine for human-in-the-loop (HITL) pending items --
`domains/execution/pending.py`.

**Why this gets its own file:** before this rework, this system had two
fatal properties, and this test pins down that neither comes back:

1. The format lived in a **runner-private module**
   (`team/materialize/client/runner/hitl.py`) with zero implementation on
   the cockpit side -- breaking the invariant of "one source of truth,
   two trigger points (hand / cockpit)."
2. The `pending -> resolved` state transition **had no code behind it at
   all** -- it only existed as prose in the `/next` prompt: "after
   answering successfully, write an hitl.resolved summary via
   kanban_comment." **A state machine written into a prompt can be
   skipped; one written into code cannot.**

The shape is deliberately copied from ACP (a founder decision to lean on
an industry standard instead of inventing a new one). This test also
guards that copying itself: `OPTION_KINDS` must be **exactly** ACP's
four values -- one more or one fewer and it fails.

Purely offline: never connects to the brain, never starts a CLI, never
touches hermes-home.
Run:  PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_pending.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import pending as P  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _comment(cid, body, at):
    return {"id": cid, "body": body, "created_at": at}


def main():
    # -- 1. the fact of copying ACP itself must be guarded --
    check("OPTION_KINDS 恰好是 ACP 的四个",
          P.OPTION_KINDS == ("allow_once", "allow_always", "reject_once", "reject_always"),
          str(P.OPTION_KINDS))
    check("kind 只有 permission / input 两类(ACP 没有独立 clarify RPC)",
          P.KINDS == ("permission", "input"), str(P.KINDS))

    # -- 2. format and policy are kept separate --
    req = P.build_request(request_id="r1", card="t_a", board="b1", kind="permission",
                          question="装依赖?", source="acp",
                          options=[{"optionId": "allow_always", "name": "永久", "kind": "allow_always"},
                                   {"optionId": "allow_once", "name": "这次", "kind": "allow_once"}],
                          resume={"gateway_run_id": "g1", "request_id": "ap1"})
    kinds = [o["kind"] for o in req["options"]]
    check("策略层滤掉 allow_always(格式仍认它)", "allow_always" not in kinds, kinds)
    check("allow_always 仍在格式白名单里", "allow_always" in P.OPTION_KINDS)
    check("allow_always 拒绝翻译成 Gateway choice(不悄悄降级成 once)",
          P.to_gateway_choice("allow_always") is None)
    check("allow_once → once · reject_* → deny",
          P.to_gateway_choice("allow_once") == "once"
          and P.to_gateway_choice("reject_once") == "deny"
          and P.to_gateway_choice("reject_always") == "deny")

    empty = P.build_request(request_id="r2", card="t_a", board="b1", kind="permission",
                            question="?")
    check("permission 不给 options → 用默认闭集", len(empty["options"]) == 3,
          [o["optionId"] for o in empty["options"]])
    text_req = P.build_request(request_id="r3", card="t_a", board="b1", question="哪个方案?")
    check("input 类不带 options", text_req["kind"] == "input" and text_req["options"] == [])
    check("resume 原样存,本层不解释", req["resume"]["gateway_run_id"] == "g1")

    # -- 3. state machine: pending = a REQUEST exists with no RESOLVED sharing its id --
    comments = [
        _comment(1, "普通评论,无 marker", "2026-08-06T01:00:00Z"),
        _comment(2, P.request_body(req), "2026-08-06T02:00:00Z"),
        _comment(3, P.request_body(text_req), "2026-08-06T03:00:00Z"),
    ]
    pending, resolved = P.parse(comments)
    check("两条请求都 pending", [p["request_id"] for p in pending] == ["r1", "r3"],
          [p["request_id"] for p in pending])
    check("按 asked_at 排序(最早的先)", pending[0]["asked_at"] == "2026-08-06T02:00:00Z")

    comments.append(_comment(4, P.resolved_body({"request_id": "r1", "option_id": "allow_once"}),
                             "2026-08-06T04:00:00Z"))
    pending, resolved = P.parse(comments)
    check("答过的从 pending 里消失", [p["request_id"] for p in pending] == ["r3"],
          [p["request_id"] for p in pending])
    check("resolved 集合可读", resolved == {"r1"}, resolved)

    comments.append(_comment(5, P.request_body(req), "2026-08-06T05:00:00Z"))
    pending, _ = P.parse(comments)
    check("答过之后重发同一个 request_id 不会复活",
          [p["request_id"] for p in pending] == ["r3"], [p["request_id"] for p in pending])

    dup = [_comment(1, P.request_body(text_req), "2026-08-06T01:00:00Z"),
           _comment(2, P.request_body(text_req), "2026-08-06T09:00:00Z")]
    pend_dup, _ = P.parse(dup)
    check("重复投影只算一条,取最早的时间戳",
          len(pend_dup) == 1 and pend_dup[0]["asked_at"] == "2026-08-06T01:00:00Z",
          pend_dup)

    broken = [_comment(1, P.MARKER_REQUEST + "\n(没有 json 围栏)", "2026-08-06T01:00:00Z"),
              _comment(2, P.MARKER_REQUEST + "\n```json\n{\"no\":\"id\"}\n```", "2026-08-06T02:00:00Z")]
    check("形状不对的一律当不存在(不半截渲染)", P.parse(broken)[0] == [], P.parse(broken)[0])

    # -- 4. response validation: never guess --
    check("permission 不给 option_id → 拒", P.validate_answer(req) is not None)
    check("permission 给了不在闭集里的 option → 拒",
          P.validate_answer(req, option_id="allow_always") is not None,
          "被策略滤掉的选项不能被答上去")
    check("permission 给合法 option → 过", P.validate_answer(req, option_id="allow_once") is None)
    check("input 不给 text → 拒", P.validate_answer(text_req) is not None)
    check("input 给了 text → 过", P.validate_answer(text_req, text="用方案 B") is None)
    check("pick_option 取不到就是 None(不兜底)",
          P.pick_option(req, "nope") is None and P.pick_option(req, "allow_once") is not None)

    # -- 5. recovery layer: adapter registry + staleness filtering (two
    #    pure functions in work_api) --
    # `work_api` imports fastmcp's Context at module top level (used only
    # for type annotations). This test needs to stay **purely offline**
    # (must run on a bare host too), so that import is stubbed out -- the
    # stub covers the missing-dependency issue only, not the logic under
    # test.
    import asyncio
    import types
    if "mcp" not in sys.modules:
        stub = types.ModuleType("mcp")
        server = types.ModuleType("mcp.server")
        fastmcp = types.ModuleType("mcp.server.fastmcp")
        fastmcp.Context = object
        fastmcp.FastMCP = object
        server.fastmcp = fastmcp
        stub.server = server
        sys.modules.update({"mcp": stub, "mcp.server": server, "mcp.server.fastmcp": fastmcp})
    if "hermes_cli" not in sys.modules:
        import contextlib
        import pathlib
        hermes = types.ModuleType("hermes_cli")
        kanban_db = types.ModuleType("hermes_cli.kanban_db")
        kanban_db.Path = pathlib.Path
        kanban_db.connect_closing = lambda *a, **k: contextlib.nullcontext(None)
        kanban_db.get_current_board = lambda: "selftest"
        hermes.kanban_db = kanban_db
        sys.modules.update({"hermes_cli": hermes, "hermes_cli.kanban_db": kanban_db})
    import work_api as W
    import gateway_client as GC
    import mutation_contract as MUTATION

    check("resume 适配器按 source 注册(加执行体 = 加一行,不动 work_respond)",
          "acp" in W.RESUME_ADAPTERS, sorted(W.RESUME_ADAPTERS))

    async def _probe(src):
        return await W._resume(None, {"source": src}, None, None)

    cold = asyncio.run(_probe("newthing-not-registered"))
    check("未注册的 source → 冷恢复(不报错、不静默漏掉分支)",
          cold["ok"] is True and cold["attempted"] is False
          and "cold-resume" in cold["reason"], cold)
    hand = asyncio.run(_probe("hand"))
    check("人驱动的手也走冷恢复(答复经卡上下文送达)", hand["ok"] is True, hand)

    seen = []

    async def _io(fn, *args, **kwargs):
        if fn is GC.get_run:
            return {"status": "awaiting_approval"}
        if fn is GC.respond_approval:
            seen.append(MUTATION.current_approval())
            return {"ok": True}
        raise AssertionError(fn)

    acp = asyncio.run(W._resume(
        _io,
        {"source": "acp", "kind": "permission", "request_id": "ap_1",
         "resume": {"gateway_run_id": "run_1"}},
        {"kind": "allow_once"},
        None))
    # At runtime, the source of truth for pending items is
    # Gateway/Kanban, not a domain-mutation draft; this is why the native
    # run/request refs are deliberately kept here rather than migrated to
    # records://approval:*.
    check("work_respond ACP 热恢复调 Gateway 时带 mutation approval context",
          acp["ok"] is True
          and seen
          and seen[0].get("approval_ref") == "run_1/ap_1"
          and seen[0].get("approval_choice") == "once"
          and seen[0].get("approval_source") == "work-respond:acp"
          and MUTATION.current_approval() == {},
          {"resume": acp, "seen": seen, "after": MUTATION.current_approval()})

    check("run 换了 → 陈旧,不诈尸", W.is_stale_request({"run_id": 7}, 9) is True)
    check("run 相同 → 有效", W.is_stale_request({"run_id": 7}, 7) is False)
    check("run_id 类型不一致也按值比(int/str)", W.is_stale_request({"run_id": "7"}, 7) is False)
    check("任一为 None → 不判陈旧(宁可多显示,不静默吞掉真在等人的)",
          W.is_stale_request({"run_id": None}, 9) is False
          and W.is_stale_request({"run_id": 7}, None) is False)

    bad = results.count(False)
    print(f"\nselftest_pending: {results.count(True)} 过 · {bad} 败")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
