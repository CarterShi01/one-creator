# Agent 领任务与唤醒：详细设计

> 状态：设计稿，阶段 1—4 的后端已在分支 `feat/agent-pull-wake` 落地，默认关闭，未经真机验证；界面未做。
> 落地顺序见 [`agent-pull-wake-implementation-plan.md`](agent-pull-wake-implementation-plan.md)，
> 交接见 [`agent-pull-wake-handoff.md`](agent-pull-wake-handoff.md)。
>
> 基线：OC `origin/master@f1ce4203`。
>
> 决策输入：创始人 2026-11-09 决定彻底下掉 Omnigent；调研见
> [`../research/agent-wake-ladder-and-coverage-2026-11-09.md`](../research/agent-wake-ladder-and-coverage-2026-11-09.md)
> 与 [`../research/agent-connection-protocol-positioning-2026-11-09.md`](../research/agent-connection-protocol-positioning-2026-11-09.md)。
> 本文落地后应回写 `docs/design/` 并由 ADR 固化。

---

## 0. 最终裁定

OC 到 Agent 的反向连接由两部分组成，都走已有的 MCP 连接，不在用户机器上安装任何组件：

1. **领任务合同**：Agent 通过 MCP 向 OC 领取 Task、续租并汇报、提问、提交。
   OC 用一份排他的执行租约保证一个 Task 同一时间只有一个执行者。
2. **唤醒**：OC 发布一条持久 Message，由已有的通知适配器送达 Agent；Agent 被唤醒后回到 MCP 领任务。
   没有唤醒通道的 Agent 靠自己的定时任务来领；都没有时提醒用户本人。

Omnigent、Host、受管会话、执行现场工作台全部退出。Prefect 在自动执行改道后失去作用，作为紧随其后的独立任务退役。

| 层 | 回答的问题 | authority |
|---|---|---|
| Work | Task、依赖、谁在执行、进展、是否完成 | Task / DAG / 执行租约 / 进展时间线 |
| Message | 需要谁注意什么 | 持久 Message 与处置 |
| Notification | 怎样把提醒送出去 | 人的 Web Push、Agent 的唤醒路由 |
| Agent（外部） | 怎样完成工作 | 自己的会话、工具、文件 |

网络不变式保持不变：**Agent 调用 OC；OC Core 不调用模型，也不保存 Agent 会话。**
唯一的出站调用是通知适配器向厂商接口发一条不含业务内容的提醒。

---

## 1. 目标与反目标

### 1.1 目标

- 任何能接自定义 MCP 的 Agent 都能领任务并被协调，包括用户自己打开的会话。
- 一个 Task 只被执行一次；执行者失联后能自动回收并重新派发。
- 人能随时看到进展、回答问题、叫停、改方向、一键暂停全部。
- 接入一个 Agent 的用户操作不超过三步，且以实测结果显示可达性。
- 自动执行不再依赖 Omnigent 与 Prefect。

### 1.2 反目标

- 不保存、不代理、不恢复 Agent 的会话、终端、文件和对话记录。
- 不做中途打断。停止在 Agent 下一次调用 OC 时生效；有钩子的 Agent 可在每次工具调用前拦截。
- 不为「对齐 A2A」预建任何东西。
- 不在 OC Core 里保存厂商凭据。厂商适配器仍是 Core 之外的可选插件。
- 不保留 Omnigent 兼容包。

---

## 2. 现状与差距

| 现状 | 位置 | 差距 |
|---|---|---|
| Task、DAG、就绪推导、Task Context（brief / inherited / notes / findings / acceptance） | `oc_app/modules/work` | 无排他领取；两个会话可同时做同一张就绪 Task |
| 完成证据判定（findings 非空且 acceptance 含 `OC-ACCEPTANCE: PASS`） | `work/policies/task_collaboration.py` | 只有 Prefect 身份能把自动 Task 置为 done |
| 执行入口描述（`work/task-execution` 等角色与图版本 pin） | 同上 `task_execution_descriptor` | 只在 Omnigent 会话启动时使用 |
| 一次执行尝试 | `automation/` 的 `AutomationAttemptBinding` | 与 Prefect run、Omnigent 会话、Runner、Host 强绑定 |
| 持久 Message 与通知扇出 | `oc_app/modules/message`、`modules/notifications` | 可直接复用为唤醒载体 |
| Agent 通知适配器（WorkBuddy、Grok Bot、DuMate） | `integrations/agent_adapters` | 可直接复用 |
| Agent 身份 | 凭据的 `client_id` 与 `hand`、`engine` 声明；`subject` 是所属用户 | 没有按 Agent 的在线与可达记录 |

