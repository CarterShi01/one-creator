# Founder Communication Bus V1 实施与旧逻辑退役计划

> 状态：V1 已实施；本文同时保留迁移审计与退役证据清单。
>
> 目标设计：[`founder-communication-bus-v1-detailed-design.md`](founder-communication-bus-v1-detailed-design.md)。
> 基线：`f10dba0c`。本计划先记录现状落点，再给出逐类迁移、验证和删除门；未通过对应删除门的旧逻辑不得
> 提前移除，通过后也不得以“兼容”名义永久保留。

## 实施结果（2026-09-06）

本 worktree 已完成 W1–W6 的仓库实现与自动验证：独立 Module、Object DB Inbox、Founder-only
Pull API、Idea Top3 typed machine command、Automation/Operations/Notebook 确定性 Producer、两套 Cockpit
投影以及旧生成器/直发 Lark 路径已切换并删除。详细证据见本文的退役矩阵与验收命令。

原计划中的 `shadow/prefer/only` 是生产滚动迁移手段，没有做成永久运行时 Policy 或 flag。
本次仓库变更在独立 worktree 中以合同测试、Producer 测试和两端构建作为切换门，因此最终代码只有
`only` 语义，不保留迁移脚手架。

W7 是合并后的部署与真实旅程验证，本 worktree 未执行生产发布，也不将本地 fake/合同测试冒充
真实 HITL、Idea Factory 或 host watchdog 收据。部署前必须把
`OC_FOUNDER_SIGNAL_PRODUCER_TOKEN` 配置成 `producer_id=idea_factory.daily` 的单用 Producer 凭证，然后按
§9 执行现场验收。

## 0. 实施纪律

1. owner truth 永不搬进 Founder Communication；只写摘要、ref 和通信生命周期；
2. GET/页面刷新绝不产生 Signal；Push 必须发生在源事件推进或独立确定性 reconciler；
3. Producer 身份由 composition 绑定；不接受浏览器、Agent 或任意 HTTP 调用方自报身份；
4. 先测试合同，再做影子写入，再切读，最后删除旧分支；
5. 一个 `signal_type` 一次迁移，不以“大爆炸替换”掩盖漏报；
6. 未知/不可达不是空；任何降级都要在 response source observation 中显式呈现；
7. Legacy 与 Next 是两个仍在运行的产品入口；ADR-0132 明确禁止本任务顺手退役 Legacy；
8. V1 不加入订阅、Policy、Chief of Staff、Agent Role/Tool 或通用远程 Push API；
9. 迁移 flag 只在迁移窗口存在，完成时删除；
10. 每一 Wave 都检查 worktree，只提交本任务文件，不覆盖并行修改。

## 1. 现状审计：消息从哪里来

### 1.1 共享读合同

`cockpit/contract/cockpit.ts:113` 定义 `Severity`、五类 `MessageGroup` 和 `MessageItem`。MessageItem 已经有
`summary/evidence_ref/action_ref/guide/resolution/origin`，很接近展示 DTO，但缺少明确 `mode`、`blocking`、
Producer、事件时间和结构化 subject refs。

`cockpit/contract/experience.ts:32` 把 `/api/overview` 定义为 request-time composition；
`CockpitOverview.messages` 是两个 Web 的公共输入。`ResourcePage.messages` 还被 Legacy 的 Area/Goal/Project/Infra
详情用于“相关活动”。

### 1.2 Authority request-time 生成器

`cockpit/panel/src/project.ts:339` 的 `buildMessages(reads)` 每次请求临时生成四类消息：

| 旧分支 | 输入 | 当前真实状态 | 处置 |
|---|---|---|---|
| `fromDecision` | `reads.decision_queue` | `assemble.ts:173` 恒写 `[]`，无真实上游 | 删除，不造假 Producer |
| `fromHealthRed` | Operations catalog 的 red component | 真实可触发 | 迁至 Operations 确定性 Reporter |
| `deadProbes` | `reads.cost._probes` | `assemble.ts:213` 恒写 `{}`，无真实上游 | 删除字段与生成器；保留 `cost` group 供未来真实源 |
| `notebookInbox` | Notebook metadata 中 `inbox/` 数量 ≥ 5 | 真实可触发 | 迁至 Notebook 确定性 Reporter |

同一文件还有隐性耦合：

