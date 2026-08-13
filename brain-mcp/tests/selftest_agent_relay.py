#!/usr/bin/env python3
"""selftest_agent_relay — Gateway 中继的纯函数 + 假 gateway 门(vendor-free)。

Gateway 那台机**这里够不到**(8643 只在 hermes-net 内网,开发机物理不可达)。
所以本测的立场是:**契约是确定的,可达性不是** —— 凡是不依赖真 gateway 的部分,
一条都不许漏测:

  1. **URL 构造与转义** —— run_id 进路径,松一格就是路径注入面;
  2. **控制边界** —— approval choice 是安全 token、`mode ∈ steer|queue`、run status 闭集;
  3. **错误分档** —— 没配 / 401 / 不可达 / 404 必须是**四种不同的 code**,
     糊成一个是这条链路最贵的错;
  4. **事件封套** —— 坏事件丢弃、未知 type 标记而非丢弃、payload 封顶可见;
  5. **不跟随重定向** —— 3xx 会把 Bearer 送去别的 host。

跑真 gateway 的部分不在这里,那要核心机 —— 用 `tools/verify_agent_relay_live.py`
(T1 档)。核心机已于 2026-08-03 交付过一次 MCP 层跑通证据,见
`docs/handoff/2026-08-03-agent-relay-deploy/002-core-report.md` §A4+§B3。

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
sys.path.insert(0, os.path.dirname(BRAIN))
import _paths  # noqa: F401,E402

import gateway_client as GC  # noqa: E402
import gateway_events as GE  # noqa: E402
import agent_api as AGENT_API  # noqa: E402
import action_session as ACTION_SESSION  # noqa: E402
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


# ── 1. 未配置 ────────────────────────────────────────────────────────────────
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
_real_ensure_pump = GC._ensure_pump
try:
    GC.urllib.request.build_opener = lambda *_a, **_k: _CaptureOpener()
    GC._ensure_pump = lambda _run_id: None
    GC.start_run("hi", session_id="s1")
    GC.cancel_run("run_1")
    GC._append_event("run_1", {
        "event": "approval.request", "approval_id": "ap_1",
        "choices": ["once", "session", "always", "deny"],
    })
    GC.respond_approval("run_1", "ap_1", "always")
    GC.respond_clarify("run_1", "clarify_1", "其他：紫色")
    check("start_run 对上游发送 input 字段,不发送旧 message 字段",
          _captured[0]["body"].get("input") == "hi"
          and "message" not in _captured[0]["body"]
          and "toolsets" not in _captured[0]["body"],
          str(_captured[0]["body"]))
    check("cancel_run 走上游 /stop 路径",
          _captured[1]["method"] == "POST" and _captured[1]["url"].endswith("/v1/runs/run_1/stop"),
          _captured[1]["url"])
    check("approval choice=always 保真交给持有 pending 的 Gateway",
          _captured[2]["body"] == {"choice": "always"}
          and _captured[2]["url"].endswith("/v1/runs/run_1/approval"),
          str(_captured[2]))
    check("clarify response 走 run + clarify ownership 路径",
          _captured[3]["body"] == {"response": "其他：紫色"}
          and _captured[3]["url"].endswith(
              "/v1/runs/run_1/clarifications/clarify_1/respond"),
          str(_captured[3]))
finally:
    GC.urllib.request.build_opener = _real_opener
    GC._ensure_pump = _real_ensure_pump

# ── 2. id 形状闸 ─────────────────────────────────────────────────────────────
BAD = ["", "  ", "../x", "a/b", "a?b", "a#b", "a b", "x" * 129, None, "%2e%2e"]
check("run_id 拒绝空/穿越/查询串/超长",
      all(raises(GatewayInvalid, GC.check_id, v) for v in BAD),
      str([v for v in BAD if not raises(GatewayInvalid, GC.check_id, v)]))
check("run_id 接受正常形状",
      all(GC.check_id(v) == v for v in ["run_123", "run-1.2:3", "A9_x"]))

# ── 3. 控制边界 ─────────────────────────────────────────────────────────────
check("approval choice 接受当前 WebUI 的 once/session/always/deny",
      all(GC._APPROVAL_CHOICE.match(value)
          for value in ("once", "session", "always", "deny")))
check("approval choice 拒绝空白/路径/查询串/超长",
      all(not GC._APPROVAL_CHOICE.match(value)
          for value in ("", "../always", "once?x", "x" * 65)))
check("message mode 闭集恰好 steer/queue", GC.MESSAGE_MODES == {"steer", "queue"})
check("审批句柄只接受当前 pending，且同一按钮不可提交两次",
      raises(GatewayInvalid, GC.respond_approval, "run_1", "stale_approval", "once")
      and raises(GatewayInvalid, GC.respond_approval, "run_1", "ap_1", "once"))

# 形状校验必须发生在**发请求之前**(否则等于把注入值送到后台)
os.environ["OC_HERMES_GATEWAY_URL"] = "http://127.0.0.1:1"   # 必然连不上
check("choice 路径注入在发请求前就被拒",
      raises(GatewayInvalid, GC.respond_approval, "run_1", "ap_1", "../always"))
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
approval_sse = """
data: {"event":"approval.request","run_id":"run_a","choices":["once","deny"]}

