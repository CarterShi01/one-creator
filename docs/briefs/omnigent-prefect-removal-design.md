# 下线 Omnigent 与 Prefect：需求重设计与删除方案

> 状态：实施中。分支 `feat/remove-omnigent-prefect`，删除前的状态打了 tag
> `pre-omnigent-prefect-removal-2026-11-10`（`f6764020`），需要对照或回退时以它为准。
>
> 决策：创始人 2026-11-10 决定 Omnigent 与 Prefect 一起彻底下线，并要求用新功能尽量满足原有产品需求。
> 同时确立一条规则：**自动化不属于 OC。OC 只记录其他 Agent 上的自动化任务信息，不执行、不触发。**
>
> 依据：[ADR 0154](../adr/0154-agents-pull-work-under-a-lease-and-omnigent-exits.md)、
> [领任务与唤醒设计](agent-pull-wake-detailed-design.md)。

---

## 0. 结论

| 被删除的 | 原来承担的 | 之后由谁承担 |
|---|---|---|
| Omnigent（Host、Session、Harness、工作台） | 在用户机器上开 Agent 会话、发消息、看现场、接管 | Agent 经 MCP 领任务并持租约执行；人经租约看进展、提问回答、叫停、改方向 |
| Prefect（三个 flow、`prefect-server`、`work-automation`） | 定时派发、执行一次尝试、重试、挂起恢复、并发 | 不派发：任务就绪即可被领；重试 = 租约过期回收；挂起 = 等人回答；并发 = 每 Agent 租约上限 |
| 自动化路由（Runner、Lane、默认执行位） | 决定哪台机器的哪个 Agent 跑哪个项目的任务 | Agent 声明自己服务哪些项目，按 Task 指定的 Agent 种类匹配 |
| OC 侧日程与自动化写入 | OC 创建、暂停、立即运行 Agent 上的定时任务 | 删除。OC 只登记 Agent 上报的自动化定义与运行记录 |

两个后果需要接受：

1. **没有终端、文件、diff 与完整对话。** 执行现场由 Agent 自己的界面提供；OC 只保留进展时间线、问答和结果文档。
2. **停止不是即时的。** 停止在持有者下一次调用 OC 时生效。

---

## 1. 原有需求逐条对照

需求来源：删除前的 `docs/design/40-runtime/task-automation-runtime.md`、`30-interfaces/task-automation-api.md`、
`40-runtime/agent-adapters.md`、`20-modules/project-workspace-lifecycle.md` 与 Cockpit 现有界面。

### 1.1 自动执行

| # | 原需求 | 新设计 | 状态 |
|---|---|---|---|
| A1 | 依赖满足且执行材料已提交的自动 Task 被自动执行 | Task 就绪即进入可领队列，发 `work.dispatch.available` 唤醒；Agent `next-task` 领取 | 已实现 |
| A2 | 每个 Task revision 只执行一次，重启不重复 | 每个 Task 至多一份未结束租约（数据库唯一约束） | 已实现 |
| A3 | 执行入口按 DAG 身份选 `task-execution` / `root-task-execution`，启动前重算 `inherited.md` | 领取时返回执行描述，并在真正持有后重算 `inherited.md` | 已实现 |
| A4 | 完成须有 `findings.md` 与 `acceptance.md` 的 PASS 行；普通用户不能把自动 Task 直接移到 done | `submit-task` 走同一证据判定；自动 Task 只能经租约完成 | 已实现；原「仅 Prefect 身份可完成」的判断改为租约 |
| A5 | 第一个回合只口头说明就结束时补发一次继续要求 | 提交被拒时返回缺什么；租约仍有效，Agent 补齐后再交 | 已实现 |
| A6 | 失败或取消的会话阻塞 Task | Agent `release-task(blocked=true)`；或租约连续过期达到上限后阻塞，并发 `work.lease.blocked` | 已实现 |
| A7 | 阻塞后「重新执行」：blocked → todo，新尝试，保留旧记录 | 同样操作；`attempt_no` 递增，旧租约与时间线保留 | 已实现 |
| A8 | 尝试结果与原因独立记录（active/blocked/succeeded） | 租约状态与 `close.reason` | 已实现 |
| A9 | Agent 需要人决定时，Message 告知人，回答后恢复 | `ask-human` → `work.lease.waiting`；人回答后租约回到 active | 已实现 |
| A10 | 人工接管自动执行、再交还 | 人停止租约（Task 阻塞），自己或让另一个 Agent 用 `claim-task` 接手；交还 = 把 Task 移回待办 | 由停止 + 按名领取覆盖，不再保留接管状态机 |
| A11 | 项目级开关、并发上限 | 项目级派发暂停；每个 Agent 的租约上限 | 已实现 |
| A12 | 默认执行位：项目 → 机器 → 已登记 Agent | Task 的 `execution.hand` 指定 Agent 种类；Agent 登记时声明自己服务的项目 | 本次实现：`register-agent(projects=...)` |
| A13 | 多机器：同一项目在不同机器上有目录 | 由各机器上的 Agent 各自声明项目；目录身份仍由 Project Binding 证明 | 不变 |

### 1.2 手动 Task 与会话

| # | 原需求 | 新设计 |
|---|---|---|
| M1 | 为手动 Task 新建会话、显式开始、关联已有会话、释放关联 | 用户在自己的 Agent 里说「去做 Task #N」，Agent `claim-task`；释放 = `release-task` |
| M2 | 「进入 Task 协作」后人工与自动用同一 Context 规则 | 领取即进入：同一执行角色、同一结果文档、同一证据判定 |
| M3 | 会话标题、项目归属标签 | 不再由 OC 管理 |

