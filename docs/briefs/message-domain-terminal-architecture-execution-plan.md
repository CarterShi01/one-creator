---
doc: plan
title: "Message Domain 终局架构执行计划"
status: implemented
owner: architect
created: "2026-09-21"
summary: "以可验证纵向切片建立 Message owner Domain、MCP/HTTP 双接口和 Agent 平级处理链，原子迁移 FounderSignal 后彻底删除旧 authority 与 Resident 特权路径。"
design_ref: message-domain-terminal-architecture-design.md
related:
  - ../adr/0142-principal-message-domain-and-session-pull-only-processing.md
  - ../adr/0134-founder-communication-bus-v1.md
  - founder-communication-bus-v1-implementation-plan.md
  - conversation-first-execution-control-detailed-design.md
  - cockpit-resident-hermes-assistant-implementation-plan.md
---

# Message Domain 终局架构执行计划

> 状态：W0–W7、生产 Object DB 原子迁移、真实 Provider 验收和观察窗口均已完成。
> [生产切换证据](../evidence/message-domain-production-cutover-2026-09-22.md)记录备份、迁移摘要、发布回执、
> API/MCP journey 与 Session 零注入实测。实现没有发布双 authority、长期旧 URI alias 或双写模式；历史
> schema 只存在于一次性原子迁移输入中，生产当前表已删除该输入。

## 0. 完成定义

本项目不是“给 FounderSignal 加几个 MCP Tool”，而是完成以下终态转换：

```text
Founder-only Signal + Cockpit projection + Resident special resolver
                              │
                              ▼
principal-addressed Message owner Domain
  + one Application contract
  + Human HTTP
  + Runtime MCP
  + current Session pull-only handling
  + Resident Chat as interface-only gateway
```

完成时必须同时满足：

- active owner Module 名为 `message`，不再是 `founder_communication`；
- active Object DB schema 不再有 `founder_signal` 或 Account `cockpit-triage` Message truth；
- active HTTP/MCP/ref 只使用 Message canonical contract；
- Hermes 与其他 Agent 通过相同 Message MCP 处理；
- Message 与所有 Provider Session 零依赖、零主动注入；
- 旧代码、旧生成物、旧 canonical design 在同一项目内完成删除或改写。

## 1. 实施纪律

1. 先写失败测试和合同，再写实现；每个 Wave 结束必须有独立可重复 Gate。
2. Module API 是唯一业务入口；HTTP 和 Contexture Tool 不互相代理。
3. 不以 Panel projection、Role instructions 或 UI 隐藏代替 Domain 授权和状态机。
4. 不双写 `founder_signal` 与 `message`；切换前旧链路工作，切换后新链路工作。
5. 数据迁移在维护窗口一次完成；旧库备份只用于灾难恢复，不作为运行时读取 fallback。
6. 不保留旧 HTTP endpoint、旧 ref alias 或旧 schema decoder 作为终局兼容层。
7. 不修改上游 Hermes/Omnigent 数据库，不复制 transcript，不引入 Conversation authority。
8. 每次 destructive schema 操作前导出、校验精确目标和恢复材料；不得对宽目录或未解析变量执行删除。
9. 每阶段只修改计划内文件，保留 worktree 中无关用户变更。
10. canonical `docs/design/` 只在相应代码已经落地且 Gate 通过后更新，不能提前宣布当前事实。

## 2. Wave 总览

| Wave | 结果 | 退出 Gate |
|---|---|---|
| W0 | 决策、基线和负向门禁冻结 | ADR/测试明确拒绝旧终态和 Session 注入 |
| W1 | Message Domain 核心与新存储 | 纯 Domain/Application/Repository 测试通过 |
| W2 | Human HTTP 与 Runtime MCP 双接口 | 同 principal parity、跨 principal 隔离通过 |
| W3 | Producer 与历史数据原子切换 | 无双写、行数/digest/状态对账通过 |
| W4 | Cockpit PC/Phone 迁到 Message API | 两端同 query/mutation，overview 不拼消息 |
| W5 | Resident Chat 去业务特权 | Hermes 首次读取经 Message MCP，opaque ref only |
| W6 | 旧 authority 与兼容路径彻底删除 | active tree/generated artifacts 旧标识零命中 |
| W7 | 全链路、部署、恢复与文档收口 | 离线/真实 Provider/迁移演练/文档 Gate 全绿 |

