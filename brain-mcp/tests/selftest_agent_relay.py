#!/usr/bin/env python3
"""selftest_agent_relay: pure-function tests for the gateway relay, plus
a fake gateway gate — vendor-free.

The real gateway machine can't be reached from here — it only lives on
a private internal network, physically unreachable from a dev machine.
So this test's stance is: the contract is deterministic even when
reachability isn't — everything not depending on a real gateway must be
covered without exception:

  1. URL construction and escaping — a run id flows into a path, and
     loosening this even slightly opens a path-injection surface;
  2. closed sets — the choice value never includes always, since the
     cockpit deliberately never grants it; mode is either steer or
     queue; run status is a closed set;
  3. error tiering — unconfigured, unauthorized, unreachable, and not-
     found must be four genuinely distinct codes; collapsing them
     together is the most expensive mistake this chain can make;
  4. event envelopes — a malformed event is dropped, an unknown type is
     marked rather than dropped, and payload size stays capped and
     visible;
  5. no redirect following — a 3xx response could send the bearer token
     to a different host entirely.

The parts that exercise a real gateway live elsewhere, run from the
core machine instead. The core machine already delivered working proof
at the MCP layer once, documented in a handoff report.

Run:  python3 brain-mcp/tests/selftest_agent_relay.py

"""
import json
import os
import re
import sys
import urllib.error
import asyncio

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402