- `buildAreas()`、`buildGoals()`、`buildProjects()` 从 Message 反推 attention；
- `resourcePageOf()` 通过 `evidence_ref.href.includes(...)` 猜对象关联；
- `createOptionsOf()` 也因为复用 `spaceParts()` 间接调用 Message 生成器。

当前真实 `decision_queue` 为空，所以 Project/Goal 从 Message 反推的主要路径事实上没有输入；Goal 自己的 horizon
过期/无项目 gap 仍是独立本地派生。迁移时应以 `subject_refs` 替代字符串猜测，并把纯 Space 投影与 Message
生成解耦，不能简单删除函数后让类型里残留假能力。

### 1.3 Automation request-time 生成器

`cockpit/panel/src/automation-today.ts:45` 同时查询 Task、Attempt、Session、Runner 和 Project policy，生成：

| 旧 id | 当前语义 | V1 目标 |
|---|---|---|
| `automation-waiting:*` | 自动 Session 等人 | `automation.hitl.waiting`，必须先迁 |
| `automation-failed:*` | Session failed | `automation.attempt.blocked` |
| `automation-running:*` | 正在执行，无需操作 | 删除；留在 Runtime Center |
| `automation-review:*` | Task 已 done，提示验收 | `automation.attempt.completed` update；不假造第二个 Task review 状态 |
| `automation-attempt-blocked:*` | Attempt outcome blocked | `automation.attempt.blocked`，与 failed 合并去重 |
| `automation-blocked:*` | 自动 Task blocked | 由产生 block 的自动化路径发布；一次性 reconcile 当前 open 状态 |
| `automation-unroutable:*` | ready Task 配置不足 | `automation.dispatch.unroutable`；先把异常字符串收成 reason code |

`cockpit/panel/src/server.ts:1156` 的 `/api/overview` 在基础 Authority 组装后，又调用 Runtime Center，再并发读取
`ready/blocked/running/done` 四列 Task，最后 append `automationTodayMessages()`。这使 Messages 的延迟和可用性
耦合到五个额外请求，也是 V1 必须删除的主要旧路径。

Automation 的可信事件点已经存在：

- `automation/application.py:229` 从 Omnigent `pending_elicitations` 判定 `waiting_human`；
- `hands/control/domain/model.py:73` 的 `RuntimeSessionView` 当前只保留 pending 数量，
  `hands/providers/omnigent/provider.py:406` 会丢掉 pending item 的稳定 ID；W2 必须补 opaque ref 投影；
- `automation/prefect_flows.py:105` 循环观察；
- `automation/prefect_flows.py:118` block 后 suspend；
- `automation/prefect_flows.py:198` 的 reconciler 在 elicitation 清除后 resume；
- `automation/runtime.py:113` 构造独立 Worker application，并与 OC App 共用 Object DB。

因此首个 Producer 应接在 Prefect orchestration 的状态推进点，不接在 Panel，也不让 Agent 调接口。

### 1.4 Personal triage

`oc_app/modules/account/adapters/users.py:480` 保存 account-scoped `done/snoozed`，最多 500 个 mark，snooze 两小时；
`oc_app/http_api/account.py:286` 提供 caller-bound endpoint；Panel 在 `server.ts:1246` 代理为 `/api/triage`。

这不是源解决状态，只是 Founder 的阅读状态，应保留。Legacy `cockpit/web/src/triage.ts` 还会按当前 message ids
prune；Next `today-surface.tsx` 读取同一服务。迁移只把 key 从旧生成 id 稳定到 `signal_id`，不新建 Attention
Policy，也不把 source resolve 塞进 Account。

### 1.5 两套 Cockpit 消费者

- Legacy：`cockpit/web/src/components/MessageDeck.tsx` 提供全部/等我拍板/该我知道/可忽略、来源过滤、queue、
  keyboard 和 triage；`attention.ts` 目前根据 severity/group 推断 actionability；Resource/Project 页面消费
  `ResourcePage.messages`。
- Next：`cockpit/web-next/src/surfaces/today/today-surface.tsx:97` 每 15 秒读取 overview/triage；目前用
  `action_ref + decision + severity` 推断“待我处理”，其余进入“状态更新”。
- ADR-0132 保持 `oc.enjoyapier.cloud` Legacy 与 `oc-next.enjoyapier.cloud` Next 并存，本任务不能只改 Next。

