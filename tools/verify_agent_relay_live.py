#!/usr/bin/env python3
"""Agent 中继(`docs/design/agent-relay.md`)的**核心机验收器**。

链路:浏览器 ←SSE← panel ←MCP← brain-mcp ←HTTP `/v1`← Hermes Gateway ← 真 Hermes。
其中 Gateway 只在 `hermes-net` 内网可达,**Windows 开发机物理够不到** ——
所以凡要真 Gateway 的验收都只能在核心机 `oc-brain-mcp` 容器里跑。

## 为什么要有这个脚本

`docs/handoff/2026-08-01-hermes-gateway-probe/` 连发两单要"登录座舱发一句话然后回报",
两单都没回。要六步人工动作(开浏览器 → 登录 → 打字 → 盯流式 → 翻两个容器日志 →
手工打码 → 写报告)、且结果不可复核的单子,发第三份措辞更急的也还是不会回。
这里把**能被机器判的部分**全自动化,只把真正需要人的留给人 —— 与
`tools/verify_goal_layer.py` 同一体例。

## 三档

| 档 | 内容 | 依赖 |
|----|------|------|
| T0 | 契约静态回归 —— 把核心机 2026-08-03 实测到的**真实帧形状**钉成永久回归 | 无(任何机器) |
| T1 | 真 Gateway:可达 / 鉴权 / 起一次**强制调工具**的 run / 事件分类 | 容器内 env + hermes-net |
| T2 | 只有人能判的 —— panel→浏览器那一跳(登录态 SSE) | 人 |

## ★ 三条设计纪律

**① 缺依赖 = SKIP,不是 PASS。** 退出码把"全过"和"跳过一半"分开
(0 全过 / 1 有失败 / 2 无失败但有跳过)。否则"绿了"是假的。

**② 不可达就明说不可达,绝不降级成假答。** 这是 `agent-relay.md` §0 的硬要求,
也是 002-dev-brief 特别点名的:"如果它悄悄回了一个像模像样的答案,
那是比报错严重得多的问题"。故本脚本任何一层失败都**不出总结性成功文案**。

**③ 打码是默认,不是选项。** key 只出长度;URL 去掉 userinfo 只留 scheme://host:port;
**工具只出名字,不出入参与结果**(那里最可能带私域路径);正文有长度上限。

## 为什么 T1 要强制调工具

`2026-08-03-agent-relay-deploy/002-core-report.md` §A4 已证 run 能跑到 `run.completed`
并流回正文,但那次问的话太简单(回了句"收到"),**零工具调用**。
"有没有工具卡"正是用来排除「在某处被短路、并没真到 Hermes」的那一条,故补在这里。

用法(核心机):
    docker exec -e OC_PROBE_LIVE=1 oc-brain-mcp \\
        python3 /app/tools/verify_agent_relay_live.py --json /tmp/relay.json

    # 本机/CI 只跑静态档(无网络、无 token 消耗):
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
import _paths  # noqa: F401,E402  (把 brain-mcp 子目录全挂上 sys.path)

import gateway_client as GC  # noqa: E402
import gateway_events as GE  # noqa: E402
from gateway_errors import (  # noqa: E402
    GatewayError, GatewayNotConfigured, GatewayUnauthorized, GatewayUnreachable,
)

# 默认问句:**必须真的调一次工具**才能答对,否则这一条就白验了。
# 刻意选只读的问法 —— 验收器不该在核心机上产生副作用。
DEFAULT_MESSAGE = (
    "请真的调用一次工具去查(不要凭记忆或推测回答):当前 OC 里有哪些项目?"
    "查到后用一句话列出项目名即可,不要做任何写操作。"
)

# run 跑完的等待上限。超了就是超了,报 timeout,不假装成功。
DEFAULT_DEADLINE_SEC = 180

TERMINAL = {"completed", "failed", "cancelled", "expired"}
# 正文可能出现在这几个键 —— 核心机 2026-08-03 实测:delta / text / output。
TEXT_KEYS = ("delta", "text", "output", "content")

results = []


def record(tier, name, ok, detail="", skipped=False):
    results.append({"tier": tier, "name": name, "ok": bool(ok),
                    "skipped": bool(skipped), "detail": str(detail)})
    mark = "⏭" if skipped else ("✅" if ok else "❌")
    print("%s [T%d] %s%s" % (mark, tier, name, (" — " + detail) if detail else ""))
    return ok


# ── 打码工具 ─────────────────────────────────────────────────────────────────

def safe_url():
    """只留 scheme://host:port —— 去掉 URL 里可能夹带的 userinfo。"""
    try:
        parts = urllib.parse.urlsplit(GC.base_url())
    except GatewayNotConfigured:
        return None
    port = ":%d" % parts.port if parts.port else ""
    return "%s://%s%s" % (parts.scheme, parts.hostname or "?", port)