import gateway_client as GC  # noqa: E402
import gateway_events as GE  # noqa: E402
import agent_api as AGENT_API  # noqa: E402
import mutation_contract as MUTATION  # noqa: E402
import persona as P  # noqa: E402
from gateway_errors import (  # noqa: E402
    GatewayInvalid, GatewayNotConfigured, GatewayNotFound,
    GatewayUnauthorized, GatewayUnreachable,
)

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def raises(exc, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except exc:
        return True
    except Exception:
        return False
    return False


# 1. unconfigured
os.environ.pop("OC_HERMES_GATEWAY_URL", None)
check("未配 URL → configured() 假", not GC.configured())
check("未配 URL → base_url 抛 GatewayNotConfigured", raises(GatewayNotConfigured, GC.base_url))
check("未配 URL → start_run 也抛 NotConfigured(不静默变成别的错)",
      raises(GatewayNotConfigured, GC.start_run, "hi"))

os.environ["OC_HERMES_GATEWAY_URL"] = "file:///etc/passwd"
check("非 http(s) scheme 被拒(防配置事故把 file:// 交给 urlopen)",
      raises(GatewayNotConfigured, GC.base_url))
os.environ["OC_HERMES_GATEWAY_URL"] = "http://hermes-agent:8643/"
check("尾斜杠被规范化", GC.base_url() == "http://hermes-agent:8643")

_captured = []


class _FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return b'{"run_id":"run_1","status":"started"}'


class _CaptureOpener:
    def open(self, request, timeout=None):
        _captured.append({
            "method": request.get_method(),
            "url": request.full_url,
            "body": json.loads((request.data or b"{}").decode("utf-8")),
            "timeout": timeout,
        })
        return _FakeResponse()


_real_opener = GC.urllib.request.build_opener
try:
    GC.urllib.request.build_opener = lambda *_a, **_k: _CaptureOpener()
    GC.start_run("hi", session_id="s1")
    GC.cancel_run("run_1")
    check("start_run 对上游发送 input 字段,不发送旧 message 字段",
          _captured[0]["body"].get("input") == "hi" and "message" not in _captured[0]["body"],
          str(_captured[0]["body"]))
    check("cancel_run 走上游 /stop 路径",
          _captured[1]["method"] == "POST" and _captured[1]["url"].endswith("/v1/runs/run_1/stop"),
          _captured[1]["url"])
finally:
    GC.urllib.request.build_opener = _real_opener

# 2. id shape gate
BAD = ["", "  ", "../x", "a/b", "a?b", "a#b", "a b", "x" * 129, None, "%2e%2e"]
check("run_id 拒绝空/穿越/查询串/超长",
      all(raises(GatewayInvalid, GC.check_id, v) for v in BAD),
      str([v for v in BAD if not raises(GatewayInvalid, GC.check_id, v)]))
check("run_id 接受正常形状",
      all(GC.check_id(v) == v for v in ["run_123", "run-1.2:3", "A9_x"]))

# 3. closed sets
check("approval choice 闭集恰好 once/session/deny", GC.APPROVAL_CHOICES == {"once", "session", "deny"})
# a security assertion, not a tidiness one: an always choice writes a
# permanent, cross-session allowlist entry, permanently loosening
# restrictions on a shell-capable agent from a single click. The
# cockpit deliberately never grants it
check("`always` 被拒(它是上游合法值,但座舱不放行 —— 同理不做 YOLO)",
      "always" not in GC.APPROVAL_CHOICES)
check("message mode 闭集恰好 steer/queue", GC.MESSAGE_MODES == {"steer", "queue"})

# closed-set validation must happen before the request is ever sent,
# otherwise an illegal value would reach the backend anyway
os.environ["OC_HERMES_GATEWAY_URL"] = "http://127.0.0.1:1"   # guaranteed unreachable
check("choice=always 在发请求前就被拒(不是等 gateway 报错)",
      raises(GatewayInvalid, GC.respond_approval, "run_1", "ap_1", "always"))
check("mode 非法在发请求前就被拒",
      raises(GatewayInvalid, GC.queue_message, "run_1", "hi", "yolo"))
check("空 message 在发请求前就被拒", raises(GatewayInvalid, GC.start_run, "   "))
check("空 clarify response 在发请求前就被拒",
      raises(GatewayInvalid, GC.respond_clarify, "run_1", "c_1", "  "))

sse = """
data: {"event":"message.delta","run_id":"run_1","timestamp":1.0,"delta":"收"}

data: {"event":"reasoning.available","run_id":"run_1","timestamp":2.0,"text":"收到"}

data: {"event":"run.completed","run_id":"run_1","timestamp":3.0,"output":"收到"}

: stream closed
"""
parsed = GC._events_from_sse(sse, run_id="run_1")
check("真实 Gateway SSE 被转成 events envelope",
      [e["type"] for e in parsed["events"]] == [
          "message.delta", "reasoning.available", "run.completed"],
      str(parsed))
check("SSE token 正文留在 payload.delta", parsed["events"][0]["payload"].get("delta") == "收")
check("SSE completed → status=completed 且 terminal", parsed["status"] == "completed"
      and parsed["events"][-1].get("terminal") is True)

# 4. unreachable
check("连不上 → GatewayUnreachable(不是泛 Exception)",
      raises(GatewayUnreachable, GC.get_run, "run_1"))

# 5. error tiering, stubbing HTTP status codes with a fake opener
class _FakeHTTPError(urllib.error.HTTPError):
    def __init__(self, code):
        super().__init__("http://x/v1", code, "err", {}, None)

    def read(self, *_a):
        return b'{"detail":"secret-ish"}'


def _stub(code):
    class _Opener:
        def open(self, *_a, **_k):
            raise _FakeHTTPError(code)
    return lambda *_a, **_k: _Opener()


_real_opener = GC.urllib.request.build_opener
try:
    GC.urllib.request.build_opener = _stub(401)
    check("401 → GatewayUnauthorized(明说 key 多半为空)",
          raises(GatewayUnauthorized, GC.get_run, "run_1"))
    GC.urllib.request.build_opener = _stub(403)
    check("403 → 同样归 Unauthorized", raises(GatewayUnauthorized, GC.get_run, "run_1"))
    GC.urllib.request.build_opener = _stub(404)
    check("404 → GatewayNotFound(run 不存在/过期,与鉴权失败要分开)",
          raises(GatewayNotFound, GC.get_run, "run_1"))
    GC.urllib.request.build_opener = _stub(500)
    check("500 → Unreachable", raises(GatewayUnreachable, GC.get_run, "run_1"))
    # a response body may carry a private path or a credential
    # fragment — none of it may ever appear in an error string
    try:
        GC.get_run("run_1")
        leaked = True
    except Exception as caught:  # noqa: BLE001
        leaked = "secret-ish" in str(caught)
    check("错误串不回显 gateway 响应体(它可能带私域路径/凭证)", not leaked)
finally:
    GC.urllib.request.build_opener = _real_opener

# never follows redirects: a 3xx response would send the bearer token
# to whichever host its Location header points at
check("重定向处理器返回 None(= 不跟随)",
      GC._NoRedirect().redirect_request(None, None, 302, "", {}, "") is None)

# 6. event envelopes
check("坏事件(无 type)被丢弃", GE.shape_event({"seq": 1}) is None)
check("坏事件(无 seq)被丢弃", GE.shape_event({"type": "token.delta"}) is None)
check("坏事件(seq 是 bool)被丢弃", GE.shape_event({"type": "x", "seq": True}) is None)
check("非 dict 被丢弃", GE.shape_event("nope") is None)

known = GE.shape_event({"type": "token.delta", "seq": 3, "run_id": "r1",
                        "payload": {"text": "hi"}, "terminal": False})
check("已知 type 不标 unknown", known is not None and "unknown" not in known)
check("payload 原样透传(正文就是用户要看的东西,不在这里裁)",
      known["payload"] == {"text": "hi"})
completed_tool = GE.shape_event({"type": "tool.completed", "seq": 31,
                                 "payload": {"name": "search_files"}})
check("部署 Gateway 的 tool.completed 不标 unknown(核心机 2026-08-04 实测)",
      completed_tool is not None and "unknown" not in completed_tool)
unknown = GE.shape_event({"type": "brand.new", "seq": 4})
check("未知 type **标记而非丢弃**(上游加事件时座舱不该静默变瞎)",
      unknown is not None and unknown.get("unknown") is True)

big = GE.shape_event({"type": "tool.done", "seq": 5, "payload": {"out": "x" * 200000}})
check("超大 payload 被封顶,且截断**看得见**",
      big["payload"].get("_truncated") is True and "_bytes" in big["payload"])

obs = GE.shape_observe({"events": [{"type": "token.delta", "seq": 1}, "garbage",
                                   {"type": "done", "seq": 2, "terminal": True}],
                        "cursor": "c-42", "status": "completed"})
check("shape_observe 过滤坏事件、保留好事件", [e["seq"] for e in obs["events"]] == [1, 2])
check("cursor 原样透传(上游不透明句柄,座舱不解析不构造)", obs["cursor"] == "c-42")
check("status 走闭集", obs["status"] == "completed")
check("认不出的 status → unknown(不猜、不填 running)", GE.run_status("weird") == "unknown")
check("空 status → 不编造", GE.shape_observe({"events": []})["status"] is None)

flood = GE.shape_observe({"events": [{"type": "token.delta", "seq": i} for i in range(GE.MAX_EVENTS + 50)]})
check("单次 observe 条数封顶且标 truncated",
      len(flood["events"]) == GE.MAX_EVENTS and flood["truncated"] is True)

run = GE.shape_run({"run_id": "r1", "status": "awaiting_approval",
                    "pending_approval_id": "ap1", "active_controls": ["stop", "approve"]})
check("shape_run 出重连元数据",
      run["status"] == "awaiting_approval" and run["pending_approval_id"] == "ap1")
check("shape_run 是构造式白名单(未 pick 的字段出不去)",
      "secret" not in GE.shape_run({"run_id": "r", "secret": "x"}))

# 7. surface ownership
AGENT = set(P.AGENT_INTENTS)
# an older assertion required these tools to be disjoint from the
# panel surface, back when the subject was an LLM running inside the
# panel. Once that LLM was removed, that same assertion started
# blocking the actual panel process that genuinely needs these tools —
# so the direction reversed: they must all be present instead
check("★ agent 面全在 panel 面(少一件,panel→brain 那一跳就静默哑掉)",
      AGENT <= set(P.PANEL_SURFACE), str(sorted(AGENT - set(P.PANEL_SURFACE))))
check("agent 面全进手面(`/brain` 与 cockpit Action bot 共用中继)",
      AGENT <= set(P.HAND_SURFACE),
      str(sorted(AGENT & set(P.HAND_SURFACE))))
check("agent 面全在座舱面", AGENT <= set(P.COCKPIT_SURFACE))
check("agent 面恰好 7 个工具", len(AGENT) == 7, str(sorted(AGENT)))

# ── 7b. approval resolution → mutation audit context ───────────────────────
class _FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def decorate(fn):
            self.tools[fn.__name__] = fn
            return fn
        return decorate


async def _approval_context_probe():
    seen = []

    async def _io(fn, *args, **kwargs):
        if fn is GC.respond_approval:
            seen.append(MUTATION.current_approval())
        return {"ok": True}

    mcp = _FakeMCP()
    old = P.is_orchestrator
    P.is_orchestrator = lambda: True
    try:
        AGENT_API.register(mcp, io=_io, tools={"agent_run_approve"})
        out = await mcp.tools["agent_run_approve"]("run_1", "ap_1", "once")
    finally:
        P.is_orchestrator = old
    return out, seen, MUTATION.current_approval()


# a run's own approval truth source at runtime is the gateway's
# pending-approval state; this deliberately keeps the native run and
# approval refs rather than migrating them onto a records-based scheme
_approval_out, _approval_seen, _approval_after = asyncio.run(_approval_context_probe())
check("agent_run_approve 调 Gateway 时带 mutation approval context",
      _approval_out == {"ok": True}
      and _approval_seen
      and _approval_seen[0].get("approval_ref") == "run_1/ap_1"
      and _approval_seen[0].get("approval_choice") == "once"
      and _approval_seen[0].get("approval_source") == "agent-run"
      and _approval_after == {},
      {"out": _approval_out, "seen": _approval_seen, "after": _approval_after})

# 8. cross-language closed-set alignment — only became possible to
# guard after the repos merged
#
# this section exists for a bug that genuinely cost real time: a commit
# added seven event names, observed against a real deployed gateway,
# into the known-types set here, without syncing the TypeScript side's
# own event-type list, and without adding a case to the web frontend's
# own reducer. The consequence was a failure chain that looked entirely
# green: brain-mcp recognized the events and never flagged them as
# unknown, the panel passed them through unchanged, the frontend's own
# switch statement fell into its default branch and dropped the body
# entirely, and the counter specifically built to expose "the cockpit
# has gone blind" stayed at zero the whole time, since nothing had ever
# marked these as unknown. Net effect: the backend genuinely finished
# the work, and the browser's own answer area stayed empty.
#
# aligning the two declared lists alone isn't enough — the actual data
# loss happens at the consumer, the reducer's switch statement. So the
# third check here verifies that every type in the closed set has
# someone actually handling it — that's the check that would have
# caught this bug. Before the repos merged, the two vocabularies lived
# in two separate repos, and this gate was physically impossible to
# build at all
ROOT = os.path.dirname(BRAIN)
_CONTRACT = os.path.join(ROOT, "cockpit", "contract", "agent.ts")
_REDUCER = os.path.join(ROOT, "cockpit", "web", "src", "agent", "useAgentRun.ts")


def _strip_comments(text):
    # line comments are stripped first — the comment text itself
    # contains paired ASCII quotes, and without stripping them, they'd
    # be mistaken for closed-set members
    return re.sub(r"//[^\n]*", "", text)


def _ts_const(path, name):
    src = _strip_comments(open(path, encoding="utf-8").read())
    start = src.index("export const %s" % name)
    return set(re.findall(r'"([^"]+)"', src[start:src.index("] as const;", start)]))


def _ts_cases(path):
    src = _strip_comments(open(path, encoding="utf-8").read())
    return set(re.findall(r'case\s+"([^"]+)"\s*:', src))


# a type deliberately excluded from the closed set must have its
# reason written down individually — making "not handled" a signed
# decision, never a switch statement that simply forgot a case and let
# the default branch quietly absorb it
_INTENTIONALLY_UNHANDLED = {
    "title.updated": "座舱不显示 run 标题",
    "usage.updated": "用量不进这条对话面(成本观测归阶段 3,见 docs/TODO.md)",
    "usage.final": "同上",
}

if not os.path.isdir(os.path.join(ROOT, "cockpit")):
    # a missing dependency is skipped and reported explicitly, never
    # counted as passing — the same discipline used elsewhere
    print("⏭ 跨语言闭集对齐:本 checkout 没有 cockpit/,跳过(不计入通过)")
else:
    _ts_types = _ts_const(_CONTRACT, "AGENT_EVENT_TYPES")
    _missing_ts = GE.KNOWN_TYPES - _ts_types
    check("事件闭集:私域 KNOWN_TYPES ⊆ TS AGENT_EVENT_TYPES",
          not _missing_ts, "TS 侧缺:%s" % sorted(_missing_ts) if _missing_ts else "")
    _extra_ts = _ts_types - GE.KNOWN_TYPES
    check("事件闭集:TS 不得自造私域不认的 type(契约真相源在私域)",
          not _extra_ts, "TS 侧多出:%s" % sorted(_extra_ts) if _extra_ts else "")

    _cases = _ts_cases(_REDUCER)
    _unhandled = {t for t in _ts_types if t not in _cases} - set(_INTENTIONALLY_UNHANDLED)
    check("★ 闭集里每个 type 都有消费方(reducer 有 case,否则正文被 default 静默丢掉)",
          not _unhandled, "无人接:%s" % sorted(_unhandled) if _unhandled else "")
    _stale = set(_INTENTIONALLY_UNHANDLED) & _cases
    check("豁免名单不留陈项(已经接上的就该从名单里删掉)",
          not _stale, "已接上却仍在豁免名单:%s" % sorted(_stale) if _stale else "")

    _ts_status = _ts_const(_CONTRACT, "AGENT_RUN_STATUS")
    _missing_status = GE.RUN_STATUS - _ts_status
    check("状态闭集:私域 RUN_STATUS ⊆ TS AGENT_RUN_STATUS",
          not _missing_status, "TS 侧缺:%s" % sorted(_missing_status) if _missing_status else "")
    check("TS 侧保留 unknown 档(认不出要能说'认不出',不是猜一个)",
          "unknown" in _ts_status)

_ok, _n = sum(results), len(results)
print(f"\n== {_ok}/{_n} checks passed ==")
if _ok != _n:
    sys.exit(1)
print("✅ Gateway 中继:id 闸 · 闭集(无 always/无 YOLO)· 错误四分档 · 事件封套 · 面归属 · 跨语言闭集对齐。")
