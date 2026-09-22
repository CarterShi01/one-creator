---
doc: design
title: "Message Domain 终局架构：持久注意力、当前 Session 主动处理、Agent 平级"
status: implemented
owner: architect
created: "2026-09-21"
summary: "把消息建立为独立 OC owner Domain，同时通过 Human HTTP 与 Runtime MCP 暴露；Agent 只在当前原生 Session 主动拉取和处理，Resident Hermes 仅保留常驻聊天入口这一项差异。"
related:
  - ../adr/0142-principal-message-domain-and-session-pull-only-processing.md
  - ../adr/0120-three-usage-lines-and-resident-hermes-terminal-position.md
  - ../adr/0133-information-hermes-officer-and-message-surface.md
  - ../adr/0134-founder-communication-bus-v1.md
  - conversation-first-execution-control-detailed-design.md
  - cockpit-resident-hermes-assistant-detailed-design.md
execution_plan: message-domain-terminal-architecture-execution-plan.md
---

# Message Domain 终局架构

> 状态：终局代码、生产 Object DB 原子迁移与真实 Provider 验收均已完成。本页定义没有历史兼容包袱的
> 当前架构；运行事实仍以 `docs/design/` 和源码为准。迁移、备份、发布和验收证据见
> [执行计划](message-domain-terminal-architecture-execution-plan.md)与
> [生产切换证据](../evidence/message-domain-production-cutover-2026-09-22.md)。

## 0. 最终裁定

OC 建立独立 `Message` owner Domain。它拥有面向一个 principal 的持久消息、来源幂等、开放/解决状态和
该 principal 的收件处置；不拥有被引用的 Task、Project、Attempt、Session、Information Event、Notebook、
健康或其他业务事实。

`Message` 同时通过两条平级接口暴露同一 Application contract：

- Cockpit PC/Phone 通过显式 Human HTTP 读取和处置 Message；
- Hermes、Codex、Claude、Omnigent 等 Agent 通过 Runtime MCP 的 `message` 根 Role 读取和处置 Message。

Agent 的原生 Session 就是处理现场。OC 不建立 Conversation/Session Domain，不给 Message 绑定处理 Session，
也不把异步 Message 注入、推送或追加进任何空闲 Session。当前 Agent 只有在当前对话中主动调用 Message MCP，
消息内容才作为工具结果进入该 Session 的上下文。

Resident Hermes 唯一的差异是 Cockpit 为它提供一个常驻、可恢复的聊天入口。它没有专属 Message API、专属
业务上下文、额外业务权限或主 Agent 地位；处理消息时也必须调用与其他 Agent 完全相同的 Message MCP。

终局拓扑：

```text
Business owner / deterministic Producer
                  │ publish / resolve
                  ▼
             Message Domain
          ┌───────┴────────┐
          │                │
     Human HTTP        Runtime MCP
          │                │
   Cockpit PC/Phone   current Agent Session
                           │ get Message and refs
                           ▼
                 Work / Project / Hands / ...

Cockpit Chat ─► Resident Chat Gateway ─► Hermes native Session
                                             │
                                             └── same Runtime MCP
```

## 1. 目标与非目标

### 1.1 目标

1. Message 成为与 Work、Project、Goal 同级的明确业务边界，而不是 Cockpit 投影名称。
2. Human HTTP 与 Runtime MCP 调用同一个 Message Application，不复制授权、状态机或 DTO 语义。
3. 同一 principal 的所有 Agent Session 平级访问同一 Inbox；没有主 Agent、dispatcher 或专属 handler。
4. Message 只保存可靠通信事实和 owner refs，源业务真相始终由源 Domain 解释。
5. Cockpit 的“处理消息”与任意 Agent 的“处理消息”最终都落到当前 Agent Session 调用相同 MCP。
6. 新 Message 的产生与任何 Provider Session 的创建、唤醒、绑定和 transcript 修改严格解耦。

### 1.2 非目标

