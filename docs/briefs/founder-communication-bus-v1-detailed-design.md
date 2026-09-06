# Founder Communication Bus V1 详细设计

> 状态：V1 已实施；V2 仅保留为待评估 TODO。
>
> 审计基线：`f10dba0c`（2026-09-06）。决策记录：
> [ADR-0134](../adr/0134-founder-communication-bus-v1.md)。执行与退役清单：
> [`founder-communication-bus-v1-implementation-plan.md`](founder-communication-bus-v1-implementation-plan.md)。

## 0. 最终裁定

新增独立 OC App Module：`founder_communication`。它定义 One Creator 内部所有“向 Founder 正式报告”的
统一协议，并保存一份持久 Founder Inbox。

V1 的工作模型只有一条：

```text
owner truth / runtime observation
        │
        │ deterministic, hard-coded reporter
        ▼
Bound FounderSignalSink ──► Founder Communication Inbox
                                      │
                                      │ founder-only Pull (canonical)
                                      ▼
                            Cockpit Panel ──► Messages
```

V1 没有订阅、屏蔽、Policy、幕僚长或 Agent Role。只要一条 Signal 被受信 Producer 接纳并写入 Inbox，Founder
就应当能看到；因此复杂度和责任放在 Push 入口，而不是读侧过滤。

最重要的不变量在 V1/V2 都不改变：

> Task、Project、Attempt、Session、Information Event、成本、健康、Notebook 等真相永远留在各自 owner
> Module 或 Provider；Bus 只保存通信摘要、引用和通信生命周期，不能成为第二份业务真相。

## 1. Module 的责任与非责任

### 1.1 拥有

- `FounderSignal` 协议、闭集字段和不变量；
- Producer 身份与 `signal_type` 注册表；
- “已发布 / 已解决”的通信轨迹；
- 幂等、冲突检测、有界查询和稳定排序；
- Founder-only 查询 facade；
- 给受信系统代码注入的内部 `FounderSignalSink`。

### 1.2 不拥有

- 被报告对象的正文、状态机、revision 或解决动作；
- Agent transcript、tool result、token delta、原始日志和外部消息正文；
- Founder 的注意力策略、订阅、屏蔽或摘要频率；
- 判断一个任意 Agent 文本是否“重要”的模型调用；
- Agent 可发现的 Role、Skill、Tool；
- 通用第三方 Push API 或 webhook gateway；
- 飞书、邮件或浏览器通知本身的正文权威；
- Account 的登录、权限、个人读状态。

### 1.3 与相邻概念的分界

| 概念 | Owner | 与 FounderSignal 的关系 |
|---|---|---|
| Task / Comment / DAG | Work / Kanboard | Signal 只引用 Task；处理仍回 Task |
| Attempt / Flow pause | Automation / Prefect | Signal 只报告一次需要 Founder 的运行事件 |
| Session / elicitation / transcript | Omnigent | `action_ref` 进入现场；不复制问题正文或 transcript |
| Information Event | Information | 外部事件完整队列仍留 Information；必要时只发布一个指针 |
| Account triage | Account | 仅保存 Founder 的 done/snoozed 阅读状态，不解决源事实 |
| Audit receipt | Audit | 记录高价值业务动作；不替代 Inbox |
| Cockpit MessageItem | Cockpit contract | FounderSignal 的展示 DTO，不是写入协议 |
| Lark/浏览器提醒 | Transport / UI | 只能提醒某个已接纳 `signal_id`；不能绕过 Inbox 自立报告 |
| Information Outbox | Information | 组织向外部对象回复的可靠投递；不是向 Founder 汇报的 Inbox |

## 2. 采用的设计模式

### 2.1 Hexagonal / Ports and Adapters

Domain 定义 Signal；Application 实现 publish、resolve、overview、get；Repository 是持久化 Port；
`FounderSignalSink` 是 Producer 使用的 outbound Port；Object DB 与 Human HTTP 都是 Adapter。

