---
doc: design
title: "Cockpit 操作面与常驻 Hermes 后端 — 原生确定性操作 × Action Chat"
status: current
summary: "Cockpit 对同一份 OC 业务真相提供两种独立入口:A 是原生页面/表单经 Panel→Brain 直接确定性操作,B 是 Action Tab 经 Agent Relay 交给常驻 Hermes 理解和执行;B 若调用写工具,直接复用 Hermes WebUI 的 run 内 HITL approval 卡,确认后原 run 继续调用 Brain。没有 B→A、mutation draft 或第二套表单协议。"
canon_ref: cockpit-bot
adrs: ["0071", "0072", "0075", "0082", "0083", "0088", "0091", "0113"]
last_reconciled: "2026-08-13"
---

# Cockpit 操作面与常驻 Hermes 后端

> 🟢 **current — A/B 边界、固定 profile backend、首批 Brain 工具白名单和原生 HITL 已落地。**
>
> `hermes-cockpit` 独立进程固定以 `oc-cockpit` profile 启动；Action Tab 已覆盖流式消息、工具卡、
> approval 的全部 runtime choices、clarify 的 N 个选项 + Other/自由输入、插话/排队、断线重放与
> session/history。业务写只经 Brain MCP 白名单，并由 profile-local `oc-business-approval` 在工具执行前
> 复用 Hermes Gateway 原生审批队列。附件/多模态、model picker 和浏览器语音仍列在 parity 账本，
> 不改变本文的 A/B authority 边界。
>
> Agent 事件和三跳中继继续以 [`agent-relay.md`](agent-relay.md) 为准；本文不扩展 Gateway 事件词汇，
> 也不设计 `mutation draft` 或 B→A 交接协议。

## 0. 一句话结论

Cockpit 有两种互相独立、都合理的操作场景：

```text
A · 人已经知道要做什么
Browser native UI ─▶ Panel typed API ─▶ Brain ─▶ authority

B · 人希望通过对话让 OC 理解并执行
Browser Action Chat ─▶ Panel relay ─▶ Brain relay ─▶ Resident Hermes
                                                    │
                                  read/tool ─────────┤
                                  write ─▶ HITL approval ─▶ Brain mutation ─▶ authority
```

- **A：原生确定性操作。** 用户在页面、按钮或表单里直接读写数据。
- **B：Hermes 对话操作。** 用户把自然语言交给常驻 Hermes；Hermes 读数据、用单选/多选项卡或自由文本
  澄清参数、选择 typed tool。如果工具会写数据，就在同一个 Action Chat 中弹出 HITL 确认卡，用户确认后
  原 run 继续执行。

没有第三种状态，也没有 B→A：

- 不生成中间 mutation draft；
- 不把用户从 Chat 带到原生表单；
- 不做专用草案数据库、CAS 状态机或领域 form adapter；
- 不把 Chat 的业务写再包装成一套 Cockpit 写入协议。

这与 Hermes WebUI Chat 中创建 Cron 的体验相同：Hermes 在对话里把参数想清楚，准备执行写工具时暂停，
让用户核对这一次动作；用户确认后继续，结果仍回到当前 Chat。

## 1. A 与 B 怎么分

判据只有一个：**用户选择用哪种交互方式。** 同一个业务动作可以同时有 A、B 两个入口。

| 场景 | A：原生页面 | B：Action Chat |
|---|---|---|
| 看 Cron | 打开 Cron 列表 | 问「现在有哪些定时任务」 |
| 建 Cron | 填原生 Cron 表单并确认 | 说「每天早上九点提醒我…」，Hermes 澄清后弹工具确认卡 |
| 建 WorkItem | 填 WorkItem composer | 说「把这件事建成 WorkItem」，确认本次 mutation 后执行 |
| 响应 HITL | 在 Board 确认卡直接响应 | 让 Hermes 解释后代为响应，写前在 Chat 中确认 |
| 分析状态 | 页面看结构化投影 | Hermes 读取正文并跨源综合回答 |