- 不建立 Conversation、Thread、Chat、Turn 或 Session authority。
- 不把 Message 做成 Task、工作流、分派队列或 Agent 调度器。
- 不在 Message 中保存 transcript、执行进度、源正文、日志或 Provider credential。
- 不让模型自由决定哪些内部事实必须占用用户注意力；系统 Producer 仍需显式注册。
- 不提供 Agent 间实时聊天协议，也不提供向任意 Provider Session 发消息的通用路由。
- 不因为 Message 可被 Agent 读取，就让 Agent 冒充 Producer 或源 owner 解决业务事实。
- 不为了未来可能的 Team broadcast、订阅或 Agent 主动投递预先扩大第一份稳定合同。

## 2. 概念边界

### 2.1 Message 是持久注意力，不是聊天消息

本设计中的 Message 是“某个已认证 principal 应当知道或处理的一项持久事实”。它有稳定引用、来源、收件人、
有界说明和源业务引用。它不是 LLM user/assistant turn，也不是 Session transcript 里的 message row。

为了避免实现和产品语言混淆，代码与合同必须使用以下术语：

| 概念 | 含义 | Authority |
|---|---|---|
| Message | 持久收件事项 | OC Message Domain |
| Turn | 一次用户输入和 Agent 运行 | 对应 Agent Provider |
| Session | 多轮对话与执行现场 | Hermes/Omnigent/其他 Provider |
| Notification | Message 已提交后的辅助提醒 | Notifications/浏览器/外部 transport |
| Information Event | 外部输入及处理轨迹 | Information Domain |

### 2.2 Agent 平级不等于业务事实无 owner

Agent 是平级调用者；Domain 是事实权威。Message Domain 判断消息是否存在、发给谁、是否仍开放以及收件处置；
Work、Project、Hands 等继续判断被引用对象的当前真相。Resident Hermes、Codex、Claude 和 Omnigent 不拥有
这些事实，只在当前 Session 中按权限调用对应 Application。

### 2.3 principal 是收件边界，Agent/Session 不是

每条 Message 精确发给一个 `principal://<id>`。同一 principal 签发的不同 Hand credential、不同 Provider 和
不同 Session 看到相同 Inbox。Message 不含 `agent_ref`、`provider_ref`、`session_id`、`run_id`、`handler_ref`
或 `claimed_by`。

第一份稳定合同不支持 Team broadcast。若未来需要多人广播，应单独定义受众、每人 disposition 和完成政策，
不能把一个含糊的 `team://...` 塞进当前模型。

确定性系统 Producer 的收件人由部署在 composition boundary 显式绑定为
`OC_MESSAGE_RECIPIENT_REF=principal://<id>`。Account 的 `owner` role 只表达授权，不表达 Inbox 路由；即使存在
多个 active owner，系统也不得根据排序、最近登录或任意“主 owner”规则猜测收件人。绑定值在每次 publish 时仍由
Account principal directory 验证为 active。

## 3. Authority 与依赖方向

### 3.1 Message 拥有

- `producer_id + source_event_key` 是否已被幂等接纳；
- 消息的 canonical 内容摘要和不可变来源引用；
- `open / resolved / withdrawn` 生命周期及 revision；
- 当前 principal 的 `unread / read / snoozed / acknowledged` 收件处置；
- 接纳、解决和处置命令的幂等结果；
- metadata-only Audit/notification 触发所需的提交事实。

### 3.2 Message 不拥有

- `subject_refs` 指向对象的业务状态；
- Cockpit URL、按钮、页面层级或 Workbench deep link；
- Session 存在性、运行状态、pending question 或 transcript；
- Message 被哪一个 Agent/Session 查看或“负责”；
- 源系统日志、正文、文件、终端输出、token usage 或完整异常；
- 外部 IM 的收发回执；后者属于 Information Outbox 或相应 transport owner。

### 3.3 允许的依赖

```text
Automation / Project / Operations / Notebook / Information
       └── MessageAPI bound Producer port (command)

Cockpit HTTP adapter ── MessageAPI (query/command)
Message Contexture Tool ── MessageAPI (query/command)
Notifications observer ◄── committed Message event
```

Message Domain 不得依赖 Assistant/Resident Chat、Hands Provider、Automation runtime、Cockpit、Hermes、Omnigent
或任何 Session Repository。源 Domain 可以发布和解决 Message；Message 不能反向读取源 Repository 来猜当前状态。

## 4. 稳定引用与领域模型

### 4.1 Canonical 引用

唯一 Message 引用为：

```text
message://msg_<24-lowercase-hex>
```