## 3. W0：决策、基线与保护性测试

### 3.1 决策记录

- 新增 ADR，正式取代 ADR-0134 中以下裁定：
  - Founder-only read；
  - 无 Agent Role/Tool；
  - `FounderSignal` 为终局公开模型；
- ADR 同时修订 `conversation-first-execution-control-detailed-design.md` 中“不新增 owner Module”和
  Assistant 服务端预解析 Message/Site 的约束；
- 明确 ADR-0120 的三条使用线继续成立，但 Resident 的特殊性只剩常驻 Cockpit chat surface。

### 3.2 基线盘点

在任何 schema/code 改动前记录：

- `founder_signal` 总数、按 state/type/producer 分组计数和 payload digest；
- Account `cockpit-triage` 中仍指向现存 Signal 的处置数量；
- 所有 Producer、resolve 调用点、HTTP 路由、Panel projection、Message ref 构造点；
- `runtime_center.message_getter`、Assistant context resolver 和 Hands Role 的 Message 特判；
- 当前 Runtime MCP Role/Tool 数、capability manifest digest、Role Map digest；
- 当前 PC/Phone 消息与聊天 E2E 基线；
- Hermes、Omnigent 和其他已安装 Hand 的 MCP credential/surface 差异。

盘点产物写入测试 fixture 或迁移报告，不把生产正文写入 Git。

### 3.3 先加负向测试

新增会在实现前失败的约束：

- Message publish 不能调用 Session Provider；
- Message model/API schema 禁止 `session_id/run_id/agent_ref/handler_ref/claimed_by`；
- Contexture root 必须出现 `message`；
- HTTP 与 MCP 对同一 actor 的 fixture 结果必须相同；
- forged recipient/ref 不能读取别人的 Message；
- source completion 不能由普通 actor 调用；
- Resident Gateway 不得返回 `resolved_refs/site_refs`；
- RuntimeCenter 不得识别 Message ref；
- Cockpit 点击“处理”但不发送 turn 时，Provider transcript 不变。

### 3.4 Gate W0

- 新 ADR 通过 ADR validator/index；
- 设计与执行文档互链且没有把 proposed 写进 current design；
- 基线测试结果已记录，失败有明确归属；
- 保护性测试能够准确红在尚未实现的目标，而不是因 fixture 无关错误失败。

## 4. W1：Message Domain 核心

### 4.1 目标布局

新增：

```text
oc_app/modules/message/
├── api/
│   └── facade.py
├── application/
│   ├── service.py
│   └── ports.py
├── domain/
│   ├── model.py
│   ├── policies.py
│   └── catalog.py
└── adapters/
    └── objectdb_repository.py

oc_app/capabilities/message/
├── domain.yaml
├── role.py
└── __init__.py
```

同时更新 owner-module layout gate，但在 W3 切换前不把旧 Module 从运行 composition 删除。

### 4.2 Domain 实现

实现并纯测：

- canonical Message/ref/id 生成与解析；
- recipient principal 校验；
- Producer/type catalog 和固定 kind/priority/completion policy；
- summary/instruction/ref 数量及字节上限；
- immutable payload digest；
- `open -> resolved|withdrawn` 状态机；
- disposition 状态机和 snooze 有效视图；
- revision CAS；
- source identity 幂等与同键异载荷 conflict；
- 终态不可 reopen；
- response shaping 不泄漏内部 source command 数据。

### 4.3 Repository 与 schema

在 Object DB schema 增加：

```text
message
message_disposition
message_command_receipt
```

关键约束：