不再用「只要写就必须回 A」区分。更准确的规则是：

> **从 A 开始，就在 A 内完成；从 B 开始，就在 B 内通过 run-level HITL 完成。两条路最终都只写 Brain
> 暴露的 typed authority，不直接改底层文件/数据库。**

A 和 B 不是不同权限世界：它们共享认证 principal、领域校验、业务 authority 和 mutation audit。
区别只是人选择原生 UI 还是自然语言代理。

## 2. 常驻 Hermes 在 Cockpit 中是什么

Hermes 是 Cockpit Action Tab 的常驻 backend agent server，不是异步 Runner：

- 它长期在线，实时接收 Cockpit 用户的问题；
- 它拥有 LLM、对话上下文、白名单 Brain MCP 和原生多轮澄清能力；
- 它通过 Brain 读取 OC 业务数据，通过 Brain typed mutation 修改 OC 业务数据；
- 它把 token、tool、approval、clarify 和 terminal 事件经 Gateway/Brain/Panel 流回浏览器；
- 它不要求先建 Card、领卡或等 Runner 调度，用户正在等待的 Chat 就在当前 run 内完成。

Runner 仍负责无人值守的 WorkItem/Card 自动执行。二者可以使用同一个 Hermes engine，但生命周期和交互
语义不同：

| | 常驻 Hermes backend | OC Runner |
|---|---|---|
| 触发 | 人在 Action Tab 实时发言 | cron/webhook/Resident 提交工作，或积压任务 |
| 延迟 | 交互式，用户正在等待 | 异步，可排队/租约/重试 |
| HITL | 当前 Chat 的 approval/clarify | 持久化到 Board/Work pending |
| 工作单位 | run/session | WorkItem/Card/run lease |

所以 Cockpit 问答或一条即时管理操作不应先制卡再交 Runner。

## 3. B 的写操作：直接复用 Chat Tool Approval

### 3.1 标准时序

```text
1. 用户:「每天 9 点提醒我看日报」
2. Hermes:缺 timezone/工作日范围时发 clarify.requested，可附多个候选项
3. Action Tab 显示与 WebUI 相同的选项卡 +「其他」自由输入；用户选择或补充
4. Hermes 准备调用 Brain 的 cron_create typed tool
5. Gateway 发 approval.requested，run 进入 awaiting_approval
6. Action Tab 显示工具名、目标和规范化参数
7a. 用户「允许这次」→ approval.resolved → 原 run 执行 tool → Brain 写入 → tool.completed
7b. 用户「拒绝」    → approval.resolved → tool 不执行 → Hermes 解释取消结果
8. Hermes 在同一 Chat 给出最终结果/对象引用
```

这里的确认卡就是 WebUI Chat 现有 approval card 搬到 Cockpit Action Tab；澄清选择也是 WebUI 现有
clarify card 的远程投影。Action Tab reducer 保留 `choices/choices_offered`、input mode、Other/自由输入，
并由浏览器契约用例验证，不再把 clarify 压成纯文本。

### 3.2 写确认卡至少显示什么

对业务 mutation，卡片至少显示：

- 人类可读的动作名称，例如「创建 Cron」「更新 Goal」；
- 目标对象或将创建的对象类型；
- 写入参数的规范化摘要，Cron 尤其要显示 schedule、timezone、enabled、prompt；
- 完整显示本次 `approval.requested` 给出的 choices（确认/拒绝以及 runtime 提供的其他权限范围）；
- 风险或不可逆影响（若工具元数据声明了）；
- 执行完成后的 receipt/object ref，而不是只显示「工具成功」。

展示数据来自 Gateway 的受信任 tool call/approval payload，不从 Hermes 的正文反解析 JSON。

### 3.3 Approval 选项也与 WebUI 同构