API 参数可以接收 `message_id`，但所有响应和跨域关联必须返回完整 canonical ref。终局不保留
`message://founder-signal/...`、`fs_*` 或其他 Provider/页面相关引用别名。

### 4.2 Message

规范形状：

```json
{
  "schema": "oc.message/1",
  "message_id": "msg_01k5p6...",
  "ref": "message://msg_01k5p6...",
  "recipient_ref": "principal://carter",
  "producer_id": "automation.prefect",
  "source_event_key": "attempt:pat_123:elicitation:el_9",
  "message_type": "automation.hitl.waiting",
  "kind": "action_required",
  "priority": "urgent",
  "summary": "自动任务正在等待回答",
  "instruction": "读取当前问题并回答，或停止这次执行。",
  "subject_refs": [
    "project://one-creator",
    "kanban://one-creator/_work/42",
    "automation://attempt/pat_123",
    "session://omnigent/session_abc"
  ],
  "evidence_refs": ["automation://attempt/pat_123"],
  "completion_policy": "source",
  "state": "open",
  "occurred_at": "2026-09-21T10:00:00Z",
  "received_at": "2026-09-21T10:00:01Z",
  "resolved_at": null,
  "revision": 1
}
```

字段规则：

- `producer_id + source_event_key` 全局唯一；同键同载荷幂等，同键异载荷冲突；
- `recipient_ref` 创建后不可变，且必须是 Account 已知 principal；
- `message_type` 必须来自该 Producer 的注册目录，调用方不能自报 Producer、类型或优先级；
- `kind` 固定为 `action_required | update`；
- `priority` 固定为 `urgent | high | normal | low`；
- `summary` 与 `instruction` 有严格字符/字节上限，不承载源正文；
- `subject_refs`、`evidence_refs` 只允许登记过的 typed ref scheme，去重且有数量上限；
- 不保存 `action_ref.href`。Cockpit 根据 typed ref 构造页面入口；Agent 根据 ref 打开对应 MCP Domain；
- `revision` 对所有生命周期写执行 CAS；
- 对不可变载荷计算 digest，防止 Producer 用同一 source key 改写历史。

### 4.3 MessageDisposition

规范形状：

```json
{
  "schema": "oc.message-disposition/1",
  "message_ref": "message://msg_01k5p6...",
  "principal_ref": "principal://carter",
  "read_at": "2026-09-21T10:02:00Z",
  "snoozed_until": null,
  "acknowledged_at": null,
  "updated_at": "2026-09-21T10:02:00Z",
  "revision": 2
}
```

约束：

- disposition 只能由 Message 的 `recipient_ref` 修改；
- `get-message` 是纯读取，不能隐式把 unread 改成 read；
- snooze 必须带未来时间，到期后的有效状态由时间戳确定性推导，不靠定时写回；
- acknowledge 只允许 `completion_policy=acknowledge`；
- `completion_policy=source` 的 acknowledge 不得把 Message 或源事实伪装成已完成；
- disposition 只影响该 principal 的 Inbox 呈现，不改 `subject_refs` 的业务状态。

## 5. 状态机

### 5.1 Message 生命周期

```text
                 source owner resolves
open ─────────────────────────────────────► resolved
  │
  └──────── producer withdraws ───────────► withdrawn
```

- `open`：通信事项仍有效；
- `resolved`：源 owner 已证明事项解决，或 `completion_policy=acknowledge` 的唯一收件人已确认；
- `withdrawn`：Producer 证明原投递无效，不等同业务成功；
- 终态不重新打开。新一轮源事件必须用新的 `source_event_key` 产生新 Message；
- Agent、Cockpit 和通知 transport 都不能直接执行 source resolve。

### 5.2 收件处置

Disposition 不保存互斥状态枚举，而保存 `read_at / snoozed_until / acknowledged_at` 三个独立事实。查询按以下
优先级推导有效视图：已 acknowledge；未来时间内 snoozed；已有 `read_at` 则 read；否则 unread。这样 snooze
到期无需定时写回，也不会丢失此前是否已读。snooze 不阻止 Producer resolve；源 Message 进入终态后，Inbox
查询无论 disposition 为何都应显示其真实终态，客户端可以选择是否展示历史。

## 6. Application Contract