两套前端都通过 Panel 的同一 `CockpitOverview` 合同读 Signal。Next 的“外部消息”仍直接查询 Information
Event；这条完整来源工作面不被 Bus 替代。

### 1.6 Information 与 Object DB 可复用形状

`oc_app/modules/information/` 已提供本任务应复用的 Module 结构：纯 domain 规范化、Repository Protocol、
Application Service、API Protocol 和 Object DB Adapter。`information_event` 证明现有 Object DB 支持文档列、
查询索引、幂等冲突和 CAS。

`oc_app/platform/persistence/object_db.py:305` 是唯一连接入口，负责 WAL、FULL synchronous、foreign keys 和
`BEGIN IMMEDIATE`。FounderSignal 必须追加到同一 schema 初始化链，不能另建 SQLite 文件或让 Cockpit 落库。

### 1.7 Cockpit 之外的 Founder 消息出口

全仓静态审计找到三条实际或意图上的 Founder 直发旁路：

| 旧出口 | 运行状态 | 问题 | V1 处置 |
|---|---|---|---|
| `hermes/instances/cron/system_jobs/jobs.json` 的 `idea-top3-lark` → `oc_app/hosts/workers/idea_top3_lark.py` | `enabled: true`，每日 09:00 | 从 Idea Factory 拉 Top3 后直接调用 Lark transport；没有 Inbox、幂等收件轨迹或 Cockpit 可查记录 | 改为 `idea_factory.daily_top3` typed command；成功写 Inbox 后结束，不再直发正文 |
| `storage/storage-ops/learning_heartbeat.sh` | host cron 每日 09:30 | 异常时直接调用通用 Lark CLI；持续异常会按天重复，且 Founder Inbox 不知情 | 改为 `operations.learning_observability.stale` 条件 Reporter；恢复时 resolve |
| `ops/observe/doctor.py:357` | host cron 每日 10:00 试图告警 | 调用已经不存在的 `tools/notify/lark.py`，并吞掉 exception；当前路径会静默漏警 | 由 Operations Reporter 发布每个 critical red；删除失效 subprocess 与旧注释 |

这三条共同依赖/遗留的通用直发资产是：

- `substrate/tool_access/providers/lark/notification.py`；
- `oc_app/hosts/cli/lark_notification.py`；
- `oc_app/platform/notifications/__init__.py`，它仍 import 已不存在的 `.lark`，自身也是失效兼容壳；
- cron compose 中仅为 Idea Top3 注入的 `LARK_APP_ID/LARK_APP_SECRET/LARK_NOTIFY_CHAT_ID`。

迁完上述调用后，全仓重新确认没有真实消费者，再删除这些 Founder 直发资产及 cron credential 注入。Langbot 对
`LARK_NOTIFY_CHAT_ID` 的使用是 inbound group 过滤，不是 outbound Founder report，不能误删。

以下相邻通道明确不并入：

- `oc_app/modules/information/application/delivery.py` + `adapters/feishu_delivery.py` 是组织向外部对象回复的可靠
  Outbox，拥有 delivery receipt，不是内部向 Founder 上报；保留；
- `cockpit/web-next/src/platform/browser.ts` 的 `PlatformBridge.notify()` 当前没有调用点，只是平台能力接口；既不
  是 Producer，也不为本任务制造使用场景。

### 1.8 当前没有、且 V1 不该补的东西

- 没有 Founder Communication Module、表、Sink 或 GET API；
- 没有真实 decision queue source，也没有 cost probe source；
- 没有 Account attention policy；
- 没有 FounderSignal Role/Tool；
- 没有通用 Push HTTP；
- 没有 Chief of Staff 的 Candidate/handled/escalated 状态机。

这些“没有”是实施边界，不是遗漏清单。

## 2. 迁移总图

```text
W0 设计冻结与基线审计（本文）
 │
W1 Founder Communication Module + Object DB + internal Sink + founder-only GET
 │
W2 Automation HITL publish-before-suspend / resume-before-resolve
 │
W3 Panel shadow read + 两套 Web 合同改为 mode/blocking
 │
W4 迁移其余真实 Automation Signal，删除 overview 五请求 fan-out
 │
W5 迁移 Operations/Notebook/Idea digest，收掉 Lark 直发，删除 buildMessages 和失活合同
 │
W6 全量切读、去 flag/fixture/旧测试，更新 design canon
 │
W7 部署观察与最终退役证明
```