---

## 3. 领任务合同

### 3.1 对象

**执行租约（lease）**：某个 Agent 对某个 Task 的一次排他执行权。

| 字段 | 含义 |
|---|---|
| `lease_id` | 公开标识，`wl_` 加 32 位十六进制，用于界面、审计、Message |
| 令牌 | 领取时一次性返回的随机串，库里只存哈希。之后的汇报、提问、提交都要带它 |
| `attempt_no` | 该 Task 的第几次执行，从 1 递增，同时是防旧写入的序号 |
| `state` | `active`、`waiting_human`、`succeeded`、`released`、`expired`、`revoked` |
| `expires_at` | 到期时间。每次汇报顺延 |
| 持有者 | 所属用户、凭据 `client_id`、声明的 Agent 种类 |
| 执行描述 | 领取时冻结的 `task_execution_descriptor`，含角色入口、分配摘要和图版本 pin |
| 控制 | `desired`（continue / pause / stop）、方向说明、暂停原因、`control_revision`、Agent 已确认的 revision |
| 归还标记 | 租约非成功结束后，Task 是否已从 running 移回看板；未完成时由下一次操作或清理补做 |
| 问答 | 当前问题、选项、答案 |

约束：一个 Task 最多一份未结束的租约（`active` 或 `waiting_human`），由数据库的部分唯一索引保证。

**进展事件**：追加写的时间线，取代执行现场。种类有 `claimed`、`progress`、`asked`、`answered`、
`control`、`control_acked`、`rejected`、`submitted`、`released`、`expired`、`revoked`。

**派发开关**：全局一行、每个项目一行。暂停时不发新任务，持有者下次汇报收到 `pause`。

**Agent 在线记录**：按（用户、凭据、Agent 种类）记录声明的唤醒方式、心跳间隔、最近一次调用时间、
最近一次唤醒到响应的实测用时。

### 3.2 状态机

```text
                 claim                    submit（证据齐全）
   Task ready ─────────► active ─────────────────────────► succeeded（Task done）
                          │  ▲
              ask-human   │  │ 人回答（租约回到 active，重新计时）
                          ▼  │
                     waiting_human
                          │
   active / waiting_human 的其它出口：
     release            → released（Task 回到 todo；blocked=True 时置为 blocked）
     超过 expires_at     → expired （Task 回到 todo；连续过期达到上限时置为 blocked 并通知人）
     人下达 stop         → revoked （Task 置为 blocked）
```

Task 状态映射：领取时 `ready → running`；等待人期间保持 `running`；其余见上图。
租约结束后令牌立即失效，任何带旧令牌的调用都被拒绝。

### 3.3 Agent 侧操作

MCP 角色 `work/claim`。

| 工具 | 作用 | 关键返回 |
|---|---|---|
| `next-task` | 登记在线并领取下一张可执行的自动 Task | 租约、Task、执行入口、固定指令；没有任务时返回原因与建议的再来时间 |
| `claim-task` | 领取指定 Task（含人工模式的 Task） | 同上 |
| `report-progress` | 汇报一句进展并续租 | 新的到期时间、当前控制指令、待取的答案 |
| `ask-human` | 提出问题或请求批准，进入等待 | 等待状态与建议的再问间隔 |
| `submit-task` | 请求完成 | 通过则 Task 置为 done；证据不全则返回缺什么，租约继续有效 |
| `release-task` | 主动放弃 | Task 回到待领或置为阻塞 |
| `register-agent` | 声明 Agent 种类与唤醒方式（接入时用） | 在线记录与一次可达性探测 |

领取后的工作方式不变：进入租约里给出的执行角色（`work/task-execution` 或 `work/root-task-execution`），
读 `brief.md` 与 `inherited.md`，用 `notes.md` 记可恢复的状态，在发布子角色里写 `findings.md` 与 `acceptance.md`。