Cockpit 不自行把 approval 压成固定的「确认/拒绝」，也不维护第二份权限选项闭集。Gateway 在
`approval.requested.payload.choices` 中提供什么，Action Tab 就显示什么；例如上游当前可能提供：

- `once`：只允许这次；
- `session`：本次会话允许；
- `always`：按 Hermes 运行时语义持久允许；
- `deny`：拒绝。

可用选项及其授权效果由 Hermes runtime/tool policy 决定，Cockpit 只是忠实投影，并在 Panel/Brain relay
验证用户回传的 choice 确实属于该次 approval 提供的集合。上游以后增加选项，协议镜像和 UI 一起跟进，
当前实现已删除 web/panel/brain 的私有 choice 闭集：UI 展示事件 choices，边界只校验安全 token，最终
语义由 Gateway pending approval 决定。

业务写是否每次都只提供 `once | deny`，属于该工具在 Hermes runtime 的 policy，不属于 Cockpit 发明的新
business-write 分类协议。如果 Cron 在 WebUI 中怎样审批，Action Tab 中就怎样审批。

### 3.4 Clarify 与 Approval 分工

- **Clarify：**参数还不完整或有歧义；回答后 Hermes 可以继续推理。它不是只能输入一句话，而是完整保留
  Gateway payload 中的 `choices_offered`/`choices`、input mode 和自由文本能力：
  - 0 个候选项：显示自由文本输入；
  - 1～N 个候选项：显示选项卡；
  - 有候选项时仍显示「其他」，允许用户给出列表之外的答案；
  - 选择项和自由文本最后都经既有 `agent_run_clarify` 回给同一个 run。
- **Approval：**参数已经完整，用户核对即将执行的具体写动作。

不能在 approval 卡里继续猜字段；也不能因为用户在前一句说了「帮我创建」就跳过对最终参数的确认。

### 3.5 WebUI 交互同构原则

Action Tab 不是「简化版 Chat」，而是同一个 Hermes browser contract 经远程中继后的另一张皮：

> **Hermes WebUI 能表达的 run 交互，Cockpit Action Tab 也应能表达。**

这不只包括流式正文、reasoning、progress、tool lifecycle、审批、带候选项的澄清、自由输入、stop、
queue、interrupt、steer、断线恢复与终态，也包括 WebUI Chat 已有的 session/history、标题、usage、
Markdown/代码/媒体展示、附件/多模态、复制/重试、后台完成通知、model/workspace/toolset 控件以及浏览器侧
语音能力。Cockpit 可以使用不同视觉设计，但不能丢字段或把多态事件退化成纯文本。

如果某项目前缺 Gateway API，结论是「补 runtime adapter/relay 契约」，不是把该项永久删出 Cockpit。
实施可以分段，目标能力集合不能分叉；唯一允许长期不同的是页面布局与视觉语言。

这里仍需区分两种「选项」，但两种都要完整投影：

- clarification choices 是业务问题的任意多个答案，由 Hermes 动态给出；
- approval choices 是运行时给出的权限范围，由该次事件的 `choices` 决定。

### 3.6 写入完成的判据

`approval.resolved` 只表示人允许执行，`tool.completed` 只表示工具生命周期结束。对业务写，最终成功必须来自
Brain mutation 的结构化结果/receipt；Hermes 再把它翻译成人能读的回复。

若 Brain 拒绝领域校验，run 应显示失败原因并允许 Hermes 重新澄清；不能把已点批准误报成已写成功。

## 4. A 的边界保持不变

A 继续承担所有高频、明确、适合可视化的控制面：

- 原生表单/按钮直接调用 Panel typed endpoint；
- Panel 做 principal/partner scope、输入形状和审计入口检查；
- Brain 做领域不变量和最终 mutation；
- Hermes/Gateway 不可达时，A 仍可独立工作；
- A 不为了架构统一而绕 Agent、Card 或 Runner。