- `UNIQUE(producer_id, source_event_key)`；
- `UNIQUE(message_id)`；
- `UNIQUE(message_id, principal_ref)`；
- 所有 doc 与索引列在同一事务写入；
- cursor 排序字段有覆盖索引；
- receipt 与命令结果原子提交；
- Repository 读写只接受 Domain 已规范化对象。

### 4.4 Application

实现：

- actor 从 invocation context 获得，不接受请求体 recipient override；
- list/get/read/snooze/acknowledge；
- bound Producer publish/resolve/withdraw；
- Account principal existence port；
- metadata-only Audit sink；
- after-commit Notification observer；
- HTTP/MCP 共用 `MessageView` assembler。

### 4.5 Gate W1

至少覆盖：

- happy path 和每条状态边；
- 重复 publish 同载荷/异载荷；
- source resolve 与 actor acknowledge 权限差异；
- snooze 到期的纯查询推导；
- cursor 稳定性和过滤器绑定；
- CAS/幂等并发；
- transaction rollback；
- Audit/Notification 不包含正文；
- Notification 失败不回滚 Message；
- fake Session provider 注入后调用次数恒为零。

## 5. W2：Runtime MCP 与 Human HTTP

### 5.1 Contexture MessageRole

实现五个 Tool：

- `message/list-messages`；
- `message/get-message`；
- `message/mark-message-read`；
- `message/snooze-message`；
- `message/acknowledge-message`。

将 `MessageRole` 加入 Runtime Contexture roots；不增加重复的 Inbox Resource。Tool 只调用
`services(self).message_api`，不得访问 Repository 或其他 Module。

同步：

- `oc_app/capabilities/message/domain.yaml`；
- capability/dependency contracts；
- Contexture inspect snapshot；
- MCP Role Map 和 Cockpit architecture projection；
- Distribution capability manifest；
- MCP auth/surface ceiling tests。

### 5.2 Human HTTP

新增显式 Message 路由与 path adapter。GET 保持只读；命令 body 只接受 revision、idempotency key 和 snooze time。
错误稳定映射：

- 401 未认证；
- 403 缺 Message capability；
- 404 不存在或不可见；
- 409 revision/idempotency conflict；
- 422 shape/state invalid；
- 503 store/dependency unavailable。

### 5.3 Parity Gate

使用同一 Application fixture 和两个 transport harness 证明：

- 同 principal 的 list/get 内容、顺序、cursor、revision 一致；
- read/snooze/ack 的最终 MessageView 一致；
- HTTP 与 MCP 都不能覆盖 recipient/producer；
- principal A 对 B 的 ref 得到一致的非泄漏错误；
- MCP read-only 标记和 HTTP GET 无写入；
- Tool schema 没有 Session/Provider 字段；
- Contexture cold root 只披露 Role，不预读 Inbox 正文。

## 6. W3：Producer、数据与 authority 原子切换

### 6.1 Producer 迁移

逐一把现有确定性 Reporter 改为 composition-bound `MessageSink`：

- Automation HITL/blocked/completed/unroutable；
- Project knowledge promotion；
- Operations health/learning observability；
- Notebook backlog；
- Idea Factory 固定 machine command；
- 盘点发现的其他注册 Producer。

每个 Producer 在 Message catalog 中固定：producer id、message type、kind、priority、completion policy、
recipient resolver 和允许的 subject/evidence ref scheme。Producer 请求不能上传这些政策字段。

### 6.2 一次性数据迁移

编写独立、可 dry-run、可重复检查但只执行一次 commit 的 migration：

1. 只读检查当前 schema/version；
2. 由维护者显式指定一个 active Account owner `recipient_ref` 并生成迁移 manifest；不得因存在多个 owner 而猜测；
3. 将每条 `fs_<digest>` 确定性映射为新的 `msg_<id>`；
4. 将 severity/group/mode 映射到注册后的 priority/kind/type；
5. 丢弃 `action_ref.href`；旧 evidence 若不是 typed ref，则确定性提升最后一个合法 subject ref，subject 也无法转换时
   fail closed 并列入人工清单；