每个 Wave 可拆小提交，但删除门只按下面证据判断，不按“新代码已经存在”判断。

## 3. W1：核心 Module

### 3.1 新增文件

按详细设计 §3 创建 `oc_app/modules/founder_communication/`。`domain/model.py` 只用标准库；
`domain/catalog.py` 保存闭集类型定义。实现：

- `canonical_signal(command, producer_id, now)`；
- `resolved_signal(signal, now)`；
- Repository `put/get/resolve/list`；
- Application `publish/resolve/overview/get_signal`；
- `BoundFounderSignalSink`；
- `FounderCommunicationAPI` 与 Founder actor guard。

### 3.2 Object DB

在 `object_db.py` 增加 additive schema 和 export；Adapter 模仿 Information Repository，但冲突判断使用整个
immutable payload digest，不只比较 summary。测试显式覆盖两个连接并发提交、重复 resolve 和 cursor 稳定性。

### 3.3 Composition 与 HTTP

- `oc_app/bootstrap/services.py` 构造 repository、application facade；
- `oc_app/http_api/routes.py` 增加两条 GET；
- Human route 使用当前 principal，Application 要求 Founder；
- `oc_app/http_api/founder_signal_commands.py` 只承载经评审的
  `POST /internal/v1/founder-signal-commands/idea-top3` typed machine command，不进入 `HUMAN_ROUTES`；
- 首版只注册 Idea Top3 command，服务端固定 producer/type，并要求独立单用途 machine permission；
- 不加入 Contexture capability declaration、Role/Tool 或通用 `POST /founder-signals`。

### 3.4 Gate W1

- 合法 Signal round-trip；
- 缺 evidence、action_required 缺 action/guide、越界正文、非法 ref 全部失败；
- 同键同 payload 返回同 `signal_id`，异 payload 冲突；
- A Producer 不能 resolve B Producer 的 Signal；
- founder GET 200，非 founder 拒绝；
- typed command 拒绝 Founder/Agent/错误 machine principal，且 payload 不能指定 producer/type/severity/summary；
- 静态检查 Role/Tool、Human POST 和通用 Signal POST 不存在；
- Object DB 备份/重开后 Signal 仍在。

## 4. W2：Automation HITL 竖切

### 4.1 Reporter

新增 `automation/founder_signals.py`，只提供固定方法：

```text
waiting(observed)          -> publish automation.hitl.waiting
waiting_resolved(observed) -> resolve 当前 waiting episode
```

Reporter 从 Attempt/Task/Session binding 构造 refs；不接收模型正文，不读取 transcript。`automation/runtime.py`
构造绑定为 `automation.prefect` 的 Sink。

先扩展 Runtime Provider contract，投影有界 `pending_elicitation_refs`（opaque ID only）；Omnigent Adapter 从 pending
item 提取 ID，明确丢弃问题/回答正文。Reporter 用
`waiting:{attempt_id}:{elicitation_ref}` 作为 source event id，并在已有同 Attempt open Signal 时维持当前 episode。
pending 清零后 resolve；同一 Attempt 后续出现新 ref 时必须产生新 Signal。若上游只返回 count，先补 Provider 的
最小只读 ID 能力，不能退化成轮询时间或 attempt-only key。

### 4.2 Flow 顺序

修改 `automation/prefect_flows.py`：

1. waiting 分支先 publish；
2. publish 成功后 block、suspend；
3. reconciler 成功 resume 后 resolve；
4. resumed flow 的重入路径再做一次幂等 resolve；
5. publisher exception 不能被 catch 成普通观察错误。

### 4.3 已存在等待的迁移

部署后第一次 `reconcile_human_waits` 对仍处于 pending 的 paused Flow 调用同一 `waiting()`，只补当前 open
等待，不回放历史 elicitation。`source_event_id` 使用 attempt + opaque elicitation ref，所以与 worker 并发 publish
仍只有一条，且同一 Attempt 后续再次提问不会撞到旧终态 Signal。

### 4.4 Gate W2

使用 fake Sink 和 Prefect control 验证调用顺序：

- publish 失败时未调用 suspend；
- 重试只得一条；
- 同一 Attempt 的第二次独立 elicitation 得到新 Signal，第一条终态不 reopen；
- pending 未清除不 resolve；
- resume 失败不 resolve；
- resume 成功但首次 resolve 失败时，flow 重入最终解决；
- Signal refs 能进入正确 Workbench Session 和 Task。