同一个动作有两套 UX 不等于有两份业务实现。A 调 Panel 的 typed adapter，B 调 Brain 暴露给 Hermes 的
typed tool；两者最终必须进入同一领域 manager/facade 和同一 authority。禁止 B 用 shell 直接编辑
`cron.jobs`、SQLite 或业务 YAML 来绕过 Brain。

## 5. 权限范围

允许 `oc-cockpit` 在 HITL 后执行业务 mutation，不等于它自动获得所有治理权限。

### 5.1 可以进入 B 的写能力

优先开放已经具有以下条件的能力：

- Brain typed mutation 已存在；
- 参数 schema 和领域 validator 完整；
- 在 Hermes runtime 中已有与 WebUI 一致的 tool approval 行为；
- 有结构化结果/receipt；
- 不依赖本机 Git 工作树或部署权限。

首批建议：Cron、WorkItem、Board/HITL，以及已具备 typed mutation 的 Project/Goal 操作。

### 5.2 仍需显式治理 profile 的能力

Team/Infra/Workflow 的 as-code authoring、部署、外部发送、merge 等，不因 Action Chat 有 approval 卡就自动
塞给 `oc-cockpit`。它们涉及 diff/review、专属上下文和更大的权限面，继续切到 `team-builder`、
`infra-manager`、`workflow-builder`、`info-interaction-officer` 等构建期 profile。

未来若开放这些治理入口，应以构建期闭集选择**另一固定 profile backend**，并继续复用同一个
AgentChat/approval 组件；当前 `oc-cockpit` run 不接受浏览器自由切 profile，也不因此引入 B→A。

### 5.3 已落地的运行时边界

- roster 只给 `oc-cockpit` 绑定 `brain-mcp`，并在 `tools.include` 编译出精确白名单；
- `oc-business-approval` 只拦截这组白名单中的 mutation，read tool 不弹审批；
- API Server 平台只启用 `clarify` 与默认 MCP server，不启用 shell/file；因此模型不能用直接 HTTP 或
  文件写绕开 Brain allow-list 和审批插件；
- deny/timeout/无 Gateway callback 一律 fail closed；once/session/always 复用 Hermes 原生作用域；
- Team/Infra/Workflow 治理写、部署、外发和 merge 不在 allow-list；
- 独立 `hermes-cockpit` 进程使 profile 的 SOUL、MCP、plugin 真正生效，`/v1/runs` 中的自由 profile 字段
  不再被误当成运行时切换能力。

## 6. 从 Hermes WebUI 复用什么

### 6.1 直接对齐的行为

Cockpit 不重写第二种 Chat 产品逻辑，而是对齐 Hermes WebUI 已验证的 browser contract：

- `run_id + seq/event_id` 去重和 Brain journal cursor replay；
- tool card 按 tool call id 合并 started/updated/completed；
- approval/clarify 与 run/session 绑定，不能串会话；
- clarify 完整投影候选项、选项卡、「其他」和自由文本，而不是只取 question；
- pending 卡恢复、按钮 disabled/loading、网络失败重试；
- clarify 时保存并锁定 composer 草稿；
- `send/stop/queue/interrupt/steer` 状态机；
- 区分 transport stream end 与 run terminal；
- session/history/title/usage 与跨 session pending 恢复；
- Markdown、代码块、媒体/附件、多模态、复制/重试和后台完成通知；
- WebUI 已有的 model/workspace/toolset chips 与浏览器语音入口；
- 折叠、焦点、ARIA、移动端布局；
- WebUI 后续增加的正式 Chat contract 能力，按同一 parity matrix 跟进。

复用的是状态机、事件契约、交互语义和测试样例；Cockpit 用现有 React/TypeScript 实现，不逐行复制
WebUI 的 vanilla JS/DOM 全局状态。

### 6.2 明确不新增

- `oc.mutation-draft/v1`；
- mutation draft store/TTL/CAS/revision；
- `MutationDraftCard` 或跨领域 form adapter registry；
- B→A 的 native form prefill/confirm；
- 从 agent 文本解析 action JSON；
- Panel 本地 LLM/function-calling orchestrator。