### 6.1 Human/Agent 共用查询

```python
list_messages(state, kind, priority, cursor, limit) -> MessagePage
get_message(message_ref) -> MessageView
```

`MessageView` 由同一个 Application assembler 产生，包含 Message 和当前 principal 的 disposition。HTTP 与 MCP
只做 transport shape 转换，不各自重写排序、过滤或授权。

默认列表语义：

1. 只返回当前 principal 的 Message；
2. 默认 `state=open`；
3. snoozed 且未到期的行默认排除，可显式查询；
4. `urgent > high > normal > low`，同优先级按 `occurred_at DESC, message_id ASC`；
5. cursor 绑定过滤条件，不能跨 principal 或过滤器重放。

### 6.2 Human/Agent 共用命令

```python
mark_read(message_ref, expected_revision, idempotency_key)
snooze(message_ref, until, expected_revision, idempotency_key)
acknowledge(message_ref, expected_revision, idempotency_key)
```

所有命令必须：

- 重新认证当前 principal 并验证 recipient；
- 使用 Message/Disposition revision CAS；
- 使用 `(principal_ref, idempotency_key)` 生成稳定 receipt；
- 返回更新后的 `MessageView`，客户端不得本地模拟状态；
- 写 metadata-only Audit，不记录 summary、instruction 或源正文。

### 6.3 Producer Port

```python
publish(source_event_key, recipient_ref, message_type, summary,
        instruction, subject_refs, evidence_refs, occurred_at)
resolve(source_event_key, resolved_at)
withdraw(source_event_key, withdrawn_at, reason_code)
```

Producer 通过 composition-bound port 获得固定 `producer_id` 和允许的 `message_type`。公开 HTTP/MCP 请求不能上传
或冒充 `producer_id`。是否将来允许 Agent 主动投递另一条 Inbox Message，是独立产品用例；当前不暴露通用
`publish-message` Tool 不是历史兼容妥协，而是防止 Message 退化为无约束聊天或自报优先级渠道的领域规则。

## 7. Runtime MCP

### 7.1 根 Role

Contexture Runtime Application 增加同级根 Role：

```text
message
├── list-messages            read-only
├── get-message              read-only
├── mark-message-read        command
├── snooze-message           command
└── acknowledge-message      command
```

不增加第二个 Inbox Resource；上述五个 Tool 就是稳定合同，避免同一查询再形成一套 Resource 入口、缓存或目录。

### 7.2 Role 指令

Role 必须告诉所有 Agent：

1. Message 是当前 principal 的持久注意力，不是 Session turn；
2. 在当前 Session 主动读取并处理，不创建或寻找另一个 Session；
3. 先 `get-message`，再按 `subject_refs` 打开对应 owner Domain；
4. 不根据 summary 猜源状态，不把点击、已读或工具成功等同于业务解决；
5. 写动作后重读源 owner 和 Message；
6. 不为完成当前对话的普通任务而枚举 Inbox 或把工作递归委派到远程 Session。

### 7.3 不存在的能力

Message MCP 不提供：

- subscribe/watch/wake-session；
- send-to-session、append-turn 或 create-session；
- claim/assign-to-agent/handler heartbeat；
- transcript、progress、pending question；
- 任意 Producer publish；
- 跨 principal Inbox 查询。

## 8. Human HTTP 与 Cockpit

### 8.1 OC App Human HTTP

显式路由：

```text
GET  /v1/messages
GET  /v1/messages/{message_id}
POST /v1/messages/{message_id}/read
POST /v1/messages/{message_id}/snooze
POST /v1/messages/{message_id}/acknowledge
```

路由只映射到 Message Application。浏览器不能指定 Python channel、recipient、producer 或任意 operation。
路径参数、cursor、时间、revision 和 idempotency key 均有闭集/长度限制。

### 8.2 Panel/BFF

Panel 提供一一对应的 `/api/messages` relay，只负责：

- 转发当前 Account session credential；
- 收窄 path、query、body 和响应大小；
- 投影稳定 HTTP 错误；
- 不拼装业务状态、不缓存 Message、不扫描其他 Domain。

`/api/overview` 不再读取或合并 Message。首页若需要摘要，调用 Message list 的专用有界 query；消息一级页面始终
直接使用 Message API。