## 5. W3：Panel 影子读与 UI 合同

### 5.1 Panel mapper

新增 `cockpit/panel/src/founder-signals.ts`，只做协议投影，不做重要性判断。Panel 增加受限读取函数并把
`source.founder_communication` 写入 overview observation。

短期迁移模式闭集：

- `shadow`：读 Bus、记录新旧类型/源事件差异，不展示；
- `prefer`：已迁类型只显示 Bus，未迁类型继续旧生成；
- `only`：只显示 Bus。

默认从 `shadow` 开始；W6 删除模式和 flag。不得在 Bus 失败时把 `only` 的空数组当正常。

### 5.2 合同增量

扩展 `MessageItem`，保留旧字段；`MessageGroup` 增加 `external`。新增 `mode/blocking/...` 是 additive，直到
两个 Web 都完成切换后再判断哪些兼容字段可退役。

### 5.3 两套 Web

- Next：`today-surface.tsx` 按 `mode` 分“待我处理/状态更新”，显示 blocking/source 状态；
- Legacy：`attention.ts::actionabilityOf` 改用 `mode/blocking`，MessageDeck 行为、键盘与 triage 保持；
- ResourcePage：按 `subject_refs` 精确关联，不再 `href.includes()`；
- fixtures 同时覆盖 action_required、update、source-resolved、Bus unavailable。

### 5.4 Gate W3

- 同一 Signal 在 Legacy/Next 摘要、severity、action/evidence 路由一致；
- update 不因 high severity 被误放到待处理；
- action_required 不因缺 decision group 被漏掉；
- source Signal 的 triage done 不冒充解决，snooze 仍可用；
- Bus unavailable 显示 partial/unavailable；
- shadow 模式不产生重复用户消息。

## 6. W4：其余 Automation 迁移与 fan-out 退役

### 6.1 Blocked/failed

在实际调用 `app.block()` 并拿到稳定 Attempt 结果后发布 `automation.attempt.blocked`。以 Attempt 为一条主题，
Session failed、timeout、缺 findings/acceptance 等 reason 进入有界 `guide`，但原始错误和日志只留源端。
Attempt 恢复 active、成功或 Task archived 时 resolve。

旧 `automation-failed`、`automation-attempt-blocked`、`automation-blocked` 三路归并为一个 type，避免同一 Attempt
三条重复消息。

### 6.2 Completed

`app.complete()` 成功后发布 `automation.attempt.completed` update，evidence 指 Task Context/Task，不引入
“awaiting_review” 新业务状态。Founder 的 done 是阅读确认；如果未来需要正式验收，必须先在 Work owner 中
建立真实状态，再改 Signal resolution。

### 6.3 Unroutable

先把 `plan()`/dispatcher 的可预期配置失败收成闭集 reason code：materials、project-disabled、workspace、runner、
agent、host、harness。只有这些确定性原因发布 `automation.dispatch.unroutable`；未知 exception 仍是运行故障，
不能把 exception string 当协议。配置恢复或 Task revision/状态变化时 resolve。

### 6.4 Running 明确退役

不发布 `automation.running`。Runtime Center 继续展示运行库存和实时状态。旧 running Message 测试改为断言它
不进入 FounderSignal list。

### 6.5 当前 open 状态一次性 reconcile

上线时只扫描当前 open 的 blocked/unroutable Attempt/Task，并使用稳定 source_event_id 补齐；不回放历史完成、
失败或 running。完成 update 从切换后的新完成事件开始。

### 6.6 删除门 W4

满足以下全部条件后删除 `cockpit/panel/src/automation-today.ts`：

- 所有上表真实异常已在 shadow 对比中连续通过；
- 当前 paused/blocked 状态 backfill 后数量一致；
- `/api/overview` 不再调用 `/v1/runtime-center`；
- `/api/overview` 不再读取四列 `/v1/work/board`；
- `automation-today.test.mjs` 已由 Module/Reporter/Panel contract tests 替代；
- `rg 'automationTodayMessages|automation-running:' cockpit` 无运行代码命中。

删除后同时移除 `page.sources.automation/tasks` 的旧 fan-out 语义；新 observation 只有
`founder_communication`。Runtime/Task 自己的页面 source observation 不变。

## 7. W5：Authority 生成器与死合同清理