## 7. 修正后的代码边界

实现集中在既有边界，没有新增跨领域草案子系统：

```text
cockpit/
├── contract/agent.ts                  # 镜像 approval/clarify 的 choices、input mode、风险与展示字段
├── web/src/agent/useAgentRun.ts       # WebUI 状态机、approval/clarify choices 完整投影
├── web/src/components/AgentChat.tsx   # Action Tab 原生 approval/clarify UX
└── panel/src/agent.ts + server.ts     # 校验并保真透传 runtime 提供的 choices

brain-mcp/
├── domains/agent/gateway_client.py    # 唯一上游 HTTP 出口 + 单消费者 SSE journal/cursor replay
├── kernel/boundary/                   # oc-cockpit 暴露受控 typed mutation
└── domains/<domain>/                  # 继续拥有 schema、validator、mutation、receipt

team/core/
├── roles/oc-cockpit.md                # 更新角色纪律
├── roster.yaml + catalog.yaml         # Brain MCP 精确 allow-list
└── materialize/compile/hermes/        # profile runtime policy + 原生审批插件

infra/build/patches/
└── 0001-api-server-run-interactions.patch # 复用原生 clarify/steer/approval 的薄 HTTP adapter

docker-compose.yml
└── hermes-cockpit                     # 固定 profile 的常驻 Action backend
```

若 Gateway 的 approval payload 已包含 tool name、arguments、risk，则 Brain/Panel 只需保真透传；缺哪个字段才
补哪个字段，不为 Cockpit 发明另一套事件。

## 8. 实施结果与剩余 parity

### S0 — 固定现状与 WebUI 对齐测试（完成）

- 为 tool/approval/clarify、seq 去重、reconnect、terminal 和 composer action 建 fixtures；
- 用真实 WebUI 事件样例确认当前 Gateway approval payload 到底包含哪些字段；
- 列出当前 `oc-cockpit` 真正可见的 Brain typed mutations，不靠 roster 文案猜；
- 建立 WebUI Chat 全能力 parity matrix：已有 / relay 丢字段 / Gateway 缺端点 / Cockpit 缺 UI，逐项有测试。

### S1 — 补全 Action Chat 体验（完成）

- 稳定 session identity、reconnect/replay 和 pending card 恢复；
- 补 queue/steer/interrupt 与 composer 草稿保护；
- 把 approval 卡对齐 WebUI 的展示、加载、失败、重试与无障碍行为；
- 把 clarify 从纯文本框补成 WebUI 同构的 N 个候选项 +「其他」+自由文本，并保留上游 input mode。

### S2 — Approval / Clarify 契约完整同构（完成）

- `contract/agent.ts` 镜像 WebUI/Gateway 实际 choice 与 input-mode 契约，不再固定裁成三项；
- reducer 保留 approval choices、clarify choices、`other`/自由输入及受信任展示字段；
- Panel/Brain relay 验证并保真转发当前 approval 提供的 choice，不另定 Cockpit 版权限语义；
- 确保 approval 卡展示规范化参数，执行结果展示 receipt/object ref。

### S3 — 其余 WebUI Chat 能力（核心完成，独立 adapter 项继续按 parity matrix 跟进）

- session/history/title/usage 与跨 session pending；
- Markdown/代码/媒体、附件/多模态、复制/重试和后台通知；
- model/workspace/toolset 与语音入口；
- Gateway 尚无端点的能力先补 adapter contract，再接 Panel/Web，不以 Cockpit 私有模拟代替。

已完成 session/history/title/usage、Markdown/代码安全渲染、复制/重试和后台通知。Gateway 的
`/v1/runs` 已校验并真实绑定可用的绝对 workspace；当前 `oc-cockpit` 是固定 backend，浏览器按 ADR 0088
不开放自由 workspace/model/profile/toolset 字符串。附件/多模态、受信任的 model/toolset 选项源和浏览器
语音仍需要独立的 upload/options/transcription contract，见
`cockpit/docs/AGENT-CHAT-PARITY.md`，不得用被忽略字段、自由字符串或正文解析模拟。