Producer 只能依赖稳定 Port 和 `signal_type` 常量，不能 import Repository、SQLite 或 Cockpit 类型。

### 2.2 Durable Inbox

Inbox 的目的不是缓存源状态，而是证明“一条需要 Founder 的通信已经被接受”。Cockpit 暂时不可用时 Signal
不会丢；Cockpit 恢复后 Pull 同一条开放 Signal。

### 2.3 Idempotent Consumer

系统采用 at-least-once Push。`(producer_id, source_event_id)` 唯一；相同 payload 的重试返回原 Signal，不再
新增；相同键但 payload 不同是冲突，要求 Producer 修正事件身份，禁止静默覆盖已经向 Founder 说过的话。

### 2.4 Strangler Migration

旧 request-time 生成器按 `signal_type` 一类一类被新 Producer 包围：先影子写入和对比，再切读，最后删除旧
分支、兼容 flag、额外 fan-out 与测试 fixture。不存在永久 dual write 或永久 fallback。

### 2.5 Canonical Inbox + Secondary Notification

“Push”是 Producer 把通信写入 Founder Inbox，不等于直接向飞书群发一段文本。Cockpit Pull 是 V1 的规范消费面。
若某种紧急事项还需要 Lark 等唤醒通道，Transport 必须在 Signal 已成功写入后消费 `signal_id`，且消息只携有界摘要
和回到 Signal/owner truth 的链接；Transport 失败不能回滚 Inbox，Transport 成功也不能替代 Inbox。

V1 不新建通用通知 fan-out。当前绕过 Inbox 的 `idea-top3-lark`、learning heartbeat 与 doctor 告警全部进入迁移
清单：业务报告先变成 FounderSignal，旧直发随后删除。Information Outbox 是“公司向外部对象发送回复”，不是
“内部系统向 Founder 汇报”，继续独立存在。

## 3. 目标代码结构

```text
oc_app/modules/founder_communication/
├── __init__.py
├── domain/
│   ├── __init__.py
│   ├── model.py                 # FounderSignal、canonical_signal、resolve_signal
│   └── catalog.py               # producer_id / signal_type 闭集与字段约束
├── application/
│   ├── __init__.py
│   ├── ports.py                 # FounderSignalRepository、FounderSignalSink
│   └── service.py               # publish、resolve、overview、get
├── adapters/
│   ├── __init__.py
│   ├── objectdb_repository.py   # durable idempotent Inbox
│   └── bound_sink.py            # composition-time producer binding
└── api/
    ├── __init__.py
    └── facade.py                # FounderCommunicationAPI / FounderActor

automation/founder_signals.py                              # Automation Reporter
oc_app/modules/operations/founder_signals.py              # health Reporter
oc_app/modules/operations/learning_founder_signals.py     # watchdog Reporter
oc_app/modules/notebook/founder_signals.py                # backlog Reporter
oc_app/hosts/workers/idea_top3.py                         # 外部 Idea Factory 的确定性 adapter
```

以后其他 owner 增加各自 Reporter，例如 `operations/founder_signals.py`；触发逻辑留在最了解源事实的边界，
统一协议留在 `founder_communication`。不建立一个会扫描所有 Module 并猜“什么重要”的中央规则引擎。

## 4. FounderSignal V1 合同

### 4.1 规范形状

```json
{
  "schema": "oc.founder-signal/1",
  "signal_id": "fs_…",
  "producer_id": "automation.prefect",
  "source_event_id": "waiting:pat_…:el_…",
  "signal_type": "automation.hitl.waiting",
  "mode": "action_required",
  "blocking": true,
  "group": "workflow",
  "severity": "critical",
  "summary": "Task #42 的自动执行正在等你回答",
  "guide": "进入执行现场回答问题；未处理前 Flow 保持暂停。",
  "evidence_ref": { "label": "Task #42", "href": "kanban://demo/_work/42" },
  "action_ref": { "label": "进入执行现场", "href": "/?v=workbench&…" },
  "subject_refs": ["project://demo", "kanban://demo/_work/42", "oc-app://automation-attempt/pat_…"],
  "resolution": "source",
  "occurred_at": "2026-09-06T10:00:00Z",
  "received_at": "2026-09-06T10:00:01Z",
  "state": "open",
  "resolved_at": null
}
```