### 7.1 Operations health Reporter

由 Operations owner 的确定性 reporter 比较组件健康条件。当前为 red 时，先用绑定 Sink 的 `open_for()` 查
同一 `signal_type + subject_ref`：已有开放 Signal 就不重复；没有才以本次 `observed_at` 形成新的 outage
occurrence 并 publish。当前明确非 red 时 resolve 已有开放 Signal；恢复后再次转 red 因没有 open Signal，会产生
新的 occurrence。Reporter 由一个薄 host worker 定期调用；worker 只调公开 Operations API 与绑定 Sink，不读
声明目录或 Repository 私表。

初次启动只发布当前 red；unknown/unavailable 不等于 red，也不自动 resolve 已有 red，避免断源冒充恢复。

### 7.2 Notebook backlog Reporter

Reporter 读取 Notebook metadata：达到 `>=5` 时先用 `open_for()` 查询 `notebook://inbox` 的开放 Signal；已有
则不重复，没有才以本次观测时间生成新的 backlog occurrence。回到 `<5` 时 resolve。持续积压不重复，恢复后
再次积压得到新 Signal；不把 checkpoint 写进 Notebook，也不允许 resolved Signal reopen。

### 7.3 直发旁路迁移

Operations doctor 不再启动另一个通知脚本。它在落下 health observation 后，把每个 red 交给
`oc_app/modules/operations/founder_signals.py`：首次 red publish，持续 red dedupe，明确恢复 resolve。
小时任务每次都协调状态；`--no-alert` 仅作为旧调用的无害兼容参数，已不代表第二条通知路径。删除当前指向
不存在 `tools/notify/lark.py` 且吞错的 subprocess 分支，Publisher 失败令 Doctor 非零退出。

Learning heartbeat 保持在 Hermes 外运行，维持“调度器死了仍能观察”的故障独立性。脚本把结构化
`backup_age/sweep_age/observed_at` 交给专用 host CLI composition；CLI 从显式 `OC_STORAGE_ROOT` 打开 Object DB、绑定
`operations.host-watchdog` Producer 并调用固定 Reporter，不接受任意消息文本。`reconcile_host_cron.py` 同时给 doctor
与 heartbeat 注入同一显式 storage root。状态恢复时下一次运行 resolve；检查通过不能仅 `exit 0` 而漏掉恢复事件。

Idea Top3 cron 保持 deterministic/no-agent，但 `idea_top3_lark.py` 改成 owner Reporter client：它只把 upstream date、
条数、内容版本和观测时间发送到 W1 的 typed internal command endpoint，不复制 Top3 标题。endpoint 固定生成
`idea_factory.daily_top3`；`source_event_id` 取上游日期/版本，不能取 cron run id。成功写 Inbox 才返回成功。随后：

- worker 和 job 改名，去掉 `-lark` / `_lark`，避免架构语义继续说“投递目的地是 Lark”；
- 删除 `LARK_APP_ID/LARK_APP_SECRET/LARK_NOTIFY_CHAT_ID` 的 cron-hermes 注入，保留 Top3 read credential；
- 删除 direct `lark.send_text()`、`substrate/.../notification.py`、通用 `lark_notification` CLI 和失效
  `oc_app/platform/notifications` compatibility package（前提是最终 `rg` 无其他消费者）；
- 不把旧 Lark 发送成功记录 backfill 成 Signal；切换后新的日期版才进入 Inbox。

V1 不同时建设 Signal→Lark fan-out。若未来仍需手机唤醒，另加只消费已接纳 `signal_id` 的 secondary transport，
不得恢复 Producer→Lark 直连。

### 7.4 删除失活字段

确认仓库全量静态引用后删除：

- `AuthorityReadSet.decision_queue`、`DecisionItem`；
- `AuthorityReadSet.work_pipeline`、`WorkPipeline`（当前同样恒空且无运行消费者）；
- `AuthorityReadSet.cost` 的空占位；
- `assemble.ts` 中三个恒空赋值；
- Legacy partner/mock fixtures 中对应假数据。

`MessageGroup.cost` 暂时保留，它是协议类别，不声称当前有 Producer。未来真实成本 authority 接入后另加
`cost.*` signal type。

### 7.5 删除 `buildMessages`