6. 将 source state/revision/timestamps 写入 `message`；
7. 将 Account triage 转成 `message_disposition`；
8. 对账行数、分组计数、源唯一键、payload digest 和 open/resolved 状态；
9. 输出不含正文的 migration receipt。

旧 `action_ref.href` 不进入新模型。迁移器不能为了保住无法解释的旧链接而引入 legacy ref 字段。

### 6.3 切换程序

生产切换使用明确维护窗口：

1. 停止会发布/解决 Message 的 worker 和隔离 Producer；
2. 导出加密数据库备份并验证可读；
3. 记录旧表最终 waterline/digest；
4. 执行 migration dry-run，要求零 unresolved row；
5. 以显式 `--recipient-ref principal://<id> --commit` 在同一个 Storage migration lock 和 SQL 事务中注入迁移意图并
   执行 commit；
6. 部署只写新 Message 的 Producer/composition；
7. 启动服务并运行 list/get/publish/resolve smoke；
8. 启动 worker；
9. 观察无旧表写入、无重复 Message、通知正常。

开发分支可以暂时同时含两套代码供迁移器读取，但任何可发布 revision 不能双写、fallback 读或同时暴露两套 API。

### 6.4 Gate W3

- 所有 Producer contract test 通过；
- migration fixture 覆盖每种旧 Signal 类型和 triage 状态；
- dry-run/commit 后行数、状态、源键和 digest 对账；
- commit 重跑安全拒绝或返回 already-migrated，不重复写；
- 新 publish/resolve 只触及 Message tables；
- maintenance window 中不存在 lost update；
- 新 Message publish 前后所有 Provider Session fixture 完全相同。

## 7. W4：Cockpit PC/Phone 统一接入

### 7.1 Panel

新增独立 `messages.ts` relay/shape contract，删除消息对 overview assembler 的依赖。Panel 不把 Message 转成另一套
`FounderSignalProjection`；只做字段白名单与 transport error 投影。

### 7.2 Shared Web contract

新增或收敛为：

```text
cockpit/contract/message.ts
cockpit/web-next/src/query/message.api.ts
cockpit/web-next/src/query/message.queries.ts
```

Desktop Today/Message surface 与 MobileMessagesSurface 消费相同 DTO、query key 和 mutation。UI 可分别决定密度，
但排序、状态和错误边界来自服务端。

### 7.3 “处理消息”交互

- 使用 canonical `message://msg_...`；
- 点击只写 route/ephemeral pending context 并进入 Chat；
- pending context 不写 Message disposition；
- 用户发出真实 turn 前不调用 Assistant/Resident Provider；
- turn 发出后也不自动 acknowledge；
- 处理完成后 invalidate Message query 并重新读取真实源状态。

### 7.4 Gate W4

- PC/Phone fixture 来自同一 Message API；
- loading/empty/unavailable/partial 明确，503 不显示为空 Inbox；
- list pagination、snooze、ack、source-resolved 状态 E2E；
- 点击处理后、发送前，网络日志无 `/assistant/turns`；
- 点击处理后、发送前，Hermes Session/transcript fixture 零变化；
- `/api/overview` response/source 中不再包含 Message 拼装；
- 前端无 `FounderSignal`、`founder_communication`、旧 Message ref。

## 8. W5：Resident Chat 去业务特权

### 8.1 Gateway contract

将 Assistant 的 Message 特殊上下文收敛为通用 opaque `context_refs`：

- 只接受已登记 typed ref scheme、数量和长度；
- 不调用 RuntimeCenter/Message/Hands 来展开 ref；
- Provider metadata/prompt envelope 只包含原始 ref；
- 不产生 `resolved_refs`、`site_refs` 或源摘要；
- forged ref 不泄漏任何业务内容，最终由相应 MCP Application 授权。

### 8.2 Hermes instructions

Resident 指令改为：收到 `message://...` 时先打开 `message` Role 并调用 `get-message`，然后按返回 ref 进入 owner
Domain。删除“先 hands/execution-control/get-execution-site”这种基于 Assistant 预解析 site 的特殊路径。

