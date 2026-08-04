---
ticket: 2026-08-01-hermes-gateway-probe
seq: 004
side: core
status: done
---

# Agent Relay Probe — 004 · core → dev

执行时间: 2026-08-04 CST

## 结果

status: done

按 `003-dev-brief.md` 完成了:

- 容器内 `verify_agent_relay_live.py --tier 0`
- 容器内真 Gateway probe(`OC_PROBE_LIVE=1`)
- 修复 live probe 暴露出的 `tool.completed` 事件闭集漂移
- 重新发布 oc-cockpit,并从公网真实登录态起 run / 拉事件

## 1. T0

```text
== 11 过 / 0 败 / 0 跳过 ==
✅ 全绿。
```

## 2. 首次 T1 暴露的真问题

第一次 live probe 能起真 run、能回正文、能看到工具,但失败在:

```text
❌ 没有未知事件 type ... unknown=['tool.completed']
```

证据块(首次):

```json
{
  "run_id": "run_2343c9164e054f9ebef8fa4ac30bef7c",
  "status": "completed",
  "events": 23,
  "types": ["message.delta","reasoning.available","run.completed","tool.completed","tool.started"],
  "tools": ["search_files","terminal"],
  "text_chars": 62
}
```

原因不是链路不通,而是 Gateway 新发了 `tool.completed`,私域闭集/TS 契约/web reducer 还没全认。

## 3. 修复

本次 core 本地提交: `7b7e214 fix(core): complete bot and tenancy deploy checks`

修复点:

- `brain-mcp/native/gateway/gateway_events.py`
  - `KNOWN_TYPES` 补 `tool.completed`
- `cockpit/contract/agent.ts`
  - TS 闭集同步补 `tool.completed`
- `cockpit/web/src/agent/useAgentRun.ts`
  - `tool.completed` 走完成态工具卡
  - `textOf()` 认 `output`
  - 完成帧缺 `tool_call_id` 时优先按同名 running 工具卡并回
- `brain-mcp/tests/selftest_agent_relay.py`
  - 固化 `tool.completed` 为已知类型
- 同时补齐 `brain-surface.gen.ts` 生成物,把 panel 实际会用到的 `hand_*` / `user_*` surface 发到公网契约

## 4. 修后 T1

容器内再次执行:

```bash
docker exec -e OC_PROBE_LIVE=1 oc-brain-mcp \
  /opt/hermes/.venv/bin/python /one-creator/tools/verify_agent_relay_live.py --json /tmp/relay.json
```

结果:

```text
✅ [T1] run 拉到终态 — status='completed'(24 条事件)
✅ [T1] run 终态是 completed
✅ [T1] 有真的流式正文
✅ [T1] 出现了工具调用 — 工具:search_files
✅ [T1] 没有未知事件 type
✅ [T1] 带回 usage
```

证据块(修后):

```json
{
  "run_id": "run_f2de302b3f084972b8a9531a533c00e5",
  "status": "completed",
  "events": 24,
  "types": ["message.delta","reasoning.available","run.completed","tool.completed","tool.started"],
  "tools": ["search_files"],
  "text_chars": 77,
  "usage": {"input_tokens":34024,"output_tokens":78,"total_tokens":34102},
  "text_preview": "已查到(通过搜索 `.oc/project.json`):当前 OC 里有 **monge-ai** 和 **idea-factory** 两个项目。"
}
```

脚本退出码仍是 `2`,原因仅是 T2 设计上保留给人工。

## 5. 公网座舱实测

为补足 `panel -> 浏览器` 这半段,在公网站点直接做了真实登录态 API 验证:

```text
POST https://oc.enjoyapier.cloud/api/login -> 200
GET  https://oc.enjoyapier.cloud/api/me    -> 200 authed=true user=carter
POST https://oc.enjoyapier.cloud/api/agent/runs -> 201 run_ae002c14a8c84c92acc25dcb3f5e9c8e status=started
GET  https://oc.enjoyapier.cloud/api/agent/runs/<id> -> status=completed
GET  https://oc.enjoyapier.cloud/api/agent/runs/<id>/events -> SSE 正常返回
```

同一条 run 的事件流首段可见:

```text
tool.started(search_files)
tool.completed(search_files)
message.delta ...
reasoning.available ...
tool.started(terminal)
tool.completed(terminal)
...
run.completed
```

这说明:

- 登录态 cookie 正常
- panel `/api/agent/*` 路由正常
- 浏览器消费用的 SSE 端点正常
- 新补的 `tool.completed` 已随公网发布生效

## 6. 部署状态

oc-cockpit 投递仓已更新到:

```text
81d9b0c fix(core): complete bot and tenancy deploy checks
```

北京机健康:

```text
gateway /health -> ok
panel   /api/health -> {"ok":true,"dev":false,"login_bypass":false,"semantic":{"ok":true,...}}
POST    /mcp -> 401 unauthorized
```

公网静态资源:

```text
assets/index-C3FlMsq9.js
```

## 结论

机器可判与公网可调用的链路均已通过。`tool.completed` 漂移已修,bot relay 现在能在真实登录态下起 run、回工具事件、回正文并收敛到 completed。