### 1.3 观察与控制

| # | 原需求 | 新设计 |
|---|---|---|
| O1 | 运行中心：运行中与需处理、自动执行历史、Prefect 与 Omnigent 可用性 | 派发总览 `GET /v1/work/dispatch`：暂停状态、被持有的任务、等待中的任务、Agent 可达性 |
| O2 | Task 执行面板：进展、待回答问题、发指令、停止、用量 | `GET /v1/work/lease`：时间线、当前问题、控制；`control-task`、`answer-task-question`。用量删除 |
| O3 | 工作台：对话、终端、文件、diff | 删除，不替代 |
| O4 | 「今日」里等你回答的项直达执行现场 | 直达 Task 详情的问答 |
| O5 | 手机端「工作现场」入口 | 删除；手机端从 Message 进入 Task 问答 |
| O6 | Agent 与连接：Host、会话列表、机器绑定 | Agent 卡片：种类、唤醒方式、实测响应、最近一次调用、叫一声；机器清单保留 |

### 1.4 接入

| # | 原需求 | 新设计 |
|---|---|---|
| E1 | `oc enroll --managed`：安装运行时、连接 Host、自检 | 删除。接入只剩 MCP 加唤醒方式（`/api/setup` 的 `dispatch` 段） |
| E2 | `oc agent <name>` 由 OC 启动受管会话 | 删除。用户用 Agent 自己的入口 |
| E3 | 三档 connected / notified / managed | 两档：`connected`（只连 MCP）与 `dispatchable`（能领任务）；`managed` 删除 |
| E4 | Workbench 用 OC 账号单点登录（OC 作为 OIDC 提供方） | 删除 |

### 1.5 连带功能

| # | 原需求 | 新设计 |
|---|---|---|
| X1 | 知识同步：从 Agent 会话收集证据 | 只保留 Agent 主动上传的来源（`upload`）；会话与 Agent 来源删除 |
| X2 | Team 能力获取：目标 Hand 验证引用一次真实运行 | 运行回执改为 Work 租约引用 `task://lease/<id>`，要求该租约已成功结束 |
| X3 | 定时日程（`work.scheduling`） | 依新规则：OC 只登记 Agent 上报的自动化。日程的创建、修改、暂停、立即运行接口删除，保留列表与详情（来自上报） |
| X4 | Resident 自动化：经 Provider 创建、修改、暂停、恢复、删除、立即运行 | 同上：只保留查询与 Agent 上报（`report`），写入与触发接口删除 |
| X5 | 付费方案中的「自动执行」 | 说法改为「Agent 自动领取并完成任务」，能力仍成立 |

---

## 2. 自动化登记（新规则落地）

OC 中「自动化」的含义收窄为一张登记表：哪些 Agent 上有哪些自动化（定时任务、触发器、钩子），
各自做什么、按什么节奏、最近一次运行的结果。数据只有两个来源：

1. **Agent 上报。** Agent 用 Resident 的 `automations/report` 上报定义，用运行上报接口上报每次运行的状态。
2. **人登记。** 不设单独入口；人让自己的 Agent 代为上报。

OC 不读取这些定义去做任何事：不按时间触发、不转发、不重试、不调用厂商接口。
唤醒（向 Agent 发「有任务可领」）是领任务合同的一部分，不属于自动化，保留。

---

## 3. 删除清单

见第 4 节的顺序；每一步结束时分支可运行。文件级清单由本次的代码清点得出，随提交更新在
[交接清单](omnigent-prefect-removal-handoff.md)。

## 4. 实施顺序

1. **新路径默认生效。** 去掉 `OC_WORK_PULL_DISPATCH`；`register-agent` 支持声明项目；自动 Task 完成只走租约。
2. **改造连带功能。** 知识同步收缩到上传；Team 目标验证改用租约；自动化与日程收为只读加上报。
3. **删 OC App 内的执行面。** Hands 角色、任务会话、自动化尝试、运行中心、Task 执行面板接口、OIDC、
   `enrollment-metadata`、`server-info` 的 workbench 段；对应 HTTP 路由与 MCP 工具；Message 类型 `automation.*`。
4. **删 Cockpit 界面。** 执行现场、运行中心、Task 执行面板旧实现、手机端入口；新增派发总览、Task 进展与问答、Agent 卡片。
5. **删客户端与接入。** `oc enroll --managed`、`oc agent`、`oc omnigent`、`oc connect`、桌面端执行开关、`managed` 档。
6. **删部署。** 原生运行时里的 `omnigent-server`、`prefect-server`、`work-automation` 三个进程，依赖环境与锁文件、端口、存储目录、备份项。
7. **删代码与依赖。** `hands/providers/omnigent/`、`hands/control/`、`hands/task_sessions/`、`automation/`，
   `prefect` 依赖；专属测试与门禁。
8. **数据。** 旧表（`task_session_binding`、`automation_attempt_binding`、`automation_runner`、
   `automation_lane`、`project_automation_policy`、Hands 的 Host 关联表）不再被任何代码读写，但本次**不删除**：
   迁移台账是只追加的，已应用的迁移从清单里消失会让存储拒绝启动；真正丢弃这些表要新增一个删除迁移，
   这会删除测试实例上的数据，需创始人另行确认。旧数据不迁移。
9. **文档。** ADR 0154 改为 accepted 并修订 ADR 0122、0126、0150；回写 `docs/design/`。