每次返回都带 `control`：

| `desired` | Agent 应当 |
|---|---|
| `continue` | 继续 |
| `pause` | 停下当前动作，把进展写入 `notes.md`，稍后再汇报 |
| `stop` | 立刻停止并不再写入；租约已被收回 |
| `wait` | 正在等人回答，按建议间隔再问 |

`control.note` 是人给出的方向调整，一直有效到下一次调整，不会被暂停或继续覆盖；
`control.pause_reason` 只在暂停时出现。Agent 在下一次汇报里回传 `control_revision`，OC 据此记录「已送达」。

Agent 提问后若人已回答而 Agent 尚未读到，再次调用 `ask-human` 会先返回这条答案而不是覆盖它。

### 3.4 人侧操作

MCP（Work 角色，供用户的主 Agent 使用）与 HTTP（供 Cockpit 使用）是同一组应用操作的两个入口。

| 操作 | MCP 工具 | HTTP |
|---|---|---|
| 看租约与时间线 | `task-lease` | `GET /v1/work/lease` |
| 停止、暂停、继续、改方向 | `control-task` | `POST /v1/work/lease/control` |
| 回答问题 | `answer-task-question` | `POST /v1/work/lease/answer` |
| 派发总览（暂停状态、等待中的任务、Agent 可达性） | `dispatch-status` | `GET /v1/work/dispatch` |
| 暂停或恢复派发（全局或单个项目） | `set-dispatch-pause` | `POST /v1/work/dispatch/pause` |
| 叫一声 | `ping-agent` | `POST /v1/work/agents/ping` |

### 3.5 领取资格

按顺序判定，任何一条不满足都不发任务：

1. 调用者对该项目有写权限（沿用现有授权）。
2. 全局与该项目的派发都未暂停。
3. Task 处于就绪。`next-task` 只取自动模式且执行材料已提交、可派发的 Task；`claim-task` 可取任意就绪 Task。
4. Agent 种类匹配：Task 的 `execution.hand` 为空时任何 Agent 都可领；否则调用者声明的种类必须与之相同，
   或是 `hands/adapters/agents.json` 里同一条目的别名。
5. 该 Task 没有未结束的租约。
6. 执行入口可解析（`task_execution_descriptor` 不报错，分配里的图版本仍有效）。

多张 Task 同时满足时按 Task 编号从小到大取。领取在一次数据库写事务内完成；并发的第二个领取者会撞上唯一索引并得到「已被领取」。

### 3.6 期限与回收

| 参数 | 默认 | 环境变量 |
|---|---|---|
| 租约时长 | 900 秒 | `OC_WORK_LEASE_TTL_SECONDS` |
| 建议汇报间隔 | 时长的三分之一 | 派生 |
| 等待人时的时长 | 7 天 | `OC_WORK_LEASE_WAIT_SECONDS` |
| 连续过期上限 | 3 次 | `OC_WORK_LEASE_MAX_EXPIRIES` |
| 无人领取的提醒阈值 | 1800 秒 | `OC_WORK_UNCLAIMED_ESCALATION_SECONDS` |
| 每个 Agent 同时持有的租约数 | 1 | `OC_WORK_LEASE_PER_AGENT` |
| 是否向来领的 Agent 发放自动 Task | 关 | `OC_WORK_PULL_DISPATCH` |

`OC_WORK_PULL_DISPATCH` 是切换前的总闸。关闭时 `next-task` 返回 `disabled`，也不产生可领与无人领取的 Message，
旧的派发路径不受任何影响；按名字领取（`claim-task`）不受它限制。测试部署机打开它做验证实验，阶段 5 把默认值改为开并删除这个开关。

回收在每次领取、汇报和查看时顺带完成。无人领取的提醒需要周期性触发：`sweep` 操作幂等，
发放开关打开时由 OC App 服务进程里的一个后台线程定时执行，间隔是提醒阈值的四分之一，限制在 30 到 300 秒之间。
它放在服务进程里，是因为只有这里发布的 Message 会经过通知扇出。`POST /v1/work/dispatch/sweep` 可手动触发。