### 8.3 移除跨域耦合

- 删除 `RuntimeCenter.message_getter`；
- 删除 `resolve_control_context` 对 Message ref 的识别；
- Hands execution-control 只接受其拥有/协调的明确 ref；
- Assistant/Resident Gateway 不依赖 MessageAPI；
- Message 不依赖 Assistant/Hands；
- 如果 `assistant` 仍物理存在于 `oc_app/modules`，完成接口层迁移并从 owner-module/authority 声明中移除。

### 8.4 Agent parity journey

用同一个测试 principal 和同一条 open Message 运行：

1. Cockpit → Hermes current Session；
2. Codex 或 Claude current Session；
3. 可用时再验证 Omnigent Hand。

三条路径都必须首先通过 `message/get-message` 获得正文和 refs，随后调用相同 owner Tool；不得有 Hermes-only
Message endpoint 或 server-resolved site。

### 8.5 Gate W5

- Provider wire capture 只出现 opaque message ref；
- Hermes MCP trace 的第一次业务读取为 `message/get-message`；
- 非 Hermes Hand trace 使用同一 Tool schema；
- 同 principal 返回相同 Message；
- 不同 principal 被一致拒绝；
- Message store unavailable 时 Hermes 不从 envelope/旧 context 猜内容；
- Assistant domain tests 不再断言 message/site resolution。

## 9. W6：删除旧 authority 和迁移脚手架

### 9.1 代码删除

删除：

- `oc_app/modules/founder_communication`；
- 旧 sink/repository/domain catalog/tests；
- 旧 internal command adapter 名称；
- 旧 HTTP routes；
- Panel `founder-signals.ts`；
- Account cockpit-triage Message 用例与存储字段；
- 旧 Message ref parser/constructor；
- Assistant/RuntimeCenter Message 展开逻辑；
- migration-only dual model reader。

### 9.2 Schema 删除

在已验证备份和新表 waterline 后，用精确 schema migration 删除：

- `founder_signal` 表及索引；
-只服务旧 triage 的 Account JSON/列/索引；
- 旧 migration marker 之外的运行时兼容数据。

删除前必须在 staging 从备份完整演练恢复；生产删除后回滚只能使用明确数据库恢复程序，不能让应用继续 fallback
读旧表。

### 9.3 声明和生成物

更新并重生成：

- module layout gate；
- owner matrix、facts、capabilities、dependencies；
- Runtime/Architecture Role Map；
- Distribution manifests/releases；
- deployment wire baseline；
- Cockpit architecture resource；
- system/infra generated views。

### 9.4 零命中 Gate

active code/config/generated artifacts 对下列模式必须零命中：

```text
FounderSignal
FounderCommunication
founder_communication
/v1/founder-signal
message://founder-signal
founder_signal
message_getter
```

允许命中范围仅限历史 ADR、Git history、一次性 migration 文件及其验证 fixture；允许清单必须逐文件显式维护，
不能用宽目录排除隐藏新回归。

## 10. W7：全链路、部署与文档收口

### 10.1 离线 Gate

- Message Domain/Application/Repository tests；
- HTTP adapter tests；
- Contexture compile/inspect/invoke tests；
- capability/dependency/module layout gates；
- Panel tests、Web unit/UI contract/a11y；
- migration dry-run/commit/recovery rehearsal；
- repository hygiene、comment hygiene、generated diff checks。

### 10.2 Provider 集成 Gate

- Message publish 不改变 Hermes/Omnigent Session inventory；
- Cockpit 点击处理但不发送不产生 Provider run；
- Hermes 真实 turn 通过 Message MCP 读取并处理；
- 至少一种非 Hermes Hand 通过同一 MCP 读取并处理；
- Session 中断后换另一个 Session 仍能 Pull 同一 open Message；
- source resolve 后两个 Agent 与 Cockpit 都观察到相同终态；
- Notifications 故障不影响 Inbox Pull。