def text_of(event):
    """从一条事件里取正文。取不到返回空串 —— **不猜**。"""
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return ""
    for key in TEXT_KEYS:
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def tool_name_of(event):
    """只取工具**名**。入参/结果一律不取 —— 那里最可能带私域路径。"""
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return None
    for key in ("name", "tool", "tool_name"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()[:64]
    return None


# ── T0:契约静态回归(无依赖)──────────────────────────────────────────────────
#
# 把核心机 002-core-report §A4 贴回来的**那三帧原文**钉死。
# 它当时是一次性观测,现在变成永久回归:上游改帧形状 → 这里立刻红。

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
    # ① 起 run 的响应形状:核心机实测 {"run_id": ..., "status": "started"}。
    #    生产 `agent_run_start` 走的就是 shape_run —— 若上游把键改成 `id`,
    #    这里会安静地得到 run_id=None,整条链路断在一个没人看得见的地方。
    shaped = GE.shape_run({"run_id": "run_58a5d272f254", "status": "started"})
    record(0, "start_run 响应能取出 run_id(核心机实测形状)",
           shaped["run_id"] == "run_58a5d272f254",
           "run_id=%r status=%r" % (shaped["run_id"], shaped["status"]))
    # `started` 曾不在 RUN_STATUS 闭集里 → 每次起 run 都被判成 unknown。
    # 不致命(不会误判终态),但闭集少一个**已观测到**的值等于闭集在说谎。
    record(0, "起 run 的 status='started' 在闭集内(不被判成 unknown)",
           shaped["status"] == "started", "status=%r" % shaped["status"])

    # ② SSE 帧 → 事件封套。核心机实测的是 `data: {...}` 帧,不是 JSON envelope。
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

    # ③ 这三个 type 必须在闭集里,否则会被标 unknown —— 那是"座舱变瞎"的信号。
    unknown = [e["type"] for e in events if e.get("unknown")]
    record(0, "实测 type 已在 KNOWN_TYPES 闭集内(不被标 unknown)", not unknown,
           "unknown=%s" % unknown if unknown else "")

    # ④ `: stream closed` 是 SSE 注释行,不得被当成事件。
    record(0, "SSE 注释行不被当成事件", all(t for t in types))

    # ⑤ 四种失败必须可区分(设计文档 §6)。糊成一个是这条链路最贵的错。
    codes = {GatewayNotConfigured.code, GatewayUnauthorized.code,
             GatewayUnreachable.code, GatewayError.code}
    record(0, "错误码四分档互不相同", len(codes) == 4, "%s" % sorted(codes))

    # ⑥ 座舱刻意不放行 `always`(跨会话持久放宽一台有 shell 的 agent)。
    record(0, "审批闭集不含 always", "always" not in GC.APPROVAL_CHOICES,
           "%s" % sorted(GC.APPROVAL_CHOICES))


# ── T1:真 Gateway ────────────────────────────────────────────────────────────

def tier1(message, deadline_sec):
    if os.environ.get("OC_PROBE_LIVE") != "1":
        record(1, "真 Gateway 验收", False,
               "未设 OC_PROBE_LIVE=1 —— 本档会起一次真 run(消耗 token),故要求显式开启",
               skipped=True)
        return None

    # L0 配置
    if not GC.configured():
        record(1, "OC_HERMES_GATEWAY_URL 已配置", False,
               "未配置 —— 后台运行时压根没接入(gateway-not-configured)")
        return None
    url = safe_url()
    record(1, "OC_HERMES_GATEWAY_URL 已配置", True, url or "?")

    key = os.environ.get("OC_HERMES_GATEWAY_KEY") or os.environ.get("API_SERVER_KEY") or ""
    # ★ 只报长度,绝不贴值。key 空 → /v1/* 全 401(compose 默认就是空)。
    record(1, "Gateway key 非空", bool(key.strip()),
           "len=%d" % len(key.strip()) if key.strip() else "EMPTY —— /v1/* 会全 401")

    # L1 可达(/health 无鉴权,先分清"网络不通"与"key 不对")
    try:
        request = urllib.request.Request(GC.base_url() + "/health", method="GET")
        with urllib.request.urlopen(request, timeout=10) as response:
            code = response.status
        record(1, "/health 可达(证明网络通,与鉴权无关)", code == 200, "HTTP %d" % code)
    except Exception as error:  # noqa: BLE001
        record(1, "/health 可达(证明网络通,与鉴权无关)", False,
               "够不到:%s —— gateway-unreachable" % type(error).__name__)
        return None

    # L2+L3 起一次强制调工具的 run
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
        # ★ 这里为空 = 上游改了 run id 的键名。生产会安静地断在这一处。
        record(1, "上游 run id 键名未变", False,
               "shape_run 取不出 run_id;原始响应的键=%s" % sorted(raw.keys())
               if isinstance(raw, dict) else "响应不是 object")
        return None

    # L4 拉到终态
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

    # L5 分类
    body = "".join(text_of(e) for e in events if e["type"] in
                   ("message.delta", "token.delta"))
    if not body:  # 有些帧只在 output/text 里给全文
        body = "".join(text_of(e) for e in events if e["type"] in
                       ("run.completed", "done"))
    record(1, "有真的流式正文(不是空答)", bool(body.strip()),
           "%d 字" % len(body))

    tool_events = [e for e in events if e["type"].startswith("tool.")]
    tool_names = sorted({n for n in (tool_name_of(e) for e in tool_events) if n})
    # ★ 这一条就是 002-dev-brief 要的那条 —— 排除「被短路、没真到 Hermes」。
    record(1, "出现了工具调用(证明真到了 Hermes 的工具面)", bool(tool_events),
           "工具:%s" % (", ".join(tool_names) if tool_names
                        else "有 %d 条 tool.* 事件但取不到名字" % len(tool_events))
           if tool_events else "零 tool.* 事件 —— 要么模型没调工具,要么链路被短路")

    unknown = sorted({e["type"] for e in events if e.get("unknown")})
    # 未知 type 不算失败(上游可以加事件),但必须**看得见** —— 静默变瞎才是问题。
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
        "text_preview": body.strip()[:280],   # ★ 有上限;贴之前请自己过一眼
    }


# ── T2:只有人能判的 ──────────────────────────────────────────────────────────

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
        # 贴进 handoff 的证据块。刻意只放已打码的字段。
        print("\n---- 证据(可直接贴进 handoff)----")
        print(json.dumps(evidence, ensure_ascii=False, indent=2))
        print("---- 证据结束 ----")

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump({"results": results, "evidence": evidence},
                      handle, ensure_ascii=False, indent=2)
        print("\nJSON → %s" % args.json_out)

    # ★ 纪律①:跳过不等于通过。三种退出码分开。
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