### 3.7 完成判定

`submit-task` 调用现有的 `completion_decision`。证据不全时不改变任何状态，只记一条 `rejected` 事件并把缺项返回，
Agent 补齐后可再次提交。证据齐全时在同一操作内把 Task 置为 done、结束租约、发完成 Message，并为因此变为就绪的下游 Task 发布唤醒。

自动 Task 置为 done 的权限从「Prefect 身份」改为「持有有效租约且通过证据判定」。
旧路径在下线前保留原有判断，两者并存。

### 3.8 约束力来自哪里

- 只有 `submit-task` 能让自动 Task 完成，而它要求有效令牌。被收回租约的 Agent 无法完成任务。
- 令牌不可猜测、只在领取时出现一次，其它会话拿不到。
- Task Context 的写入目前只按项目权限校验，不校验租约。被收回的 Agent 理论上仍能写 `findings.md`，
  但文档写入带 etag 与作者，且不会导致完成。切换完成后应把结果文档的写入也改为要求有效租约（见实施计划阶段 5）。
- Agent 在本机的动作 OC 管不到。有钩子的 Agent 可用工具调用前的钩子向 OC 查询租约是否有效，无效则拦截；
  钩子包属于后续阶段。

---

## 4. 唤醒

### 4.1 载体：持久 Message

唤醒沿用 2026-11-07 三档设计里的做法：OC 先提交一条持久 Message，通知扇出把「有 Message」这件事送出去，
送达不等于完成。新增五种 Message：

| 类型 | 种类与优先级 | 何时发 | 何时结束 |
|---|---|---|---|
| `work.dispatch.available` | update，normal | 某项目出现可领的自动 Task，且该项目没有未结束的同类 Message | 该项目不再有可领的自动 Task |
| `work.dispatch.unclaimed` | action_required，high | 可领的 Task 超过提醒阈值仍无人领取 | 被领取或 Task 不再可领 |
| `work.lease.waiting` | action_required，urgent | Agent 提问 | 人回答、租约结束 |
| `work.lease.blocked` | action_required，high | 连续过期达到上限、Agent 以阻塞放弃、人下达停止 | Task 再次被领取或完成 |
| `work.lease.completed` | update，normal | Task 经租约完成 | 人确认 |

每个项目同一时间最多一条 `available`，人的收件箱不会被逐任务刷屏。
Message 正文只有固定指令：「用已连接的 OC MCP 进入 `work/claim` 并调用 `next-task`」，不含任务内容。

### 4.2 六级唤醒与 OC 的工作

| 级 | 方式 | OC 侧实现 |
|---|---|---|
| L1 | MCP Events | 在 MCP 端点上把未结束的 `work.dispatch.*` Message 作为事件源暴露；依赖 Contexture 传输层支持，列为独立阶段 |
| L2 | 厂商触发接口 | 已有：`AgentNotificationPublisher` 的路由。路由的最低优先级配置为 normal 即可收到 `available` |
| L3 | 所在渠道 @ | 与 L2 同一接口，按渠道新增适配器 |
| L4 | 会话内驻留（钩子） | Agent 在停止钩子里调用 `next-task`；OC 无需额外实现。钩子包属于后续阶段 |
| L5 | 定时心跳 | Agent 的定时任务调用 `next-task`；OC 无需额外实现 |
| L6 | 人一键唤醒 | `unclaimed` Message 经现有 Web Push 送到人；界面提供复制即用的一句话 |

所以 L2、L3、L5、L6 在本设计落地后即可工作，L4 只差分发钩子包，L1 等传输层。

### 4.3 可达性：声明加实测

Agent 在 `register-agent` 或 `next-task` 里声明自己的唤醒方式（`events`、`provider`、`channel`、`session`、
`heartbeat`、`human`）与心跳间隔。OC 记录但不轻信：

- **叫一声**：人或接入流程调用 `ping-agent`，OC 记下探测时间并发一条 `available` 风格的提醒；
  该 Agent 下一次调用 `next-task` 即视为应答，记录用时。
- **持续观测**：每次 `next-task` 都更新最近调用时间。

界面只显示由此派生的一个状态：

