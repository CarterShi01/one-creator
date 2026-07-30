---
doc: design
title: "Cockpit Bot 终态 — Semantic Projection · Scoped Function Calling · Observation Loop"
status: current
summary: "Brain 持有 Bot MCP surface 与核心语义投影，Panel 按 principal/页面/意图编译 Function Manifest 并运行 tool loop，Web 只执行 UI Effect；读写均复用 authority，完成必须有 Observation/Receipt"
canon: semantic-handbook
adrs: ["0079", "0072", "0077"]
last_reconciled: "2026-07-29"
---

# Cockpit Bot 终态

## 1. 定位

Cockpit Bot 是 OC 上下文编译器在人机边界的一次具体实现：给定接收者、当前页面/对象和任务，把慢变语义、
实时状态、按需正文与少量可用 Function 编译成恰好保真的本轮上下文。

它不是新业务 authority，不是第二个 orchestrator，也不是浏览器里的 MCP 客户端。

## 2. 三方职权

| 组件 | 持有 | 不持有 |
|---|---|---|
| Brain MCP | `cockpit-bot` 工具面、工具 Schema、authority policy/validator、核心语义投影、Receipt/read-back | LLM loop、页面状态 |
| Panel | 用户认证、Semantic 检索、Snapshot 裁剪、Tool Manifest、provider adapter、MCP client、短期 BotRun | 业务真相、最终权限 |
| Web | UI Effect handler、人的 decision、真实 view observation | MCP 凭据、工具选择、业务写入 |

## 3. 目录与所有权

```text
one-creator/
  brain-mcp/projection/semantic/{cards,schema,compiler,dist}
  brain-mcp/native/context/context_reader.py
  docs/handbook/README.md                 纯人读入口

oc-cockpit/
  contract/bot-tool.ts                    中立 ToolDescriptor/Call/Result
  panel/resources/semantic/core.v1.json   消毒 export 的运输副本
  panel/resources/semantic/surfaces.json  Cockpit 页面语义
  panel/src/semantic/                     单 Catalog 加载、检索、请求时 scope
  panel/src/bot/                          manifest/provider/orchestrator/router/run-store/tools
  web/src/actions/                        UI Effect Registry
  web/src/api.ts + components/ChatRail.tsx  run client / observation adapter
```

Semantic 是 Brain MCP projection 的子模块，不新增一级目录。Cockpit 顶层 `semantic/` 不存在。

独立仓发布需要保留一份 `core.v1.json` 运输副本；它不是第二真相源，内容 hash 与 source revision 自证。
Panel 不提交 Founder/Partner/runtime 三份生成目录，也不维护额外 lock。

## 4. 单一 Catalog

Catalog 只包含消毒后的慢变语义和来源引用。Panel 启动时把 core export、Cockpit Surface metadata 与
ToolDescriptor 的检索表示组装成一份只读内存 Catalog；每次请求再按 principal/scope 过滤。

Action 的可执行 Schema、权限、executor、authorization 只存在于 Tool Registry/MCP schema，不在 Action Card
重复维护。Semantic prose 只能影响检索排序，不能授予能力。

## 5. Function Manifest

```text
Manifest = MCP cockpit-bot surface
         ∩ principal policy
         ∩ current surface/object
         ∩ semantic relevance
         ∩ deployment availability
```

每轮默认 3–8 个 Function。Brain `tools/list` 提供实际 surface availability；Panel 的单一 Tool Registry 定义
面向模型的高层 Schema、UI 关联和 authorization，并显式列出 composite 依赖的 MCP 工具。模型侧 Schema 可以
比原始 MCP 更窄（例如不暴露 audience/scope 注入字段），不能更宽。模型看不到未进入 Manifest 的工具。

```text
ToolDescriptor{id,title,description,inputSchema,effect,authorization,executor,surfaces}
ToolCall{id,arguments,callId}
ToolResult{callId,state,content,refs,observation,receipt}
```

provider adapter 才把它翻译成 OpenAI `tools/tool_calls`、Anthropic tools 或后续协议。

## 6. Tool Loop

```text
用户问题 + principal + view/selection
  -> Snapshot scope + Semantic retrieval
  -> Tool Manifest
  -> LLM(message | tool_call)
  -> Router
       brain-mcp -> ToolResult/Receipt/read-back
       web       -> Effect -> Observation
       composite -> 已注册 use case
  -> ToolResult 回灌 LLM
  -> 下一步或最终回答
```