### 8.3 PC/Phone 共用前端合同

桌面和移动端共用一个 `message.api`、DTO、query key、排序和 mutation。两端可以采用不同布局，但不能存在
Desktop Message 与 Mobile Message 两套后端或状态机。

点击“处理消息”只在 URL/内存 UI state 中选择 canonical `message_ref` 并导航到聊天。此动作：

- 不调用 Message mutation；
- 不创建 Hermes turn；
- 不修改 transcript；
- 不预取或嵌入源业务正文；
- 不把 Message 标记为完成。

只有用户随后真正发送文字或语音，ref 才作为该用户 turn 的 opaque context ref 进入当前 Hermes Session。

## 9. Resident Chat Gateway

### 9.1 它是接口，不是业务 Domain

当前 Assistant facade 的终局名称和职责应收敛为 Resident Chat Gateway。它负责：

- Cockpit principal 到 Resident Provider 调用的认证映射；
- Hermes native Session/run/SSE/approval/clarification/stop；
- 当前 principal 对 Provider run 的 ownership 验证；
- 有界、opaque 的 `context_refs` 随真实用户 turn 传递。

它不负责：

- Message list/get/authorize/resolve；
- 把 Message 预解析为 Task/Attempt/Session；
- 生成 `site_refs` 或调用 execution control；
- 为 Hermes 编译比其他 Agent 更多的业务上下文；
- 保存 Session、transcript 或业务状态。

实现布局不应把 Resident Chat 宣称为 owner Domain。它应作为 Cockpit/Provider integration application seam 存在；
即使因现有模块化单体结构暂时保留类名，终局 active architecture 和 module gate 中也不能把 `assistant` 列作业务
authority。

### 9.2 Hermes 处理 Message 的唯一正确路径

当真实用户 turn 带 `message://msg_...` 时：

1. Gateway 只验证 ref 形状和数量，不读取 Message；
2. Gateway 把 opaque ref 随该 turn 交给 Hermes；
3. Hermes 调用 `message/get-message`，由 Message Application 完成真正授权；
4. Hermes 根据返回的 `subject_refs` 调用 Work/Project/Hands 等 MCP；
5. 处理后重新读取源事实与 Message；
6. 若源事件尚未解决，必须如实报告仍为 open。

Codex、Claude 或 Omnigent 中的当前 Session 从用户指令或 `list-messages` 开始，之后走完全相同的 3–6 步。

## 10. Session 零耦合与 Pull-only 不变量

以下是不允许降级的架构硬门：

1. Message schema、Repository、Application 和 Tool 输入输出中不得出现 Session/run/turn handler 字段；
2. `publish/resolve/withdraw/list/get/disposition` 不得调用任何 Agent Provider；
3. 新 Message 提交前后，Provider Session 数量、状态和 transcript 必须不变；
4. MCP Server 不因 Message commit 主动向模型上下文发送内容；
5. 当前 Session 只有显式 tool invocation 的结果可以包含 Message 正文；
6. Browser push、邮件或 IM 提醒只能携带 Message ref/有界摘要，属于提交后的 secondary transport；
7. 通知点击只打开 Cockpit Message/Chat surface，不能自动提交 Agent turn；
8. scheduler 可以启动一个明确的新计划任务，但不能伪装成 Message 自动注入现有 Session。

## 11. 并发与“无主平级”

同一 principal 的多个 Session 可以同时读取一条 Message。Message 不通过 claim 或 handler lease 选择“主人”。
并发安全由两层保证：

- Message disposition 使用 revision CAS 和 idempotency key；
- 真正业务写入由源 owner 的 revision、幂等、审批和不变量保护。

若两个 Agent 同时尝试处理，后到者必须读取到当前 owner truth，并根据 conflict/no-op receipt 停止或重新判断。
不得为了避免并发而引入 master Agent、中央 dispatcher、Agent 优先级或隐式 Session 归属。

## 12. 存储与审计

终局 Object DB 只保留：

```text
message
message_disposition
message_command_receipt
```

`message` 使用 `(producer_id, source_event_key)` 唯一约束；`message_disposition` 使用
`(message_id, principal_ref)` 唯一约束。Repository 必须在单事务内完成状态/CAS/receipt 更新。