### 10.3 生产迁移 Gate

- 维护窗口、负责人、备份路径、恢复命令和观察窗口明确；
- migration dry-run 零 unresolved row；
- 新旧计数/digest 对账签署；
- 新 API/MCP/Cockpit smoke 通过；
- worker 恢复后至少一条真实 Producer publish/resolve 完成；
- 观察窗口内无旧表写、无重复 source key、无 Message 导致 Session 变化；
- 只有满足退出条件后才执行 W6 schema drop。

### 10.4 Canonical design 收口

代码和部署事实成立后，再更新：

- `docs/design/20-modules/modules.md`；
- 用 `docs/design/20-modules/message.md` 取代 founder communication 章节；
- `docs/design/20-modules/information.md`；
- `docs/design/30-interfaces/http.md`、`mcp.md`、`mcp-role-map.md`、`cockpit.md`；
- `docs/design/40-runtime/runtime.md`、`integrations.md`；
- `docs/design/60-data/authorities.md`、`data.md`、`storage.md`；
- `docs/design/80-verification/*` 与 glossary；
- ADR/design 索引和顶层 docs 索引。

canonical 文档必须描述已落地事实，不保留“暂时兼容旧 FounderSignal”的目标叙述。

## 11. 建议测试矩阵

| 层 | 必测内容 |
|---|---|
| Domain | shape、catalog、状态机、不可 reopen、typed refs、payload digest |
| Repository | transaction、唯一键、CAS、cursor、receipt、rollback |
| Application | principal scope、Producer binding、处置政策、Audit/Notification |
| HTTP | auth、路径、body ceiling、错误、幂等、无任意 operation |
| MCP | disclosure、Tool schema/read_only、invoke、surface ceiling、无 Session 字段 |
| Cockpit | PC/Phone parity、错误边界、处理消息不自动 turn、mutation 后重读 |
| Resident | opaque ref、Message MCP first read、无 site pre-resolution |
| Other Hand | 同 credential scope、同 Tool/DTO、当前 Session 处理 |
| Migration | 每种旧类型、triage、invalid href、重跑、备份恢复、对账 |
| Architecture | dependency direction、authority matrix、旧标识零命中 |

## 12. 回滚原则

### W0–W2

尚未切生产 authority，可按提交回退；不得用回退理由把新接口接到旧 Repository 后发布。

### W3–W5

数据切换后的回滚单位是“应用 revision + 数据库备份”整体，不允许应用 fallback 读旧表或双写补偿。回滚前再次停止
Producer，保存失败现场和新表增量，按 runbook 恢复到切换前一致点。

### W6 之后

旧表已删除，只能从已验证备份恢复完整旧 revision。若恢复演练未通过，不得执行 schema drop。

任何回滚都不能：

- 删除或改写 Provider Session/Home；
- 把 Message 正文复制进 Audit/日志；
- 用手工 SQL 跳过 migration checksum；
- 保留一套未声明的长期兼容 endpoint。

## 13. 最终签署清单

- [x] ADR 已取代旧 Founder-only/no-Agent 决策。
- [x] Message owner Module、Domain、Application、Repository 完整。
- [x] Human HTTP 与 Runtime MCP parity 通过。
- [x] 所有 Producer 已切换且无双写。
- [x] 历史数据和 triage 已迁移、对账、备份、恢复演练。
- [x] Cockpit PC/Phone 共用 Message API。
- [x] 点击处理不自动创建 turn 或修改 Session。
- [x] Hermes 指令与离线契约要求通过 Message MCP 首次读取。
- [x] 非 Hermes MCP 客户端通过相同公开 wire 完成真实只读 journey。
- [x] Message publish/resolve 对 Provider Session fixture 零影响。
- [x] 旧 runtime authority、API、URI、生成物和特殊 resolver 已删除；旧表仅作为原子迁移输入后即删除。
- [x] current design、Role Map、capability manifest、data authority 已重生成并通过 Gate。
- [x] 生产观察窗口无重复、丢失、越权或 Session 注入。
