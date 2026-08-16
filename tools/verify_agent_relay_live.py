#!/usr/bin/env python3
"""Core-machine acceptance runner for the agent relay (docs/design/3-surfaces/surfaces.md).

The chain: browser <-SSE- panel <-MCP- brain-mcp <-HTTP /v1- Hermes Gateway <- the
real Hermes. The Gateway is reachable only inside `hermes-net`, so anything needing
a real Gateway can only run inside the core machine's container.

It exists because the alternative was a six-step manual procedure (open a browser,
log in, type, watch the stream, read two containers' logs, redact by hand, write a
report) whose result nobody could re-check, and which therefore never got done.
Everything a machine can decide is automated; only what needs a person is left to
one.

Three tiers:

  T0  contract static regression: pins the real observed frame shapes as a
      permanent regression                                            no deps
  T1  real Gateway: reachability, auth, one run forced to call a tool, event
      classification                                   container env + hermes-net
  T2  only a person can decide: the panel-to-browser hop          a person

Three design disciplines:

  1. A missing dependency is SKIP, not PASS (0 all pass / 1 any failure / 2 no
     failures but skips). Otherwise "green" is a lie.
  2. Unreachable is reported as unreachable, never degraded into a plausible
     answer. A quietly plausible answer is a far worse problem than an error, so no
     layer's failure produces summary success text.
  3. Redaction is the default, not an option: keys report length only, URLs keep
     scheme://host:port with userinfo stripped, tools report names but never
     arguments or results (most likely to carry private paths), and body text has a
     length cap.

T1 forces a tool call because a run that merely completes and streams text back
proves the transport but not that it reached Hermes; a tool card is what rules out
being short-circuited in between.

Usage (core machine):
    docker exec -e OC_PROBE_LIVE=1 oc-brain-mcp \
        python3 /app/tools/verify_agent_relay_live.py --json /tmp/relay.json

    # static tier only, no network and no token spend:
    python3 tools/verify_agent_relay_live.py --tier 0
"""
import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BRAIN = os.path.join(ROOT, "brain-mcp")
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402  mounts every brain-mcp subdirectory onto sys.path

import gateway_client as GC  # noqa: E402
import gateway_events as GE  # noqa: E402
from gateway_errors import (  # noqa: E402
    GatewayError, GatewayNotConfigured, GatewayUnauthorized, GatewayUnreachable,
)

# The default question must require a real tool call to answer, or this item
# verifies nothing. Deliberately read-only: an acceptance runner must not have side
# effects on the core machine.
DEFAULT_MESSAGE = (
    "请真的调用一次工具去查(不要凭记忆或推测回答):当前 OC 里有哪些项目?"
    "查到后用一句话列出项目名即可,不要做任何写操作。"
)

# Upper bound on waiting for a run. Over is over: report timeout, never fake success.
DEFAULT_DEADLINE_SEC = 180

TERMINAL = {"completed", "failed", "cancelled", "expired"}
# The body may appear under any of these keys, as observed: delta / text / output.
TEXT_KEYS = ("delta", "text", "output", "content")

results = []


def record(tier, name, ok, detail="", skipped=False):
    results.append({"tier": tier, "name": name, "ok": bool(ok),
                    "skipped": bool(skipped), "detail": str(detail)})
    mark = "⏭" if skipped else ("✅" if ok else "❌")
    print("%s [T%d] %s%s" % (mark, tier, name, (" — " + detail) if detail else ""))
    return ok


# ── Redaction helpers ───────────────────────────────────────────────────────

def safe_url():
    """Keep scheme://host:port only, stripping any userinfo the URL may carry."""
    try:
        parts = urllib.parse.urlsplit(GC.base_url())
    except GatewayNotConfigured:
        return None
    port = ":%d" % parts.port if parts.port else ""
    return "%s://%s%s" % (parts.scheme, parts.hostname or "?", port)