Audit 只记录 actor、operation、message ref、revision、outcome、timestamp 和 receipt ref；不得记录 summary、
instruction、subject payload、Session transcript 或 Provider credential。通知在 Message commit 后 best-effort 触发，
失败不能回滚已提交 Message，也不能建立第二份投递权威。

终局 schema 不保留 `founder_signal` 表或 Account-owned Cockpit triage。一次性迁移与离线备份属于部署证据，
不是运行时兼容层。

## 13. 权限与安全

- Message read/write 始终从 invocation principal 得出，客户端不能传 recipient 覆盖当前身份；
- Runtime MCP Hand credential 与 Human Account credential 对同一 principal 得到相同业务可见性；
- 任何有效 authenticated principal 都可读取和处置自己的 Inbox，不另设 `message.use` 功能开关，也不能用
  `founder=True` 硬编码代替 recipient 授权；
- Message ref 不是 bearer capability；知道 ref 仍需通过 Application 授权；
- Producer identity 在 composition root 绑定，跨进程 Producer 使用专用 credential 和固定 command adapter；
- 错误区分 unauthorized、not-found、conflict、invalid、unavailable，不通过差异泄漏其他 principal 的 Message；
- summary/instruction/tool output 按不可信文本渲染，不执行 HTML；
- 所有正文、ref 数量、JSON body、cursor 和 page size 有硬上限。

## 14. 失败语义

| 故障 | 正确行为 |
|---|---|
| Message store 不可用 | HTTP/MCP 返回 unavailable；Cockpit 不显示“没有消息” |
| 源 Domain 不可用 | Message 仍可读取；Agent报告源事实不可确认，不擅自 resolve |
| Resident Hermes 不可用 | Cockpit Inbox 仍可读和处置；其他 Agent MCP 不受影响 |
| MCP 不可用 | Hermes/其他 Agent 不能猜消息内容；Cockpit Human API 仍可读 |
| Notification 失败 | Message 已提交且仍可 Pull；记录 delivery failure，不回滚 |
| revision 冲突 | 返回当前 revision/稳定 conflict；客户端重新读取 |
| 同源重复 publish | 同载荷返回原 Message；异载荷拒绝并告警 |
| Session 中断 | Message 状态不变；恢复或换任意 Session 后可重新 Pull |

## 15. 终局删除清单

以下内容不得以“兼容”名义留在 active runtime：

- `founder_communication` owner Module 和 capability/doc 声明；
- `FounderSignal`、`FounderSignalSink`、`founder_signal` 表；
- `/v1/founder-signals`、`/v1/founder-signal`；
- `message://founder-signal/...`；
- Panel 的 `founder-signals.ts` 和 `/api/overview` 消息拼装；
- Account-owned `cockpit-triage` 作为 Message 收件状态；
- RuntimeCenter 的 `message_getter` 和 message-ref 特判；
- Assistant 的 Message 预解析、`resolved_refs/site_refs` 注入；
- 文档中“Resident 是唯一能处理消息的 Agent”或“Agent 不可发现 Message”的陈述；
- module/role map 中把 Assistant 列作业务 authority 的声明。

Git 历史、一次性 migration 和历史 ADR 可以保留旧名称作为事实记录；它们不能进入当前接口、生成物或运行分支。

## 16. 完成判据

只有同时满足以下条件，才能宣称终局完成：

1. `message` 是 Runtime MCP 根 Role，并由 capability/role-map/gate 证明；
2. 同一 principal 经 HTTP 与 MCP 读取的 Message、排序、授权和状态一致；
3. PC/Phone 共用 Message API，`/api/overview` 不再拼 Message；
4. Hermes 和至少一种非 Hermes Hand 用相同 Message MCP 完成同一条测试 Message；
5. Resident Chat Gateway 只传 opaque ref，Hermes 的第一次业务读取是 `message/get-message`；
6. 发布 Message 的集成测试证明所有 Provider Session 和 transcript 零变化；
7. source-resolved Message 不能由 Agent/Cockpit 直接关闭；
8. 并发处置与下游业务写通过 CAS/idempotency 测试；
9. current design、ADR、Role Map、capability manifest、data authority 和运维文档全部对齐；
10. 终局删除清单在 active code/config/generated artifacts 中零命中。