### S4 — 开放第一批 B 写工具（完成）

- 更新 `oc-cockpit` 角色纪律和能力绑定；
- 按 Cron → WorkItem → Board/HITL → Project/Goal 的顺序逐域开放；
- 每个领域验证 clarify → approval → mutation → receipt 的完整链路；
- 同时验证 deny、领域校验失败、Gateway 断线和重复 approval response。

### S5 — Live E2E 与灰度（完成）

- 在真实 Cockpit→Panel→Brain→Gateway→Hermes 链上创建/修改一条可清理的测试对象；
- 验证未批准零写入、批准后恰好一次写入、刷新后 pending 状态恢复；
- 默认按 tool allowlist 灰度；出现问题时关闭 B 的 mutation 工具，A 和 B 的只读/执行能力继续可用。

2026-08-13 已在生产链路完成验收：普通读直接调用 Brain read tool；带三个候选项的 clarify 可选择列表外的
「其他」并回到原 run；拒绝 mutation 后 Cron authority 零变化；`once` 批准后只发生一次 `cron_create`，
随后又通过一次受审批的 `cron_delete` 清理测试对象，最终零残留。北京侧 Web/Panel/Gateway 与核心侧
Brain/`hermes-cockpit` 均已重建并通过健康检查。

## 9. 验收标准

### A 路径

- Hermes/Gateway 下线时，A 仍能完成原生确定性读写；
- A 不经过 Agent、Card 或 Runner；
- 原有 principal/partner scope 和领域校验不退化。

### B 路径

- Action Chat 的一般读/答不产生 approval；
- 缺参数先 clarify，不完整参数不进入 approval；0/N 个候选项、选择「其他」和自由输入都能回到原 run；
- 同一 clarify 在刷新/重放后不重复提交，且不会显示到其他 session；
- approval 卡完整显示 Gateway 为本次调用提供的全部 choices，行为与 WebUI 相同；
- deny 后 authority 零变化；
- once 后调用 Brain typed mutation，恰好写一次并返回 receipt/object ref；
- 刷新/重连不重复弹出已解决 approval，也不重复执行工具；
- agent 正文里伪造 JSON、按钮或 tool name 不会触发执行；
- `session`/`always` 等选项若由 runtime 提供，Action Tab 的效果与 WebUI 相同；若 runtime 未提供，Cockpit
  不自行添加；
- Brain validator 拒绝时如实显示失败，不把 approval 当成功。

### 权限边界

- `oc-cockpit` 不能用 shell/文件直改 OC authority；
- 当前创始人单用户部署由固定 backend 在 Brain MCP 连接头注入部署身份；模型不能选择或覆盖 principal。
  多用户部署必须按 principal 分离 backend/连接，不得共享这条固定 founder 身份连接；
- 没进入开放闭集的治理 mutation 不可调用；
- 未来显式管理 profile 的独立 backend 仍复用同一 Chat approval UX，不引入 B→A；浏览器不能给当前
  backend 注入自由 profile。

## 10. 复杂度与回滚

修正后从「中大型跨域新协议」下降为**中型改动**。主要工作是完成已有 AgentChat 的 WebUI parity、
开放合适的 Brain typed tools 和更新 `oc-cockpit` 能力纪律，而不是新建草案领域或业务写分类子系统。

回滚也简单：从 `oc-cockpit` 撤下 business mutation tools 或关闭对应 tool policy，B 退回只读/解释/运行，
A 完全不受影响。系统没有新 draft 数据需要迁移或清理。

最终边界是：**A 由 Cockpit 原生控制直接操作；B 由常驻 Hermes 在 Chat 内理解和执行；B 写之前就地 HITL，
确认后仍只经 Brain 写 authority。**