最多 8 步。正文不预取；模型需要时调用 `context.read`，Panel 把结果作为 tool message 放进活动 run。终态完成
审计后立即清除内部 messages、Snapshot、Semantic bundle 与 Manifest，只保留公开 view/Receipt；正文不进入
浏览器、Records 或长期状态。`profile_ask` 是高层咨询 Function，其 capability gate 保留。

### 6.1 `profile.ask` 定界与能力闸

- Schema 只允许 `project-learner|team-consult` × `review|checkup|explain`；`infra-manager/manage` 只由
  `infra.manage` 高层 Function 构造，模型不能自由拼 profile/task 组合；
- `scope` 只 pick `goal|project|infra|since`，slug/path 形状在 Panel 早失败、Brain 再验；
- `verbatim` 最多 2000 UTF-8 bytes，只作为 `<<<VERBATIM` 定界数据，不参与路由或授权；Brain 中和定界词、
  控制字符和超长内容；
- 咨询 profile 展开后必须零写资源；管理 profile 必须精确匹配声明的 lifecycle 能力。注册时 capability gate
  不成立就拒绝启动；
- Brain 对同一 profile 单飞并按 task 设硬超时。BotRun 配额挡公网模型账单，不能代替 profile 内部并发闸；
- profile 记忆污染的定期清理仍是 `docs/TODO.md` 的显式欠账，不能因 Function 化而遗忘。

## 7. 写能力

读写都是一等 Function。工具逐个声明授权语义：

| authorization | 语义 |
|---|---|
| `utterance` | 用户本轮明确要求且参数完整，可执行 |
| `preview` | 模型引入未明确副作用，冻结精确 ToolCall 给人决定 |
| `authority` | 目标 authority 决定 input-required/auth-required/拒绝 |

不设“Bot 永久只读”或“所有写都二次确认”。需要确认时，精确 ToolCall 留在 Panel owner-scoped store；Web 只回
`call_id + decision`，不能替换参数。执行时 Brain 仍重验 principal、scope、revision 和字段。成功必须返回
Receipt/read-back。

## 8. BotRun 与 API

Panel 持有有界 TTL BotRun，Web 不持权威 run state：

```text
POST   /api/bot/runs
GET    /api/bot/runs/:id/events          SSE
POST   /api/bot/runs/:id/observations
POST   /api/bot/runs/:id/decisions
DELETE /api/bot/runs/:id
```

跨时间、需排队或超过步数的工作升级为 A2A WorkItem。BotRun 不复制业务对象正文。

## 9. Brain Bot Surface

Panel 不连接完整 Founder `:8932` 控制面。Brain 使用独立 `cockpit-bot` role/surface，只注册可由 Bot 使用的高层
读写工具；同一代码和 authority，可先以独立进程/端口部署，未来支持连接级 surface 后再合并传输。

浏览器永不获得 MCP URL/token。Panel 被攻陷时的最大能力由 Bot Surface 而非 Founder Surface 决定。

## 10. 必须删除的 v1 临时件

- 正则 `proposeUiActions`；
- 声明/派发 JSON system prompt、markdown fence 与自由 JSON parser；
- 调模型前猜测式正文预取；
- 浏览器持有的 BotRun 权威状态；
- Cockpit 顶层 `semantic/`、三份 `.gen`、独立 lock、手工 sync；
- `docs/handbook` 下机器承重的 cards/schema/compiler/.gen；
- Action Card 与 ToolDescriptor 的重复执行字段；
- Web 迁完后的旧 compile/ask API 主路。

迁移验收必须同时提交删除统计；只新增新架构、不删旧主路不算完成。

## 11. 不变量

- 一个业务 authority；一个运行 Catalog；一个 Panel Tool Registry；
- Function Schema 不从 prose 推导；
- 浏览器不直连 MCP；Panel 不连接 Founder 全面；
- 模型能选择工具，不能授予自己权限；
- 写能力开放但不绕 validator/Receipt；
- 每次 Effect 必须回 Observation，每次业务完成必须有 Receipt/read-back；
- BotRun 不变成 WorkItem；
- 不新增顶级业务域、向量库或同步 daemon；
- provider 不支持 native tools 时部署失败或更换 adapter，不保留 JSON prompt 永久双栈。