| 显示 | 判定 |
|---|---|
| 随叫随到 | 声明为 events、provider、channel、session，且最近一次探测在 2 分钟内应答 |
| 每 N 分钟查看一次 | 声明为 heartbeat，且最近一次调用距今不超过两个心跳间隔 |
| 需要你提醒 | 其它情况，含从未应答、超期未见 |

### 4.4 无人领取时

后台线程定期检查每个项目最早一张可领 Task 的等待时间，超过阈值就发 `unclaimed`。
没有任何在线记录的用户首次出现可领 Task 时立即发，不等阈值。

---

## 5. 接入

`/api/setup` 合同与 `hands/adapters/entrypoints.json` 分两步变化。

阶段 4 只增补，旧客户端与前端校验不受影响：

- 目录新增 `wake_levels`（六级唤醒方式及含义）与 `agent_wake`（Claude Code、Codex、Pi、Copilot、通用 MCP 的唤醒声明）。
- 每个接入目标新增 `wake`：能达到的唤醒方式、默认方式、依据来源、是否经真机验证。目前全部标为未验证。
  校验规则：`human` 必须排在最后；只有通知适配器为 supported 的目标才能声明 `provider`。
- `/api/setup` 新增 `dispatch` 段：`work/claim` 的工具引用、四步接入步骤、心跳的三档间隔与交给 Agent 的定时任务指令模板、
  给人一键唤醒用的一句话。每个 Agent 条目带上自己的 `wake`。

阶段 7 再做删除：档位收为 `connected` 与 `dispatchable` 两档，删掉 `managed` 及 `oc enroll --managed`。

Agent 按合同自己完成三件事：连接 MCP 并授权；选择并设置唤醒方式；调用 `register-agent`，随后由一个新会话应答探测。

---

## 6. 自动执行改道

| 原来 | 改为 |
|---|---|
| Prefect `dispatch_ready` 每 15 秒扫描并创建 run | 不需要派发。Task 就绪即可被领取；状态变化时发布唤醒 |
| Prefect `execute_task` 开 Omnigent 会话并轮询 | Agent 领取后自行执行并汇报 |
| Prefect 挂起与 `reconcile_human_waits` | 租约的 `waiting_human` 与回答 |
| 失败重试 2 次 | 租约过期后自动回收重派，连续 3 次后阻塞并通知人 |
| 并发上限 4 | 每个 Agent 身份同时持有的租约数上限（默认 1，`OC_WORK_LEASE_PER_AGENT`） |
| 接管与交还 | 不再需要。人可停止租约后自己或让另一个 Agent 用 `claim-task` 接手 |
| Runner、Host、工作区解析 | Agent 自己在本机的项目目录里工作；项目与目录的对应沿用 Project Binding |

项目级的开关就是该项目的派发暂停（`set-dispatch-pause` 带项目参数），不再读取旧的
`project_automation_policy`。Runner 与 Lane 表在阶段 7 随旧路径删除。

---

## 7. 数据

Object DB 新增迁移 `work.leases.v1`（追加在迁移清单末尾），五张表：

| 表 | 主键 | 说明 |
|---|---|---|
| `work_task_lease` | `lease_id` | 一行一次执行；`(project, task_id)` 上有未结束租约的部分唯一索引 |
| `work_task_lease_event` | 自增 | 进展时间线，只追加 |
| `work_task_offer` | `(project, task_id)` | 每张可领 Task 首次被提供的时间，用来判断无人领取多久 |
| `work_dispatch_control` | `scope` | `tenant` 或 `project://<slug>` 的暂停开关 |
| `work_agent_presence` | `agent_key` | Agent 在线与可达记录 |

不迁移旧数据。`automation_attempt_binding`、`task_session_binding` 及 Runner 相关表在阶段 7 删除前保持不动。

---

## 8. 模块落位

