---
doc: design
title: "Agent 种类目录与接入"
status: current
summary: "Agent 种类目录只记身份；接入目录声明连接档位与唤醒方式；Agent 用 oc enroll 接入 MCP，再按 /api/setup 的 dispatch 段设置唤醒并领取 Task。"
canon_ref: runtime
last_reconciled: "2026-11-10"
---

# Agent 种类目录与接入

术语索引：[Hand](../glossary.md#hand)、[Adapter](../glossary.md#adapter)、
[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、[Role](../glossary.md#role)。

## 1. 边界

- OC 不在用户机器上安装、启动或控制任何 Agent 运行时。Agent 用自己的入口（CLI、IDE、桌面或云端应用）运行，
  经 MCP 主动调用 OC。
- Agent 的会话、对话、终端、文件与用量归 Agent 自己；OC 只保存 Task、租约、进展时间线、问答和结果文档。
- 接入 MCP 不等于能被唤醒。Agent 怎样得知有任务可领，由它自己按 `/api/setup` 的 `dispatch` 段设置，
  并用 `work/claim/register-agent` 告诉 OC。

## 2. Agent 种类目录

`hands/adapters/agents.json`（schema `oc.agent-adapters/2`）只登记 OC 按名字认识的 Agent 种类：
`id`、`name`、`label`、`aliases`、`binary`、兼容的 `harnesses`（Team Hand 接受的种类 id）、`supports`
（如 `mcp`、`skill`、`hook`）和说明。目前有 `pi`、`codex`、`claude-code`（名 `claude`）、`copilot`。

目录不含命令模板、安装步骤或依赖。标准库加载器拒绝有歧义的别名、非法 id 和不是简单可执行名的 `binary`。
只有随部署发布的目录可信；Agent 上报的任何内容都不会变成命令。Client 包携带同一份目录，Team 由它投影
Hand 描述，Cockpit 经 OC App 读取它的公开视图，其中每个种类的接入命令是 `oc enroll --agent <name>`。
`next-task` 用目录里的别名判断 Task 的 `execution.hand` 是否与领取者的种类匹配。

## 3. 接入目录与档位

`hands/adapters/entrypoints.json`（schema `oc.agent-entry-adapters/2`）声明：

| 段 | 内容 |
|---|---|
| `tiers` | 两档：`connected`（Agent 主动调用 OC MCP，OC 不能唤醒它）与 `notified`（OC 能经 Message 通知或触发它，它再经 MCP 读取事实） |
| `wake_levels` | 唤醒方式，强到弱：`events`、`provider`、`channel`、`session`、`heartbeat`、`human` |
| `agent_wake` | 每个 Agent 种类支持的唤醒方式与默认值；`claude`、`codex` 为 `session`/`heartbeat`/`human`，默认 `heartbeat`；`mcp` 为 `heartbeat`/`human`；`pi`、`copilot` 只有 `human` |
| `targets` | 桌面与云端办公 Agent 的接入目标：可用档位、默认档位、MCP 连接方式、通知适配器和唤醒方式 |

一个目标声明了 `notified`，就必须有受支持的通知适配器，反之亦然；加载器会检查这一点。
`agent_wake` 里的 `verified` 标记该信息是否已在真实环境验证；当前均为 `false`。

## 4. `/api/setup`

`/api/setup` 返回 schema `oc.agent-setup/2`，包含：

- `platforms`：各平台的引导命令与 `oc enroll --agent mcp` 命令；Client 发布不可用时为空并给出原因。
- `capability_tiers` 与 `entry_targets`：来自接入目录。
- `agents`：每个 Agent 种类的 `enroll_command` 与唤醒方式。
- `dispatch`：领任务合同（schema `oc.agent-dispatch/1`），即 `work/claim` 的各个 Tool、唤醒方式、
  四个设置步骤、心跳建议（默认 180 分钟，可选 480 / 180 / 30）与费用提示、一键唤醒用的指令。
- `consent`、`authorization`（设备授权路径）与 `limitations`。

心跳每次检查都消耗 Agent 在厂商处的额度，即使没有任务；`dispatch` 段要求 Agent 在创建定时任务或安装钩子前先问人。

## 5. 接入流程

`oc enroll --agent claude|codex|pi|copilot|mcp` 由 Agent 自己执行：

1. 用设备授权取得本机 Client 凭证（浏览器批准后以 `--code` 继续同一命令）；
2. 经 `oc mcp proxy --hand <种类>` 完成一次 MCP 初始化并列出 Tool；
3. 写出 stdio 登记声明（`registrations/<agent>.json`）。Claude、Codex 的原生 MCP 配置由 OC 写入，结果为 `ready`；
   其他种类需要在 Agent 自己的界面里登记这份声明，结果为 `partial`，原因 `external-mcp-registration-required`。

结果是 `oc.agent-enrollment/1`，其 `next` 指向 Role `work/claim` 和 `/api/setup#dispatch`：Agent 读取 `dispatch` 段，
设置自己支持的最强唤醒方式，调用 `register-agent`，再让一个新会话调用一次 `next-task`。OC 测量这次调用的耗时，
作为该 Agent 的可达性显示给人。重复执行会复用已有凭证。

## 6. 验收与安全

接入必须拒绝命令注入与歧义别名，检查打包新鲜度，并验证 MCP 真正列出了 Tool。接入或登记唤醒方式不会让
任何 Project 自动开始执行；只有 Task 设为 automatic 且就绪，Agent 才能领到它。

代码锚点：`hands/adapters/catalog.py:1`、`hands/adapters/agents.json:1`、`hands/adapters/entrypoints.py:1`、
`hands/adapters/entrypoints.json:1`、`distribution/bundle/setup.py:1`、`distribution/client/enrollment.py:1`。