先把 `spaceParts()` 改为不接 Message；Area/Goal 的本地结构 gap 保留。Project/Goal/Area attention 若要显示
FounderSignal，Panel 在页面边界按 `subject_refs` 注入显式 Signal projection，不让 domain card builder 反查
`evidence_ref` 字符串。

删除门：

- health 和 notebook 新旧 shadow 结果一致；
- Idea Top3、learning heartbeat、doctor 的真实运行各产生/解决预期 Signal，且不再发生 Lark 直发；
- `buildMessages/fromDecision/fromHealthRed/deadProbes/notebookInbox` 无调用；
- `resourcePageOf` 不再调用 `buildMessages`，不再 `href.includes()` 猜关联；
- `createOptionsOf/spacePageOf/space-index` 不因 Message source 故障失败；
- `rg 'decision_queue|work_pipeline|reads.cost|buildMessages' cockpit` 只允许历史文档命中。

## 8. W6：全量切换与文档收口

### 8.1 删除迁移脚手架

- Panel 设为 only 后删除 `shadow/prefer/only` flag 和 legacy suppression map；
- 删除重复 fixtures、兼容 id 映射和过渡 metrics；
- 保留稳定 FounderSignal→MessageItem mapper；
- 删除已无调用者的 Founder Lark 直发 transport、CLI、失效 compatibility import 和 cron secret 注入；
- Account triage 保留；Legacy Web 保留；Information 外部全队列保留。

### 8.2 更新当前设计文档

实现完成的同一提交才更新：

- `docs/design/20-modules/modules.md` 与 `design-branches.yaml`：加入 founder-communication ownership；
- 新增 `docs/design/20-modules/founder-communication.md` 当前章节；
- `docs/design/30-interfaces/cockpit.md`：Messages 改读 durable Inbox；
- `docs/design/30-interfaces/http.md`：Founder-only GET；
- `docs/design/40-runtime/task-automation-runtime.md`：HITL publish/resolve 顺序；
- `docs/design/60-data/authorities.md`：Bus 只拥有通信轨迹，源事实只留 ref；
- `docs/design/80-verification/e2e.md`：端到端 Gate；
- 运行 `gen-design-index.py` 与 `gen-adr-index.py`。

详细设计与实施计划在完成后按项目文档治理决定删除或移入 research；`docs/design/` 才是最终现状真相。

## 9. W7：部署与观察

### 9.1 上线顺序

1. 先部署 additive Object DB schema 和只读 API；
2. 部署 Producer，Panel 保持 shadow；
3. 执行当前 open 状态 reconcile；
4. 对比 24 小时或覆盖一次真实 HITL、一次 resolve、一次失败重试；
5. Panel 切 prefer；
6. 完成 Operations/Notebook/Idea digest，并现场验证 host watchdog 恢复；
7. 切 only，删除旧生成器和 Lark 直发，再发布两个 Web；
8. 验证后才关闭迁移观测。

### 9.2 运行证据

至少保存以下不含正文的计数/收据：

- publish created/deduped/conflict/error；
- resolve changed/already-resolved/not-found；
- open Signal 按 type/severity 数；
- shadow missing-in-new / extra-in-new；
- 从 occurred 到 received、从 resolved source 到 Bus resolved 的延迟；
- Bus read availability。

### 9.3 回滚

在旧生成器删除前，可把 Panel 从 prefer 退回 shadow；Producer 的 additive Signal 留在 Inbox，不需删数据。
旧生成器删除后，回滚应 revert 代码和发布物，不能 `DROP TABLE` 或删除已接纳 Signal。若 Producer 有错误，先
停对应 Producer 并修复/显式 resolve，不清空整个 Inbox。

## 10. 测试矩阵

| 层 | 必测内容 |
|---|---|
| Domain | 闭集、字段上限、ref、安全不变量、deterministic id、payload digest |
| Repository | 幂等、冲突、并发、resolve、排序、cursor、重开恢复 |
| Application | bound producer、跨 Producer resolve 拒绝、Founder read guard |
| Human HTTP | GET list/detail、query 边界、非 Founder、无 Human POST |
| Machine command | 只接受对应 machine permission、固定 producer/type、字段边界、幂等、不可被 Agent 能力发现 |
| Automation | publish/suspend 顺序、resume/resolve 顺序、重试、backfill、无 transcript |
| Reporters | 边沿触发、持续状态不重复、unknown 不冒充 resolve、daily digest 以 source version 去重 |
| Panel | mapper、partial source、shadow compare、subject ref 关联、无五请求 fan-out |
| Legacy Web | actionability、queue、triage、Resource related signals、ref routing |
| Next Web | attention/update 分流、source unavailable、detail/action/evidence、triage |
| E2E | 自动 Agent 等人→两端可见→Workbench 回答→Flow 恢复→Signal 消失 |
| Static | 无 Role/Tool/通用 Signal POST/Policy；旧生成器、Founder Lark 直发与失活合同零命中 |