| 内容 | 位置 |
|---|---|
| 租约规则（状态迁移、资格、期限） | `oc_app/modules/work/policies/task_lease.py` |
| 应用服务 | `oc_app/modules/work/application/leases.py` |
| 存储 | `oc_app/modules/work/adapters/objectdb_leases.py` |
| 对外接口 | `oc_app/modules/work/api/facade.py` 的 `WorkLeaseAPI` |
| MCP 工具 | `oc_app/capabilities/work/claim.py`（Agent 侧角色）与 `role.py`（人侧工具） |
| Message 映射 | `oc_app/modules/work/application/lease_messages.py`，经 `MessageSink` |
| HTTP 路由 | `oc_app/http_api/routes.py` |
| 组合 | `oc_app/bootstrap/services.py`、`bootstrap/storage.py` |
| 接入合同 | `hands/adapters/entrypoints.json` 与 `entrypoints.py`、`distribution/bundle/setup.py` |

Work 不依赖 `automation/`、`hands/` 的任何代码。Agent 种类匹配与项目开关通过组合根注入的函数提供。

---

## 9. 安全与审计

- 令牌只在领取响应里出现一次；库里存 SHA-256。日志、事件、Message 都只写 `lease_id`。
- 持有者校验同时比较令牌与调用者所属用户，另一个用户拿到令牌也不能使用。
- 人侧控制操作要求项目写权限；回答问题与停止计入审计收据。
- 持有者的每次调用都重新校验项目写权限。手动触发清理只允许 owner；服务进程内的定时清理不经过接口。
- 来自 HTTP 的开关参数必须是真正的布尔值，字符串 `"false"` 会被拒绝而不是当作真。
- 进展、问题、答案、方向调整的文字有长度上限，写入前去除控制字符。
- Message 与通知事件不含任务内容、令牌或问题原文。

---

## 10. 失败与边界情况

| 情况 | 处理 |
|---|---|
| 两个会话同时领同一 Task | 唯一索引保证只有一个成功，另一个得到「已被领取」 |
| Agent 领了不做也不汇报 | 到期回收，Task 回到待领 |
| Agent 做完不提交 | 同上。产出文档保留，下一个执行者从 `notes.md` 与已有结果接着做 |
| 会话中途关闭后新会话接手 | 新会话领取时得到上一轮的问答与事件摘要 |
| 人回答时原会话已不在 | 租约回到 active 并重新计时；到期后回收，新执行者在领取返回里拿到问答 |
| 人在 Agent 工作时修改 Task | 租约保存领取时的 revision；提交时以当前 Task 的证据为准 |
| 租约已结束但 Task 没能移回看板（写入失败或进程中断） | 租约带着归还标记，下一次租约操作或清理会补做，Task 不会卡在 running |
| 人把被持有的 Task 移到阻塞 | 租约结束时不改动它，人的决定优先 |
| 人把被持有的 Task 移回待办 | 它不出现在可领队列里，也不触发提醒，直到租约结束 |
| 人解除阻塞后再次过期 | 连续过期的计数从解除之后重新开始 |
| 提交成功的同一瞬间人改了租约 | Task 已完成，租约重读后仍按成功结束，不向 Agent 报错 |
| 持有者被取消了项目权限 | 之后的汇报、提问、放弃都被拒绝，租约到期回收 |
| 人手动把 Task 标为完成或归档 | 持有者下一次调用时租约结束，返回 `stop` |
| 汇报与人的控制操作同时发生 | 汇报重新读取并再应用一次，不向 Agent 报错 |
| 依赖在执行中被改动导致 Task 不再就绪 | 提交时校验状态，不满足则拒绝并返回原因 |
| 派发暂停 | `next-task` 返回 `paused`；持有者下次汇报收到 `pause` |
| 通知适配器故障 | 不影响 Message 提交；Agent 仍可经心跳或人提醒来领 |

---

## 11. 待验证与未决

1. 图版本 pin：租约冻结了执行描述里的 Profile 版本。Agent 经 MCP 打开执行角色时是否读到同一版本，
   需要在测试机上对照受管图验证；旧路径里的「执行者能力证据」对 MCP 领任务不适用。
2. 各 Agent 对固定指令的遵从度：是否按间隔汇报、收到 `pause` 与 `stop` 后的表现。
3. 新会话与定时任务里 MCP 连接器是否默认可用。
4. L1 所需的 Contexture 传输层能力与 SEP-3415 的定稿情况。
5. 结果文档写入是否改为要求有效租约，及其对用户自己开的会话的影响。
6. Prefect 退役后 `work.automation` 这项付费能力的说法。