### 4.2 字段语义

| 字段 | 规则 |
|---|---|
| `signal_id` | Module 根据 `producer_id + source_event_id` 生成，调用方不可指定 |
| `producer_id` | `BoundFounderSignalSink` 在 composition 时绑定，请求 payload 不接收 |
| `source_event_id` | Producer 对一次源事件给出的稳定幂等身份，不使用随机重试 id |
| `signal_type` | V1 注册表闭集；新增类型必须代码评审和合同测试 |
| `mode` | `action_required` 或 `update`；UI 不再根据 severity/action_ref 猜测 |
| `blocking` | 表示源流程正等待 Founder；`true` 时必须是 `action_required` |
| `group` | `decision / workflow / digest / external / cost / infra`，只用于展示分组 |
| `severity` | `critical / high / info / ok`；由 signal type 约束，不让 Producer 任意抬高 |
| `summary` | 有界、可直接展示的“为什么现在告诉 Founder”，不是源正文 |
| `guide` | 需要做什么及不处理的后果；`action_required` 必填 |
| `evidence_ref` | 必填，指向可核验的 owner truth |
| `action_ref` | `action_required` 必填，指向真正完成动作的位置 |
| `subject_refs` | 0–8 个稳定对象引用，供项目/目标/基础设施相关视图关联，不靠字符串猜路径 |
| `resolution` | V1 为 `source` 或 `acknowledge`；前者只能由 Producer 按源事实解决 |
| `occurred_at` | 源事件时间；Producer 提供 |
| `received_at` | Inbox 接纳时间；服务端时钟生成 |
| `state` | `open / resolved`；调用方不可直接赋值 |

`summary` 最大 240 字符，`guide` 最大 1000 字符，单个 ref 最大 1000 字符，整个规范 JSON 最大 16 KiB。
ref 必须是安全的绝对业务 scheme 或 `/` 开头的 Cockpit 相对路由，拒绝控制字符、`javascript:` 和内联正文。
条件式 Reporter 先查询同一 subject 的 open Signal：持续异常复用开放项；明确恢复后若再次发生，
以 owner 保存的本次发生时间/版本构造新 `source_event_id`，不重开已 resolved 记录。

### 4.3 结构不变量

1. `blocking=true` ⇒ `mode=action_required`、`action_ref` 存在、`resolution=source`；
2. `mode=action_required` ⇒ `guide` 和 `action_ref` 存在；
3. `evidence_ref` 始终存在；
4. `(producer_id, source_event_id)` 唯一；同键同 payload 幂等、同键异 payload 冲突；
5. Producer 只能 publish/resolve 自己命名空间下的 Signal；
6. resolve 是幂等终态写，不修改原 payload；
7. Bus 不跟随 ref，不在读时抓取 owner truth，也不以源不可达为“已解决”；
8. GET 不产生 Signal；任何页面刷新都不能成为 Push 触发器。

### 4.4 V1 注册表

| `signal_type` | 触发 | 固定语义 | V1 处置 |
|---|---|---|---|
| `automation.hitl.waiting` | 自动 Session 出现 pending elicitation | critical、blocking、source | 首个竖切 |
| `automation.attempt.blocked` | 自动尝试因失败/超时/缺验收材料停止 | high、action required、source | 迁移旧异常 |
| `automation.attempt.completed` | 自动 Task 已完成并有验收材料 | info、update、acknowledge | 替代旧 review 提醒 |
| `automation.dispatch.unroutable` | ready 自动 Task 因确定性配置原因不能启动 | high、action required、source | typed reason 后迁移 |
| `operations.component.red` | 已接通健康来源的组件转红 | high、source | 确定性 Reporter |
| `operations.learning_observability.stale` | 独立 watchdog 发现备份或 usage sweep 陈旧 | critical、action required、source | 替代 heartbeat 飞书直发 |
| `notebook.inbox.backlog` | Inbox 从阈值下跨到阈值上 | info、action required、source | 确定性 Reporter |
| `idea_factory.daily_top3` | 上游产生一个新的日期版 Top3 | info、update、acknowledge | 替代每日飞书正文直发 |

