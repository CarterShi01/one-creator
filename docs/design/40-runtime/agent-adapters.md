---
doc: design
title: "Agent 种类目录与接入"
status: current
summary: "MCP 接入目录与 Autopilot 引擎是两份不同合同；连接成功和真实执行分别验收，普通 Agent 由人告诉它去领取任务。"
canon_ref: runtime
last_reconciled: "2026-11-12"
---

# Agent 种类目录与接入

术语：[Hand](../glossary.md#hand)、[Adapter](../glossary.md#adapter)、
[Role](../glossary.md#role)、[Wake Level](../glossary.md#wake-level)、
[principal](../glossary.md#principal)、[authority](../glossary.md#authority)。

## 1. 三种目录不能互推

| 合同 | 当前内容 | 不证明什么 |
|---|---|---|
| `hands/adapters/agents.json` | Pi、Codex、Claude Code、Copilot 的 id、别名、harness 与宿主能力 | 已安装、已登录、模型可用或任务执行通过 |
| `hands/adapters/entrypoints.py` | 领取任务所用的 Role 与 Tool 引用 | 不含任何唤醒方式；Agent 由人告诉它去领取 |
| `autopilot/oc_autopilot/engine/omnigent.py` | 本地引擎可驱动的 harness 映射 | 不等于 Distribution 已为每一种宿主实现原生 MCP 登记 |

Autopilot 的映射包含 Claude、Codex、Cursor、OpenCode、Qwen、Kimi、Kiro、Goose、
Antigravity、Pi、Copilot。它向本机 Omnigent 查询 ready harness；多数使用用户自己安装并登录的
供应商 CLI，Copilot 使用单独启用的 SDK。目录中出现某名字不能替代相应供应商的可用性和授权。

## 2. MCP 连接

Agent 主动运行 `oc enroll --agent ...`。接入调用实例授权、保存可吊销的独立凭据、
登记宿主入口，再验证 MCP `initialize` 和 `tools/list`。Claude/Codex 原生登记完成可以返回
`ready`；需要外部手工登记的宿主返回 `partial` / `transport-verified`，不会把代理连通冒充宿主接好。

运行时入口为实例的 `/mcp`。独立 Architecture 的入口和凭据另行选择，不是 Agent 的业务写入口。
Hand 接入不复制业务正文，也不把浏览器账户会话转换成无限权限令牌。

Windows Hand 的 `distribution/cli/oc.ps1` 是 WSL Client 的门面：要求 WSL 内有 bash、curl、
python3，凭据和 MCP 进程保留在 WSL，再登记 Windows 宿主桥。这与无须 WSL 的
Windows 原生 OC 桌面/本机实例是两条独立链路。

## 3. 唤醒与执行

接入是一个 MCP 地址加一次浏览器同意，之后 Agent 由人告诉它去领取任务。
`resident` 专用于声明机器的 Autopilot，是唯一自己领取任务的一方；其余 Agent 均为 `human`。
OC 不提供定时查看、会话钩子、厂商消息或事件订阅这类让 Agent 自我唤醒的途径。

接入后调用一次 `work/claim/register-agent` 登记种类；人让它领任务时调用 `next-task`。
Autopilot 能启动、停止和继续本机会话；OC App 服务进程不具备供应商会话控制面。

## 4. 证据入口

- `hands/adapters/catalog.py:1`：种类目录；`hands/adapters/entrypoints.py:1`：领取任务的 Tool 引用。
- `distribution/client/enrollment.py:1`：接入阶段、收据和 partial 语义。
- `distribution/cli/oc.ps1:1`：Windows/WSL 桥接。
- `autopilot/oc_autopilot/engine/omnigent.py:1`：本机 harness 和会话 API。
- `distribution/tests/selftest_agent_adapters.py:1`、
  `distribution/tests/selftest_agent_enrollment.py:1`：离线合同测试，不是供应商实机覆盖表。
