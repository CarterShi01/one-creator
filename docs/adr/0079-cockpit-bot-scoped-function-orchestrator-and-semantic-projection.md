---
id: "0079"
title: "Cockpit Bot 终态：Panel 按轮编译 Function · Brain MCP Bot Surface 裁决 · Semantic 归投影层"
status: superseded
date: 2026-07-29
deciders: [founder, architect]
tags: [cockpit, bot, function-calling, mcp, semantic-projection, tool-router, context, ui-action]
decision: "Cockpit Bot 的终态是 Panel 上的 provider-neutral Function Calling Orchestrator：每轮按已认证 principal、当前页面/对象、Semantic Projection、部署状态与 MCP Bot Surface 编译 3–8 个 ToolDescriptor，模型只能返回文字或结构化 tool call；Panel 将 call 路由到 Brain MCP、Web UI Registry 或显式 composite adapter，执行结果必须以 Observation/Receipt 回灌模型。浏览器永不直连 MCP。读与写都可成为 Function，是否直接执行、预览或交 authority 追问由每个工具的 authorization 语义决定，不设全局『只读 Bot』或『所有写二次确认』硬门。Semantic Catalog 不是新业务域，不新增一级目录：核心语义投影源/Schema/编译器归 `brain-mcp/projection/semantic/`，`docs/handbook/` 只做人读入口；Cockpit 页面语义归 `panel/resources/semantic/`。Panel 镜像保留一份带自校验 hash 的消毒 core export 以保证静态解释本地可用，运行时只组装一份 Catalog 并按 principal 投影；不再提交 Founder/Partner/runtime 三份生成物。新增独立 `cockpit-bot` MCP surface，暴露面由 Brain 决定，Panel 不连接完整 Founder 控制面。"
why: "0075 否决的是『把完整 24 工具一次绑给只有 metadata 的 Bot』，0078 的 v1 又用正则动作提议、双受众生成物和浏览器内 BotRun 验证了语义检索/页面动作/正文读取，却没有形成真正的 Function loop。现在条件已改变：Bot 有本地 Semantic Projection、实时 Snapshot、按需正文与现成 MCP 通道；正确解法不是继续扩正则，也不是把 Brain MCP 凭据交给浏览器，而是让 Panel 把上下文管理本身落实为按轮 Tool Manifest 编译。这样既不造第二 authority，也不把全部工具淹给模型；写能力复用现有 validator/receipt，UI 动作由 Web 观察，profile_ask 只是高层 Function 之一。把机器承重的 compiler/cards 放在 docs、把三份可重建目录提交进 Cockpit，以及同时维护 JSON prompt compiler 与 tool schema，都会制造错误所有权和永久重复，必须在迁移中删除。"
design_refs: ["semantic-handbook", "system-model", "control-plane"]
project: "one-creator"
supersedes: ["0075", "0078"]
superseded_by: "0088"
depends_on: ["0029", "0072", "0077"]
related_to: ["0011", "0033", "0062", "0063", "0071"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0088](0088-cockpit-bot-single-relay-surface-oc-cockpit-profile-retire-panel-orchestrator.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0079. Cockpit Bot Scoped Function Orchestrator

## Context

现状已经具备四块能力，但由临时接线拼在一起：

1. Panel 经 Tailscale/MCP 直连 Brain，已能读写 authority；
2. Semantic Catalog 能把十万 token 文档压成少量当前卡片；
3. Web UI Registry 能执行导航、选择、筛选和证据动作并重新观察；
4. 既有声明/派发路径已有 validator、签名草案和 Receipt。

v1 的缺口不是“没有 MCP”，而是 LLM 没有原生 Tool Manifest：页面动作由正则选，声明/派发由 JSON prompt
编译，动态正文在调用模型前猜测预取，BotRun 只在浏览器保存一次动作。继续在这几条临时路径上加规则会形成
第二套工具系统。

## Decision

### 1. 三方职权固定

| 组件 | 终态职责 | 明确不负责 |
|---|---|---|
| Brain MCP | 工具 Schema、Bot Surface、authority policy、业务读写、Receipt/read-back、核心语义投影 | LLM 编排、页面状态 |
| Panel | 用户认证、上下文检索、按轮 Tool Manifest、LLM tool loop、MCP client、短期 BotRun | 业务真相、最终授权 |
| Web | 页面 UI Effect、用户 decision、真实 view observation | MCP 凭据、业务写入、工具选择 |

### 2. Semantic 是 Projection，不是一级域

核心语义卡、Schema、编译器和消毒 export 归 `brain-mcp/projection/semantic/`。它们描述“如何把已有真相编译给
Cockpit Bot”，不持有 Goal/Project/Task/Team/Infra 真相，因此不新增顶层 `semantic/`。

Cockpit 自己拥有的页面语义放 `panel/resources/semantic/surfaces.json`。可执行 Action 不再手写一份 Action Card；
它由 ToolDescriptor 生成可检索语义，消除 executor/schema/permission 双写。

跨仓独立发布仍需要一份 `panel/resources/semantic/core.v1.json`：它是 one-creator 消毒 export 的运输副本，
文件内部带 `source_revision/content_sha256`，不另设重复 lock。Panel 启动时组装一份内存 Catalog，再按请求
principal 裁剪。Founder/Partner/runtime 三份 `.gen` 全删除且不入 git。

### 3. Function Schema 的权威

Brain Function 的基础 Schema 来自专用 `cockpit-bot` MCP surface 的 `tools/list`；Panel 只叠加页面关联、
authorization 和结果展示 adapter。UI Function 与 composite Function 由 Panel 的显式 Tool Registry 定义。
Semantic prose 只帮助检索/选工具，永不成为可执行 Schema 或权限来源。

统一中立协议：

```text
ToolDescriptor{id,title,description,inputSchema,effect,authorization,executor,surfaces}
ToolCall{id,arguments,callId}
ToolResult{callId,state,content,refs,observation,receipt}
```

provider adapter 负责把它转成 OpenAI `tools/tool_calls` 或其它模型协议；内部契约不绑定厂商。

### 4. 每轮编译，不把完整 MCP 面淹给模型

```text
ToolManifest = Brain Bot Surface
             ∩ principal policy
             ∩ current surface/object
             ∩ semantic relevance
             ∩ deployment availability
```

默认 3–8 个工具、最多 8 步。模型不能通过工具名猜测获得未进入 Manifest 的能力。`profile_ask` 保留为一个
高层咨询 Function，其原有 profile/task/scope 白名单和零写能力闸继续有效；0075 被取代的是“Bot 永不 Function
Calling”的结论，不是这条 profile capability gate。

### 5. 三类 executor

- `brain-mcp`：Panel 调专用 MCP surface，Brain 做最终 scope/validator/authority；
- `web`：Panel 发 Effect，Web Registry 执行并回 Observation；
- `composite`：Panel 只编排已注册 use case，不拼任意 MCP 原语。

浏览器永不获得 MCP URL、token 或通用调用入口。

### 6. 写 Function 是一等能力

不设 Partner 永久只读，也不设所有写统一二次确认。每个工具声明：

- `utterance`：用户本轮明确要求且参数完整，可执行；
- `preview`：模型补充了未明确副作用，冻结精确 ToolCall 给人确认；
- `authority`：由目标 authority 返回 input-required/auth-required/拒绝。

确认时执行的必须是签名绑定的同一个 ToolCall，Brain 再验 principal、scope、revision 和参数；成功后必须有
Receipt/read-back。模型不能自己宣布完成。

### 7. Panel 持有短期 BotRun

BotRun 迁到 Panel 有界 TTL store，通过 SSE 输出 message/tool-call/effect/observation/receipt。Web 只回传 Effect
的 Observation 与人的 decision。跨时间、需排队或超过步数的工作升级为 A2A WorkItem，不让 BotRun 变第二个
Task 系统。

## Required deletion ledger

本迁移完成的判据包含删除，而不只是新增：

- 删除 `panel/src/bot/ui-action.ts` 正则提议主路；
- 删除 `interaction.ts` 的 `COMPILER_PROMPT/RUN_COMPILER_PROMPT`、fence/自由 JSON 解析与重复 LLM 调用；
- 删除预取式动态正文猜测，改为 `context.read` Function；
- 删除浏览器持有的权威 BotRun 状态；
- 删除 oc-cockpit 顶层 `semantic/`、三份 `.gen`、独立 lock 和手工 sync 脚本；
- 删除 `docs/handbook/{cards,schema,compiler,.gen}` 的机器承重内容，`docs/handbook/README.md` 只做人读；
- 删除 Action Card 与 ToolDescriptor 的重复执行字段；
- Web 迁完后删除 `/api/interaction/compile`、`/api/run/compile` 和旧 `/api/ask` 主路，不长期双栈。

## Consequences

### Positive

- Function Calling 复用已有 MCP，而不是再造执行后端；
- 上下文编译与工具选择成为同一件事，符合 OC 使命；
- Brain、Panel、Web 各只有一个权威职责；
- 写能力开放但不绕 authority；
- 删除双生成物、正则、JSON prompt compiler 和浏览器状态，净复杂度下降。

### Cost

- 当前 LLM provider 必须通过 `tools/tool_calls` capability probe；不支持则更换 provider adapter，不保留 JSON prompt
  作为永久主路；
- 需要新的 Panel run API/SSE 和 Brain `cockpit-bot` surface；
- 两仓发布仍需同步一份消毒 core export，但不再同步三份运行目录。

### Non-goals

- 不让浏览器直连 MCP；
- 不从 Semantic prose 自动生成权限；
- 不把 BotRun 变长期任务系统；
- 不新增顶级业务域、向量数据库、常驻同步 daemon；
- 不恢复全局风险硬门。