`automation.running` 明确不存在：运行中属于 Runtime Center 库存，不占 Founder Inbox。`decision_queue` 与成本
探头在当前真实组装中没有来源，不为兼容失活代码虚构 Producer。

## 5. Application API 与访问面

### 5.1 内部 Push Port

概念合同：

```python
class FounderSignalSink(Protocol):
    def publish(self, *, source_event_id: str, signal_type: str,
                summary: str, evidence_ref: dict, occurred_at: str,
                action_ref: dict | None = None, guide: str = "",
                subject_refs: tuple[str, ...] = ()) -> dict: ...

    def resolve(self, *, source_event_id: str, resolved_at: str) -> dict: ...

    def open_for(self, *, signal_type: str, subject_ref: str) -> tuple[dict, ...]: ...
```

实际实现由 `BoundFounderSignalSink(producer_id=...)` 包装 Application Service。调用者没有 `producer_id` 参数，
从接口形状上消除冒充。`mode/group/severity/blocking/resolution` 从 `catalog.py` 的 `signal_type` 定义得到，
Producer 只提供事件事实和展示所需引用。

`open_for` 只允许绑定 Producer 查询自己的开放 Signal，供健康/积压这类条件式 Reporter 在重启后继续同一
occurrence；它不是 Founder 的过滤 Policy，也不能跨 Producer 浏览 Inbox。

### 5.2 Module facade

`FounderCommunicationAPI` 提供 `overview(state="open", group="", limit=100, cursor="")` 与
`get_signal(signal_id)`。Application 内部另有 publish/resolve service，但不加入 Contexture Role 树。

### 5.3 跨进程 Producer command adapter

默认 Producer 在进程内使用绑定 Sink。唯一已确认不能进程内注入的 V1 Producer 是隔离 cron 容器中的 Idea Top3；
它可以调用一个**类型固定**的 internal machine command endpoint：

```text
POST /internal/v1/founder-signal-commands/idea-top3
```

请求只含 `source_version`、`occurred_at` 和最多三条 `{title, rank}`；evidence ref 由服务端配置，不由调用方给出。
该 endpoint：

- 路由固定为 Idea Top3 command，服务端固定绑定 `producer_id` 和 `signal_type`；
- 只接收日期、上游 observation/ref 与至多三条有界标题，不接收自由 `summary`、severity、group 或 producer；
- 使用独立 machine credential 和单一 publish permission，不复用 Founder 或通用 Agent 权限；
- 不加入 `HUMAN_ROUTES`、Contexture Role、Tool schema 或 Agent 可发现能力；
- 重试语义仍进入同一 Application Service 和幂等约束。

这不是 `POST /founder-signals` 通用入口。以后新增跨进程 Producer 必须新增一条经评审的 typed command adapter；
不能用一个自由 JSON endpoint 绕开 catalog。Host 上的 doctor/heartbeat 通过专用 CLI composition 与显式
`OC_STORAGE_ROOT` 调用同一绑定 Sink，无需网络入口。

### 5.4 Founder Human HTTP

```text
GET /v1/founder-signals?state=open&group=&limit=100&cursor=
GET /v1/founder-signal?signal_id=fs_...
```

两条路由都由 OC App 认证并要求 Founder 权限。V1 不提供 Human POST。Panel 只转发当前 principal credential，
不使用全局 Founder token，也不在浏览器执行授权。

响应必须包含 `source` observation。Bus 不可达时返回 unavailable/5xx，Cockpit 不得显示“没有消息”。

## 6. 持久化设计