## 11. 退役矩阵

| 资产 | 最终状态 | 何时处理 |
|---|---|---|
| `cockpit/panel/src/automation-today.ts` | 删除 | W4 Gate 后 |
| `/api/overview` Runtime Center + 四 Task 列 fan-out | 删除 | W4 Gate 后 |
| `buildMessages()` 及四个 helper | 删除 | W5 Gate 后 |
| `decision_queue/DecisionItem` | 删除 | W5；当前失活 |
| `work_pipeline/WorkPipeline` | 删除 | W5；当前失活且无消费者 |
| `AuthorityReadSet.cost` 空占位 | 删除 | W5；保留 MessageGroup.cost |
| evidence href 字符串关联 | 删除 | `subject_refs` 切换后 |
| migration mode/flag/suppression map | 删除 | W6 only 稳定后 |
| `idea-top3-lark` job/worker 命名与直发 | 改名并迁至 `idea_factory.daily_top3` | W5 typed command 验证后 |
| `learning_heartbeat.sh` Lark CLI 调用 | 改为固定 Operations Reporter | W5 恢复/去重验证后 |
| `doctor.py` 失效 `tools/notify/lark.py` 分支 | 删除并改为固定 Operations Reporter | W5 critical red 验证后 |
| `substrate/.../lark/notification.py` 与通用 CLI | 删除 | 三条调用清零后 |
| cron-hermes 的 Founder Lark credential | 删除 | Idea digest 切换后 |
| Information Outbox/Feishu dispatcher | 保留 | 外部回复，不是 Founder report |
| Langbot inbound group filter | 保留 | 入站范围，不是 outbound report |
| Web Next `PlatformBridge.notify()` | 保留未启用能力 | 当前无调用，不是 Producer |
| Account triage | 保留 | 独立个人读状态 |
| `CockpitOverview.messages` / `MessageItem` | 保留并扩展 | 两个 Web 的稳定展示合同 |
| Information 外部消息页 | 保留 | owner truth 全队列 |
| Legacy Cockpit | 保留 | ADR-0132 明确在本任务范围外 |
| FounderSignal Role/Tool | 不创建 | V1 边界 |
| Attention Policy/订阅 | 不创建 | V2 TODO |

## 12. 最终验收命令与人工旅程

实施时按仓库实际脚本补齐精确命令，最低集合包括：

```text
python3 oc_app/tests/check_founder_communication.py
python3 oc_app/tests/check_founder_communication_http.py
python3 oc_app/tests/check_founder_signal_command_http.py
python3 oc_app/tests/check_founder_signal_producers.py
python3 oc_app/tests/check_task_automation.py
npm --prefix cockpit/panel test
npm --prefix cockpit/web run build
npm --prefix cockpit/web-next run verify
python3 docs/adr/scripts/validate-adr.py docs/adr
python3 docs/adr/scripts/gen-adr-index.py
python3 docs/adr/scripts/gen-design-index.py
```

人工验收必须使用真实 Automation Session：让自动 Agent 发起 clarification，确认 Signal 在 Legacy 和 Next
都出现；从 action ref 进入同一 Workbench Session 回答；确认 Prefect 恢复、Task 继续推进、Signal 由源端解决，
且 Bus/Panel/日志中没有 transcript 或 credential。另需触发一次 Idea Top3、doctor critical red 和 learning
heartbeat stale→healthy，确认它们只经 Inbox 可见、按源事件去重/解决，且旧 Lark 群不再收到 Producer 直发。

## 13. 实施前评审边界

主架构、目录、协议、HITL 顺序、条件式 Reporter 去重和退役门已经固定。resolved Signal 的长期 retention
在 V1 默认不自动删除，达到规模前另行立项。

幕僚长、Candidate、订阅、Policy、通用远程 Producer 全部保持 V2 TODO，不得在实现中顺手加入。