def text_of(event):
    """Extract the body from one event; empty string when there is none. Never guesses."""
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return ""
    for key in TEXT_KEYS:
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def tool_name_of(event):
    """Tool names only. Never arguments or results — those most likely carry private paths."""
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return None
    for key in ("name", "tool", "tool_name"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()[:64]
    return None


# ── T0: contract static regression (no dependencies) ────────────────────────
#
# Pins the exact observed frames. What was a one-off observation becomes a
# permanent regression: an upstream frame-shape change goes red here immediately.

CORE_OBSERVED_SSE = (
    'data: {"event": "message.delta", "run_id": "run_probe", '
    '"timestamp": 1785728935.0757089, "delta": "\\u6536\\u5230"}\n'
    "\n"
    'data: {"event": "reasoning.available", "run_id": "run_probe", '
    '"timestamp": 1785728935.2425764, "text": "\\u6536\\u5230"}\n'
    "\n"
    'data: {"event": "run.completed", "run_id": "run_probe", '
    '"timestamp": 1785728935.2523408, "output": "\\u6536\\u5230", '
    '"usage": {"input_tokens": 16318, "output_tokens": 2, "total_tokens": 16320}}\n'
    "\n"
    ": stream closed\n"
)


def tier0():
    # The run-start response shape, as observed: {"run_id": ..., "status": "started"}.
    #    Production goes through the same shaping, so an upstream rename to `id`
    #    would silently yield run_id=None and break the chain where nobody looks.
    shaped = GE.shape_run({"run_id": "run_58a5d272f254", "status": "started"})
    record(0, "start_run 响应能取出 run_id(核心机实测形状)",
           shaped["run_id"] == "run_58a5d272f254",
           "run_id=%r status=%r" % (shaped["run_id"], shaped["status"]))
    # `started` must be in the RUN_STATUS closed set. A closed set missing an
    # already-observed value is a closed set that lies, even when the consequence
    # is not fatal.
    record(0, "起 run 的 status='started' 在闭集内(不被判成 unknown)",
           shaped["status"] == "started", "status=%r" % shaped["status"])

    # SSE frame → event envelope: the observed frames are `data: {...}`, not a JSON envelope.
    parsed = GC._events_from_sse(CORE_OBSERVED_SSE, run_id="run_probe")
    shaped_obs = GE.shape_observe(parsed)
    events = shaped_obs["events"]
    record(0, "三帧 SSE 全部解析出来(无一被丢弃)", len(events) == 3,
           "得到 %d 条" % len(events))

    types = [e["type"] for e in events]
    record(0, "事件 type 与核心机实测一致",
           types == ["message.delta", "reasoning.available", "run.completed"],
           "%s" % types)

    record(0, "终态被识别为 completed", shaped_obs["status"] == "completed",
           "status=%r" % shaped_obs["status"])
    record(0, "终帧带 terminal=True", bool(events[-1]["terminal"]) if events else False)

    record(0, "正文可从 delta/text/output 三处取到",
           [text_of(e) for e in events] == ["收到", "收到", "收到"],
           "%r" % [text_of(e) for e in events])

    # These three types must be in the closed set, or they are marked unknown — the
    # signal that the cockpit has gone blind.
    unknown = [e["type"] for e in events if e.get("unknown")]
    record(0, "实测 type 已在 KNOWN_TYPES 闭集内(不被标 unknown)", not unknown,
           "unknown=%s" % unknown if unknown else "")

    # `: stream closed` is an SSE comment line and must not be treated as an event.
    record(0, "SSE 注释行不被当成事件", all(t for t in types))

    # The four failure kinds must stay distinguishable; blurring them into one is
    # the most expensive mistake on this chain.
    codes = {GatewayNotConfigured.code, GatewayUnauthorized.code,
             GatewayUnreachable.code, GatewayError.code}
    record(0, "错误码四分档互不相同", len(codes) == 4, "%s" % sorted(codes))

    # The cockpit deliberately does not allow `always`: a cross-session permanent
    # relaxation of an agent that has shell access.
    record(0, "审批闭集不含 always", "always" not in GC.APPROVAL_CHOICES,
           "%s" % sorted(GC.APPROVAL_CHOICES))


# ── T1: the real Gateway ────────────────────────────────────────────────────

def tier1(message, deadline_sec):
    if os.environ.get("OC_PROBE_LIVE") != "1":
        record(1, "真 Gateway 验收", False,
               "未设 OC_PROBE_LIVE=1 —— 本档会起一次真 run(消耗 token),故要求显式开启",
               skipped=True)
        return None

    # L0 configuration
    if not GC.configured():
        record(1, "OC_HERMES_GATEWAY_URL 已配置", False,
               "未配置 —— 后台运行时压根没接入(gateway-not-configured)")
        return None
    url = safe_url()
    record(1, "OC_HERMES_GATEWAY_URL 已配置", True, url or "?")

    key = os.environ.get("OC_HERMES_GATEWAY_KEY") or os.environ.get("API_SERVER_KEY") or ""
    # Length only, never the value. An empty key makes every /v1/* return 401.
    record(1, "Gateway key 非空", bool(key.strip()),
           "len=%d" % len(key.strip()) if key.strip() else "EMPTY —— /v1/* 会全 401")

    # L1 reachability: /health needs no auth, separating "network down" from "wrong key"
    try:
        request = urllib.request.Request(GC.base_url() + "/health", method="GET")
        with urllib.request.urlopen(request, timeout=10) as response:
            code = response.status
        record(1, "/health 可达(证明网络通,与鉴权无关)", code == 200, "HTTP %d" % code)
    except Exception as error:  # noqa: BLE001
        record(1, "/health 可达(证明网络通,与鉴权无关)", False,
               "够不到:%s —— gateway-unreachable" % type(error).__name__)
        return None

    # L2+L3 start one run that is forced to call a tool
    print("\n   ↳ 起 run(强制调工具),最长等 %ds …\n" % deadline_sec)
    try:
        raw = GC.start_run(message, source="oc-relay-verifier")
    except GatewayUnauthorized as error:
        record(1, "start_run 成功", False, "鉴权被拒(gateway-unauthorized):%s" % error)
        return None
    except GatewayError as error:
        record(1, "start_run 成功", False, "%s:%s" % (error.code, error))
        return None

    run = GE.shape_run(raw)
    run_id = run.get("run_id")
    if not record(1, "start_run 拿到 run_id", bool(run_id), "run_id=%s" % run_id):
        # Empty here means upstream renamed the run id key; production breaks
        # silently at exactly this point.
        record(1, "上游 run id 键名未变", False,
               "shape_run 取不出 run_id;原始响应的键=%s" % sorted(raw.keys())
               if isinstance(raw, dict) else "响应不是 object")
        return None

    # L4 poll to a terminal state
    seen, events, deadline = set(), [], time.time() + deadline_sec
    status, gateway_error = None, None
    while time.time() < deadline:
        try:
            observed = GE.shape_observe(GC.observe_run(run_id))
        except GatewayError as error:
            gateway_error = error
            break
        fresh = [e for e in observed["events"] if e["seq"] not in seen]
        for event in fresh:
            seen.add(event["seq"])
        events.extend(fresh)
        status = observed.get("status") or status
        if status in TERMINAL or any(e.get("terminal") for e in fresh):
            break
        if not fresh:
            time.sleep(1.0)

    if gateway_error is not None:
        record(1, "run 拉到终态", False,
               "observe 中断(%s):%s" % (gateway_error.code, gateway_error))
        return {"run_id": run_id, "events": len(events)}

    record(1, "run 拉到终态", status in TERMINAL,
           "status=%r(%d 条事件)" % (status, len(events)))
    record(1, "run 终态是 completed(不是 failed/cancelled)", status == "completed",
           "status=%r" % status)

    # L5 classification
    body = "".join(text_of(e) for e in events if e["type"] in
                   ("message.delta", "token.delta"))
    if not body:  # some frames carry the full text only under output/text
        body = "".join(text_of(e) for e in events if e["type"] in
                       ("run.completed", "done"))
    record(1, "有真的流式正文(不是空答)", bool(body.strip()),
           "%d 字" % len(body))

    tool_events = [e for e in events if e["type"].startswith("tool.")]
    tool_names = sorted({n for n in (tool_name_of(e) for e in tool_events) if n})
    # This is the item that rules out being short-circuited before Hermes.
    record(1, "出现了工具调用(证明真到了 Hermes 的工具面)", bool(tool_events),
           "工具:%s" % (", ".join(tool_names) if tool_names
                        else "有 %d 条 tool.* 事件但取不到名字" % len(tool_events))
           if tool_events else "零 tool.* 事件 —— 要么模型没调工具,要么链路被短路")

    unknown = sorted({e["type"] for e in events if e.get("unknown")})
    # An unknown type is not a failure (upstream may add events) but must stay
    # visible: going blind silently is the problem.
    record(1, "没有未知事件 type(有则说明上游加了帧,座舱会漏显示)",
           not unknown, "unknown=%s" % unknown if unknown else "")

    usage = {}
    for event in events:
        payload = event.get("payload")
        if isinstance(payload, dict) and isinstance(payload.get("usage"), dict):
            usage = payload["usage"]
    record(1, "带回 usage(可作为真 Hermes 而非桩的旁证)", bool(usage),
           "input=%s output=%s" % (usage.get("input_tokens"), usage.get("output_tokens"))
           if usage else "")

    return {
        "run_id": run_id, "status": status, "events": len(events),
        "types": sorted({e["type"] for e in events}),
        "tools": tool_names, "text_chars": len(body), "usage": usage,
        "text_preview": body.strip()[:280],   # capped; read it before pasting anywhere
    }


# ── T2: only a person can decide ────────────────────────────────────────────

def tier2():
    record(2, "panel→浏览器那一跳(登录座舱,行动面发一句,看到流式与工具卡)",
           False, "需要人:e2e 走的是 mock brain,证不了真链路", skipped=True)
    record(2, "Gateway 故障时 UI 明说失败(不静默、不假答)",
           False, "需要人:停掉 gateway 或改错 URL,看 UI 是否明确报错", skipped=True)


def main():
    parser = argparse.ArgumentParser(description="Agent 中继核心机验收器")
    parser.add_argument("--tier", type=int, choices=(0, 1, 2),
                        help="只跑某一档(默认全跑)")
    parser.add_argument("--json", dest="json_out", help="把结果写成 JSON(可贴进 handoff)")
    parser.add_argument("--message", default=os.environ.get("OC_PROBE_MESSAGE", DEFAULT_MESSAGE),
                        help="T1 用的问句(默认强制调一次只读工具)")
    parser.add_argument("--deadline", type=int, default=DEFAULT_DEADLINE_SEC,
                        help="T1 等 run 跑完的秒数上限(默认 %d)" % DEFAULT_DEADLINE_SEC)
    args = parser.parse_args()

    tiers = (args.tier,) if args.tier is not None else (0, 1, 2)
    evidence = None
    if 0 in tiers:
        print("== T0 契约静态回归(无依赖)==")
        tier0()
    if 1 in tiers:
        print("\n== T1 真 Gateway ==")
        evidence = tier1(args.message, args.deadline)
    if 2 in tiers:
        print("\n== T2 只有人能判的 ==")
        tier2()

    failed = [r for r in results if not r["ok"] and not r["skipped"]]
    skipped = [r for r in results if r["skipped"]]
    passed = [r for r in results if r["ok"]]

    print("\n== %d 过 / %d 败 / %d 跳过 ==" % (len(passed), len(failed), len(skipped)))
    if evidence:
        # the evidence block for a handoff; deliberately only redacted fields
        print("\n---- 证据(可直接贴进 handoff)----")
        print(json.dumps(evidence, ensure_ascii=False, indent=2))
        print("---- 证据结束 ----")

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump({"results": results, "evidence": evidence},
                      handle, ensure_ascii=False, indent=2)
        print("\nJSON → %s" % args.json_out)

    # Discipline 1: a skip is not a pass. Three distinct exit codes.
    if failed:
        print("\n❌ 有失败项 —— 中继**未**验收通过。别据此拆本地编排器。")
        return 1
    if skipped:
        print("\n⏭ 无失败,但有跳过项 —— 尚未全绿,不构成完整验收。")
        return 2
    print("\n✅ 全绿。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