使用现有 OC Object DB，新增 `FOUNDER_COMMUNICATION_SCHEMA_SQL` 与 `founder_signal` 表：

```text
signal_id        PRIMARY KEY
producer_id      NOT NULL
source_event_id  NOT NULL
signal_type      NOT NULL
group_name       NOT NULL
severity         NOT NULL
state            NOT NULL
occurred_at      NOT NULL
received_at      NOT NULL
resolved_at      NULL
payload_digest   NOT NULL
doc              NOT NULL
UNIQUE(producer_id, source_event_id)
```

索引支持 `state + severity + received_at`、`group + state + received_at` 和 Producer 回查。写使用现有
`BEGIN IMMEDIATE`、WAL、`synchronous=FULL`。`doc` 保存规范 Signal；索引列只服务查询，不能产生不同语义。

默认列表只读开放 Signal，排序为 `blocking DESC → severity DESC → occurred_at DESC → signal_id`。limit 为
1–200，cursor 是 opaque continuation；不能一次把完整历史塞入 Cockpit。V1 不自动删除 Signal；容量和恢复
观察纳入 Object DB 既有备份。达到需要清理的规模前另定 resolved retention，不在首版偷偷丢通信记录。

## 7. HITL 的精确语义

### 7.1 三种“Agent 在问人”

| 场景 | 是否 Push | 原因 |
|---|---|---|
| Founder 正在 Assistant/Workbench Session 前 | 否 | clarification/approval 已直接呈现，重复 Push 只制造噪声 |
| 无人值守 Automation Session 等人 | 是，无条件 | Founder 不在现场，runtime 观察到 pending elicitation 后确定性上报 |
| Agent 自由文本说“这很重要” | 否 | 不是可信系统事件，V1 没有 Agent Push 接口 |

### 7.2 发布和解决顺序

Automation Flow 观察到 `waiting_human` 后：

1. 从 Runtime Provider 的非正文投影取得稳定 `elicitation_ref`，以
   `source_event_id=waiting:{attempt_id}:{elicitation_ref}` publish；
2. publish 成功后才 `app.block(...)`；
3. 再 `suspend_flow_run(...)`。

publish 失败时 Flow 失败并由 Prefect 重试；由于源 Session 仍有 pending elicitation，重试会以同一 key 再发，
不会静默进入“已经暂停但 Founder 永远不知道”的状态。

当前 `RuntimeSessionView` 只有 pending 数量，W2 必须先让 Provider Adapter 额外投影 opaque
`pending_elicitation_refs`，只保留 ID、不保留 question/answer。一个等待 episode 打开时固定使用首个 ref；episode
尚未解决时新增的 pending item 不另发。清零并恢复后若 Agent 在同一 Attempt 再次提问，新 ref 产生新 Signal。
禁止用轮询 `observed_at` 当事件 ID，也禁止把 `attempt_id` 单独作为 key，否则同一 Attempt 的第二次提问无法上报。

恢复链：reconciler 确认 pending 已清除，先成功 resume Prefect，再 resolve Signal。若 resume 失败，Signal 保持
open；若 resume 后进程在 resolve 前退出，恢复后的 `execute_task` 在重入点再次幂等 resolve。宁可短暂显示一条
已经处理的旧 Signal，也不能提前隐藏一个尚未恢复的 Flow。

## 8. Cockpit 投影

Panel 增加单一 mapper `cockpit/panel/src/founder-signals.ts`，把 FounderSignal 映射到兼容 `MessageItem`。
`CockpitOverview.messages` 在 V1 保持，避免同时重写两套 Web。合同增量加入：

- `mode`、`blocking`、`producer_id`、`signal_type`、`subject_refs`、`occurred_at`；
- `MessageGroup` 增加 `external`；
- 旧字段 `id/severity/group/summary/evidence_ref/action_ref/guide/resolution/origin` 继续提供。