data: {"event":"approval.responded","run_id":"run_a","choice":"once"}

"""
approval_parsed = GC._events_from_sse(approval_sse, run_id="run_a")
check("真实 approval.request/responded 被规范成稳定事件名",
      [e["type"] for e in approval_parsed["events"]]
      == ["approval.requested", "approval.resolved"])
check("Gateway 不给 approval_id 时由 journal 生成稳定句柄",
      approval_parsed["events"][0]["payload"]["approval_id"] == "approval_1")

# 一次性 SSE queue 只能有一个消费者：observe 必须读 Brain journal，而不是再发 HTTP。
with GC._JOURNAL_LOCK:
    GC._JOURNALS["run_journal"] = GC._new_journal()
    GC._JOURNALS["run_journal"]["started"] = True
GC._append_event("run_journal", {"event": "message.delta", "delta": "A"})
GC._append_event("run_journal", {"event": "run.completed", "output": "A"})
first = GC.observe_run("run_journal")
second = GC.observe_run("run_journal", first["cursor"])
check("observe 从 journal 返回单调 cursor 与终态",
      first["cursor"] == "2" and first["status"] == "completed"
      and [e["seq"] for e in first["events"]] == [1, 2]
      and [e["event_id"] for e in first["events"]]
      == ["run_journal:1", "run_journal:2"], str(first))
check("同 cursor 重连不重复事件", second["events"] == [] and second["cursor"] == "2")
check("非法 cursor 在发请求前被拒",
      raises(GatewayInvalid, GC.observe_run, "run_journal", "not-an-int"))

# ── 4. 不可达 ────────────────────────────────────────────────────────────────
check("连不上 → GatewayUnreachable(不是泛 Exception)",
      raises(GatewayUnreachable, GC.get_run, "run_1"))

# ── 5. 错误分档(用假 opener 打桩 HTTP 状态码)──────────────────────────────────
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
    # ★ 响应体可能带私域路径/凭证片段 —— 错误串里一个字都不许回显。
    try:
        GC.get_run("run_1")
        leaked = True
    except Exception as caught:  # noqa: BLE001
        leaked = "secret-ish" in str(caught)
    check("错误串不回显 gateway 响应体(它可能带私域路径/凭证)", not leaked)
finally:
    GC.urllib.request.build_opener = _real_opener

# 不跟随重定向:3xx 会把 Bearer 送去 Location 指的那台机
check("重定向处理器返回 None(= 不跟随)",
      GC._NoRedirect().redirect_request(None, None, 302, "", {}, "") is None)

# ── 6. 事件封套 ──────────────────────────────────────────────────────────────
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
check("cursor 由 relay 形状层原样透传(座舱不解析不构造)", obs["cursor"] == "c-42")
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

# ── 7. 面归属 ────────────────────────────────────────────────────────────────
AGENT = set(P.AGENT_INTENTS)
# ADR 0088:旧断言是 `AGENT.isdisjoint(PANEL_SURFACE)`(主语=panel 里的 LLM)。
# LLM 删除后那条反而挡住了真正需要它的 panel 进程 —— 于是**方向反过来**:必须全在。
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


# 运行时 run approval 的 truth source 是 Gateway pending approval;
# 这里刻意保留 run/approval 原生 ref,不迁到 records://approval:*。
_approval_out, _approval_seen, _approval_after = asyncio.run(_approval_context_probe())
check("agent_run_approve 调 Gateway 时带 mutation approval context",
      _approval_out == {"ok": True}
      and _approval_seen
      and _approval_seen[0].get("approval_ref") == "run_1/ap_1"
      and _approval_seen[0].get("approval_choice") == "once"
      and _approval_seen[0].get("approval_source") == "agent-run"
      and _approval_after == {},
      {"out": _approval_out, "seen": _approval_seen, "after": _approval_after})


async def _action_session_probe(target="project://one-creator", metadata=None):
    calls = []
    envelope = {"subject": {"ref": target},
                "context": {"subject_ref": target, "schema_version": 1},
                "runtime_policy": {}}

    async def _io(fn, *args, **kwargs):
        calls.append((fn, args, kwargs))
        return {"run_id": "run_context", "status": "running"}

    mcp = _FakeMCP()
    old_orchestrator = P.is_orchestrator
    old_compile = ACTION_SESSION.compile_target
    P.is_orchestrator = lambda: True
    ACTION_SESSION.compile_target = lambda ref: envelope
    try:
        AGENT_API.register(mcp, io=_io, tools={"agent_run_start"},
                   session_compiler=ACTION_SESSION.compile_target)
        out = await mcp.tools["agent_run_start"](
            "inspect", action_target_ref=target, metadata=metadata)
    finally:
        P.is_orchestrator = old_orchestrator
        ACTION_SESSION.compile_target = old_compile
    return out, calls, envelope


_action_out, _action_calls, _action_envelope = asyncio.run(_action_session_probe())
_start_args = _action_calls[0][1] if _action_calls else ()
check("Action target SessionEnvelope 在创建 run 前进入 Gateway metadata",
      _action_out.get("ok") is True and len(_start_args) >= 8
      and _start_args[7].get("session_envelope") == _action_envelope,
      {"out": _action_out, "calls": _action_calls})
_reserved_out, _reserved_calls, _ = asyncio.run(_action_session_probe(
    metadata={"session_envelope": {"forged": True}}))
check("调用方不能覆盖服务端 SessionEnvelope 保留字段",
      _reserved_out.get("error", {}).get("code") == "invalid-action-target"
      and not _reserved_calls, _reserved_out)

# ── 8. 跨语言闭集对齐(合仓后才可能守的那道)────────────────────────────────────
#
# 这一节是为**一个真实付出过代价的 bug** 立的:
# `e1e7aa2` 把部署 Gateway 实测到的 7 个事件名补进了上面的 `KNOWN_TYPES`,
# 却没同步 TS 侧的 `AGENT_EVENT_TYPES`,更没给 web reducer 补 case。后果是一条
# **看上去全绿的失明链**:brain-mcp 认得它们(不打 `unknown`)→ panel 原样透传
# → web 的 switch 落进 `default` 把正文丢掉 → 而专门用来暴露"座舱变瞎"的
# `unknownEvents` 因为没打标记恒为 0。净效果:后台真跑完,浏览器答案区是空的。
#
# ★ 光对齐两个**声明**还不够 —— 真正丢数据的是**消费方**(reducer 的 switch)。
#   所以第 3 条查的是"闭集里每个 type 都得有人接",这才是能捞到那个 bug 的一条。
#   合仓(`1f2ee09`)之前两套词汇在两个仓,这道闸物理上建不起来。
ROOT = os.path.dirname(BRAIN)
_CONTRACT = os.path.join(ROOT, "cockpit", "contract", "agent.ts")
_REDUCER = os.path.join(ROOT, "cockpit", "web", "src", "agent", "runState.ts")


def _strip_comments(text):
    # 先剥 `//` 行注释:注释正文里就有成对的 ASCII 引号,不剥会被当成闭集成员。
    return re.sub(r"//[^\n]*", "", text)


def _ts_const(path, name):
    src = _strip_comments(open(path, encoding="utf-8").read())
    start = src.index("export const %s" % name)
    return set(re.findall(r'"([^"]+)"', src[start:src.index("] as const;", start)]))


def _ts_cases(path):
    src = _strip_comments(open(path, encoding="utf-8").read())
    return set(re.findall(r'case\s+"([^"]+)"\s*:', src))


# 闭集里**故意**不接的 type,必须逐条写明理由 —— 让"不接"是一次署名的决定,
# 而不是 switch 漏写后由 `default` 默默兜掉。
_INTENTIONALLY_UNHANDLED = {}

if not os.path.isdir(os.path.join(ROOT, "cockpit")):
    # 缺依赖 = 跳过并**说出来**,不算通过(纪律同 tools/verify_goal_layer.py)。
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
print("✅ Gateway 中继:id 闸 · approval 安全 token · 错误四分档 · 事件封套 · 面归属 · 跨语言闭集对齐。")