Next 的“待我处理 / 状态更新”必须按 `mode` 分，不再用 `action_ref + group + severity` 猜。Legacy 的
`actionabilityOf()` 同步改用 `mode/blocking`。Account triage 继续以稳定 `signal_id` 保存 done/snoozed；对于
`resolution=source` 的 Signal，done 不得伪装成源问题已解决，snooze 只改变当前人的可见性。

Information 的“外部消息”页继续直接读 Information Event 全队列；以后某个外部事件需要 Founder 时，
Information Reporter 只向综合 Messages 发布带 `information://event/...` 的 Signal，不复制 event payload。

Lark、邮件或 Browser Notification 若以后接入，只能订阅/拉取已存在的 Signal 做 secondary notification，不能由
前端或 transport 自行判断重要性。当前 Web Next 的 `PlatformBridge.notify()` 没有调用点，也不是 Signal Producer；
本任务不把一个平台能力误当成通信事实来源。

## 9. 失败与恢复

| 故障 | 正确行为 | 禁止行为 |
|---|---|---|
| Inbox 写失败 | Producer 重试；HITL 不继续进入静默 suspend | 打日志后吞掉 |
| 重复 Push | 返回同一 Signal | 新建重复卡 |
| 幂等键冲突 | 明确失败并报警 | 覆盖旧摘要 |
| owner truth 暂不可达 | Signal 保持原状态；打开 ref 显示源故障 | Bus 猜测已解决 |
| Bus 读失败 | Cockpit 显示来源 unavailable | 空列表冒充“没有事项” |
| resolve 重复 | 返回已解决 Signal | 报不可恢复错误 |
| Cockpit/Panel 停机 | Producer 继续写 durable Inbox | 依赖浏览器在线 |

## 10. 安全与数据最小化

- Founder read 由 Module application 检查，不能只靠 UI 隐藏；
- Producer 身份只在 composition root 配置；
- Repository 不对其他 Module 公开；
- Signal 禁止 credential、prompt、transcript、tool 参数/结果和原始附件；
- 日志记录 `signal_id/producer_id/signal_type/outcome/latency`，不记录摘要以外的正文；
- `action_ref` 和 `evidence_ref` 作为不可信导航输入继续经过 Cockpit ref 路由白名单；
- Detail API 不自动展开 ref，正文按需向 owner Module 查询。

## 11. V2 扩展缝，而非 V1 隐藏实现

V2 若引入幕僚长，新增的是 `FounderSignalCandidate` 与明确处置结果：`handled / escalated / reported`。
Candidate 不得直接进入 Founder Inbox；Chief of Staff 也不能修改 owner truth，只能代办授权范围内的动作或
发布规范 FounderSignal。订阅/Policy 只作用于 Candidate 或展示节奏，不改变“已接纳 FounderSignal 必可见”。

无论 V2 怎样演进，以下不变：

1. 真相留在 owner Module；
2. Bus 只存 ref 与通信轨迹；
3. Agent 自由文本不是协议；
4. 需要行动必须有 action ref；
5. HITL 不能被普通过滤规则吞掉。

## 12. V1 完成定义

1. Founder Communication Module、Object DB、内部 Sink 和 Founder-only GET 合同落地；
2. Automation HITL publish-before-suspend、resume-before-resolve，经重试测试证明不丢；
3. 当前仍有效的 Automation、Operations health、Notebook backlog 消息都有确定性 Producer 或被明确退役；
4. 启用中的 Idea Top3、learning heartbeat 和 doctor 告警已经先写 Inbox；旧 Lark 直发与失效 wrapper 清理完毕；
5. `/api/overview` 不再扫描 Runtime Center 与四列 Task 来“发现消息”；
6. `automation-today.ts`、`buildMessages()`、失活 `decision_queue/cost/work_pipeline` 合同和 fixture 清理完毕；
7. Legacy 与 Next Cockpit 都从同一 FounderSignal 投影显示，Account triage 保持可用；
8. 没有新增 Role/Skill/Tool、订阅/Policy 或通用 Push HTTP；
9. 文档 canon 在实现提交中更新为真实现状，ADR/设计/代码/测试一致。
