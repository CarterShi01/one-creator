---
doc: implementation-plan
title: "Cockpit Next 两条用户主流程：代码审计与逐层验收施工图"
status: draft-for-review
owner: cockpit
created: "2026-09-05"
baseline: "9082435fcdb1a53c657d90995c0e1e761ead1ead"
branch: "codex/cockpit-two-workflow-integration"
---

# Cockpit Next 两条用户主流程：代码审计与逐层验收施工图

## 1. 判断与本次交付

OC 已具备主干基础设施，也有真实 canary 证据；但距离“完整任务可以放心托管、只看今日”仍有业务契约和恢复机制需要补齐，不能只作为页面联调处理。

两条流程共用 Omnigent Session；需要项目管理时再共用 Project、Task、Team Context。手动现场不以 Task 或登记 Project 为前提：

- **手动开发**：找到现场 → 进入同一个 Agent 会话 → 聊天、处理批准、看文件与 diff → 必要时挂到 Task → 带着上下文继续开发。
- **自动交付**：提出结果与验收 → 规划并提交 Task/DAG → Prefect 自动消费 → Agent 按 Team 身份执行与交接 → 自动验证 → 需要人时进入今日 → 人处理后原任务继续 → 交付及沉淀。

缺口集中在三处：入口之间的契约漂移、运行结束与交付完成混淆、跨系统恢复和协作交接缺少完整证据。无需再引入编排框架，也不应恢复旧 WorkItem/WorkPlan/Squad/Runner。

基线审计完成了独立 worktree、实际调用链审计、11 项既有离线检查、5 个新增故障复现，以及本文的分步施工与 review 剧本。已运行检查与范围见 [基线证据](../evidence/cockpit-two-workflow-baseline-2026-09-05.json)。用户随后批准阶段 1A，安装/可见性增量已实施，见 [1A 验收说明](../runbooks/cockpit-machine-onboarding-stage1a-review.md)；**实机闭环未签收，后续切片未开始。**

阅读建议：先看 §2、§4、§9 确认方向；§3 是代码证据；§5–8 是实现约束；§10 是第一轮具体施工单。

### 用户补充后的第一步范围（2026-09-05）

第一步的起点调整为：**用户在某台机器上主动打开 Pi/Codex CLI，在任意工作目录开发；没有 Task，也未必已经登记 OC Project；Cockpit 仍须成为这些现场的统一操作面。** Task 关联是之后可选的能力，不是发现或操作 Session 的前置条件。

第一步因此覆盖安装接入、机器/账号身份、Agent 可用性、CLI 主动启动后的会话发现、双端操作、从 Cockpit 新开现场、断线恢复与卸载退出。已有北京 Pi 实验作为首个核查样本。自动 Task 的控制修复移到后续相关切片，不作为这个原始场景的验收门槛。

用户约定：每个小步实施前，用通俗语言说明设计、改动目录与影响范围、验收方式；用户明确说“开始”后才实施该小步。完成后测试并部署，提供真实用户体验路线，等待用户 review。通过后才提交到远端 master，不自动开始下一小步。部署需核对现网版本、保留回退物，不能覆盖其他已上线工作。

2026-09-05 追加：1A 的个人执行台入口小步已实现并部署，尚待用户 review；参见 [部署与体验路线](../runbooks/cockpit-personal-workbench-stage1a-followup-review.md)。CLI 双端会话与自动 Task 流程没有因此被视为完成。

阶段 1A 新发现的前置门槛：`configured_hands_provider()` 使用部署级 Provider 凭据，**不是**按 Cockpit 请求者动态授权；`RuntimeHostLink.owner_ref` 仅隔离 OC 关联记录，不能证明远端 inventory 同样按用户隔离。必须先完成手动用户/自动化服务的身份对齐设计与北京当前认证核验，再开始 1B；不能用共享管理员凭据掩盖这个缺口。

## 2. 当前架构各层到底负责什么

| 模块 | 在 OC 中的意图和实际位置 | 本任务应该怎样使用 |
|---|---|---|
| Goal / Project | 目标、项目意图、成员及项目身份；ProjectWorkspace 指定当前执行 Machine 和目录 | 项目是开发入口和运行作用域；把“这里能否开始工作”说明白 |
| Kanboard / Work | 唯一业务 Task、依赖图、评论和状态；ready 从依赖推导 | 所有持续工作留在同一看板；验收结果决定 done，不能从 Session 空闲直接推导 |
| Team / Contexture | Profile 是业务身份；Role 组织职责；Skill 是程序；Tool 执行确定操作；Hand 是执行器类型 | 规划时匹配能力，执行时真正打开所选 Role，复盘时走既有治理 |
| ProjectWorkspace / AutomationRunner / HostLink | 项目位置、Machine 上的 Hand→Agent 准入、Machine→Omnigent Host 映射 | 路由及就绪度是一条可解释的关系，普通用户不需要手填 Runner 或 Host ID |
| Prefect | 单 Task attempt、调度、重试、暂停恢复和运行并发 | 复用现有一个常驻 consumer；业务依赖仍从 Kanboard 读取 |
| Omnigent | Agent、Host、Harness、Session、消息、批准、文件、终端和用量 | 所有执行现场的操作面；保持浏览器直连 Provider，OC 不复制 transcript |
| Task Context | Work Module API 保留 Task Context view，正文位于 Storage Catalog 的 `task.context`；Agent 入口由 execution descriptor 选择 ordinary/root Role | 放 brief、运行结果、交接和判断材料，用 ref/etag 精确引用；`/v1/work/context` 只是 HTTP 兼容读投影 |
| Memory | 中心化的长期项目知识，MCP 读写并按需披露 | 放筛选后的稳定结论，不能作为每次执行的消息队列 |
| Git 项目 | 代码及应随项目交付的设计、接口契约、测试和 ADR | 版本化协作产物，交接必须指向 commit；不承担运行状态和私有 Context 的同步 |
| Distribution | 安装一个活的 OC MCP 注册及本机生命周期接线 | 保证实际运行账号/进程能访问 OC；目前不把全体 Profile 安装成一堆本机 agent 文件 |
| Cockpit Next / Panel | React/PatternFly 产品表面、查询缓存、路由恢复；Panel 聚合及转发 OC 用例 | 让人完成流程；UI 不另存 Task/Session 状态机，今日是注意力投影 |
| Resident Hermes / Schedule / Team Ops routines | Resident 助手和原生定时任务、Team Provider 的评测/优化日程 | 与 Task dispatcher 分工；不因接入 Omnigent 再启动一个 Resident，也不把全部日程迁到 Prefect |

自动派发当前的正确公式是：

```text
Task.assignee → Team Profile → Hand 快照 ────────┐
                                               ├→ 唯一 enabled Runner → Agent
Project → confirmed ProjectWorkspace → Machine ─┘                         │
                          │               └→ HostLink → Omnigent Host ────┤
                          └→ workspace ──────────────────────────────────┘
```

代码入口：[Work](../../oc_app/modules/work/application/service.py)、[Automation](../../automation/application.py)、[中心 Worker](../../automation/prefect_flows.py)、[路由](../../automation/control/application.py)、[Task Session](../../hands/task_sessions/application.py)、[Team](../../oc_app/modules/team/application/service.py)、[Distribution](../../distribution/plan/planner.py)。

需要保留的架构决策：ADR 0126 的三方权威，ADR 0129 的唯一 ProjectWorkspace，ADR 0130 的 Contexture-first Team Ops，ADR 0132 的独立 `oc-next` 产品入口。根 README 的 Lane/placement-env 说明已落后于 ADR 0129。旧 `docs/work/README.md`、ADR 0096、部分 team-discuss 正文含已退役模型，不能直接拿来做新实现模板。

## 3. 代码审计：哪些已通，哪些没有通

### 3.1 已存在并应该复用的能力

1. `work/planning` 已提供 `context / validate-plan / commit-plan`；先按结果划分任务，再匹配 Profile，生成有验收条目的 `brief.md`。`/do` 已指向这条路径。无需新建持久 Plan 系统。
2. Task 创建、移动、依赖增删、评论、归档及 DAG 查询均已有后端。Task→Session 的新建、关联、读取、释放已存在；手动新建默认不发送消息。
3. Prefect 已注册 `execute-task / scan-ready / resume-human-waits`。常驻部署按持久 Project policy 扫描，默认扫描周期 15 秒；不是缺一个 consumer。
4. Runner 启停、ProjectWorkspace 确认、路由匹配、Attempt 快照、接管与交还 CAS 均已有实现。
5. Workbench 已能将具体 Session 深链到 Provider `/c/<id>`，有 SSO、重载、独立打开及返回 Task/现场的上下文。
6. Task Context 已有 list/read/write/append、文本格式限制、etag、文件锁与原子替换；Memory 已有受范围控制的读写能力。
7. Team Ops 已有候选、draft、decision、评测回执和 Provider 原生日程，不需要为“团队协作”再造一套团队管理模块。

既有 [2026-08-31 实链记录](../evidence/project-workspace-runner-real-chain-2026-08-31.json)包含北京/新加坡 Pi、路由、接管交还、手动 Session 和恢复验证。它说明底座曾经跑通；不等于本次代码版本的 Next 用户旅程已经回归通过。

### 3.2 已确认的入口断点

| ID | 代码事实与用户影响 | 证据位置 | 归属层 |
|---|---|---|---|
| U1 | Next `CreateTask` 只提交标题、描述、mode；automatic 必须有 assignee，后端会拒绝 | `space-surface.tsx:291`；`WorkApplication._execution_metadata` | UI + Contract |
| U2 | Task Detail 只显示依赖数量；后端已有依赖/评论操作，Next 没有完整编辑、阅读、规划预演入口；Task Context 也没接入 | `space-surface.tsx::TaskDetail`；`panel/src/project-tasks.ts`；`work/planning_role.py` | UI + HTTP/BFF |
| U3 | Next 判断 `control_mode === "manual"` 才显示归还；后端实际返回 `human_control`，导致交还入口错误 | `space-surface.tsx:319`；`automation/domain.py` | Contract + UI |
| U4 | 自动绑定也显示“释放”，终态仍可看到创建按钮，已有绑定后不能继续从 UI 新建会话；所列手动新建只走空会话 | `space-surface.tsx::ExecutionPanel`；`TaskSessionApplication.release/create_manual` | UI 能力动作 |
| U5 | 新项目 policy 投影为 revision=0，Next 恰好禁用其启用按钮；后端首次创建需要不提交 expected_revision | `center-surface.tsx:42`；`RuntimeCenterApplication.runtime_center`；`set_project_policy` | 新项目准入 |
| U6 | 今日组装的 `decision_queue=[]`、`work_pipeline` 为空；`buildMessages` 未接 Task/Attempt/Session；Team draft 也未转成待办 | `panel/src/experience/assemble.ts:172`；`panel/src/project.ts::buildMessages` | 今日投影 |
| U7 | Today/Runtime/Task 查询只有 staleTime；全局关闭 focus refetch，没有定期刷新机制 | `web-next/src/query/{client,today.queries,runtime.queries,space.queries}.ts` | 实时体验 |
| U8 | 今日“完成判断”只写 triage mark；没有执行批准或恢复任务，也可能把尚未解决的事项藏起 | `today-surface.tsx::MessageDetail/M6TodaySurface` | 行为语义 |
| U9 | Runtime Center 获取最多 200 Session 后丢弃 cursor，再只保留最多 20 个 idle；绑定/attempt 同样有界；不能代表“所有现场” | `automation/control/runtime_center.py:178`及后续 join | 查询完整性 |
| U10 | `/learn` 仍示范 `memory/append({project,content,kind})`；实际 Tool 接受 `{uri,body,title}` | `commands/bodies/learn.md:49,65`；`capabilities/memory/role.py:14` | Agent 指令契约 |

完整文件：[任务页](../../cockpit/web-next/src/surfaces/space/space-surface.tsx)、[运行中心](../../cockpit/web-next/src/surfaces/workbench/center-surface.tsx)、[今日组装](../../cockpit/panel/src/experience/assemble.ts)、[今日 UI](../../cockpit/web-next/src/surfaces/today/today-surface.tsx)。这些是本分支静态代码的确定结论；本次没有用浏览器实际点击线上按钮。

### 3.3 执行与协作的承重缺口

| ID | 发现 | 证据及判断 |
|---|---|---|
| R1 | idle + 非零累计 usage 就会将 automatic Task 标记 done，没有交付/验收证据校验 | `automation/application.py::observe/complete`；离线复现。符合旧的一轮执行约定，但不足以满足本次完整交付目标 |
| R2 | `complete()` 没有重查控制权，observe 与 complete 之间发生接管仍能完成 Task | 同上；模拟交错后 Task=done、control=human_control，已复现 |
| R3 | HITL reconciler 只跳过 waiting_human；human_control、takeover_requested、return_requested 也可能被恢复 | `prefect_flows.py::reconcile_human_waits`；human_control 触发一次 resume 已复现。观察循环仍有控制权保护，不能夸大成必然继续执行，但 Prefect/OC 控制状态会冲突 |
| R4 | Provider 分两次 POST：先建 Session 再发 message。若中间崩溃，重试找到 Session 后只补 binding，没有核对/恢复首条消息 | `provider.py:548`；`TaskSessionApplication.start`；故障注入已复现。可能留下空闲、零 usage 的悬空任务 |
| R5 | commit_plan 创建 automatic Task 后才写 brief；底层 Kanboard adapter 也是先 metadata、再依赖边；中间可见不完整可执行工作 | `WorkApplication.commit_plan`；`KanboardWorkStore.create_task`；“ready 但没有 brief”已复现 |
| R6 | plan() 的注释承诺 live Agent/Host ready，实际只解析 HostLink、Agent 及 harness 兼容；没有读取目标 Host 在线及该 harness readiness | `automation/application.py::plan`、`automation/runtime.py::_host_for_machine/_agent`。运行中心的 readiness 投影不能替代 dispatcher 的准入检查 |
| R7 | 选定 Profile/Hand 会冻结在 Task/Attempt，但 `_task_message` 没有 Profile ref 或打开该 Role 的要求；registered Agent 由 Machine+Hand 复用 | `TaskSessionApplication._task_message`；`automation/control/application.py`。能证明选了谁，不能证明执行进程实际加载了谁的指令和工具 |
| R8 | 一个 Project 只有一个当前 workspace；并发按 Project 与 Runner 分别计数。多个不同 Hand 或人工会话可能同时写同一 checkout | ADR 0129；`prefect_flows.py::active_dispatch_counts/dispatch_ready`。缺代码写入隔离，不能直接扩大并发 |
| R9 | Kanboard revision 使用 date_modification，校验与写入分成 RPC；Task create 幂等是 metadata 查找；Session create 恢复是列表查标签 + 进程内锁 | `kanboard.py::_verify_revision/create_task/move_task`；`TaskSessionApplication.start`。不能把顺序重试通过解释成跨进程、跨系统 exactly-once 或原子 CAS；需故障注入验证 |
| R10 | dispatcher 计数最多读 200 runs；暂停任务占计数；reconciler 先全局读取最多 200 paused runs 后才过滤标签 | `prefect_flows.py`。规模增大存在漏读、容量/公平性问题，需要分页、服务端过滤与界限披露 |
| R11 | Task 执行流程失败/超时会返回 blocked 结果；普通 Python return 可让 Prefect flow 正常结束 | `execute_task`。需将“调度尝试结束”“业务失败待处理”分开显示；异常发生在 begin/create 时也要有可恢复说明 |
| R12 | Worker healthcheck 只探 Prefect API /health；服务 healthy 不能证明扫描和恢复器在工作 | `automation/runtime/compose.yaml`。应展示最近成功扫描、调度和恢复时间，不能只靠容器绿灯 |

R4/R9 的修复须考虑上游真实合同：固定版本的 Session 创建没有 OC 所需的服务端唯一 intent/result 合同；OC 的列表标签查找不是该合同。先定义不确定状态、恢复与人工处理，再决定是否做窄的上游补丁。不要为消除一个重复 Session 风险重建整套自研 Runner。

### 3.4 本次验证的含义

- 既有 11 项检查：Work、planning、Task Sessions、automation、Runtime Center、ProjectWorkspace、Automation Control、Task Context、Team assignment、join persistence 通过；Task Execution 检查失败。
- 失败原因是测试 `Sessions.Actor` 只有 founder、缺少 permissions。它是测试替身漂移，不能据此断言线上接口必然崩溃。第一层修复应该使用真实 Actor DTO。
- 另跑仓库卫生门禁失败：基线 Git 已跟踪 `.gen/oc-app-goal-declarations.v1.json`，而 `check_repository_hygiene.py` 又将其列为 retired path。这是原有生成物与门禁冲突，本轮保留并记录，不把删除该文件混入工作流程方案。
- 新增 [离线审计脚本](../../tools/verification/audit_workflow_seams.py)用真实 application + 内存 provider/临时 Context，5 个场景均复现缺口。返回码 1 表示发现未满足的目标，不是脚本崩溃；其中交付判定属于新目标验收，不是旧合同回归。
- 只读 `docker ps` 看到本机 `oc-app/kanboard/prefect/work-automation/omnigent-server` 均 healthy。没有核查所有远端机器的 OS 登录态、运行账号、MCP 连通、模型回合、浏览器动作或部署代码 SHA。
- 本次没有运行全套 UI build/e2e，没有启动新的生产任务，没有修改生产 policy，没有部署。历史实链、此次离线复现和待做实机验收分别记录，不互相代替。

## 4. 两条用户旅程怎样呈现

### A. 手动开发：从现场进入，随时与 Task 关联

**已有现场**：工作台 → 按机器/Agent/项目找到会话 → 继续聊天 → 查看变更/终端/文件 → 关联 Task 或回到关联 Task。

**从项目开始**：Project → 开始开发 → 展示已确认的工作位置 → 选可用 Agent，可选 Team Profile → 创建空会话或“带任务开始” → 自动进入该 Session。

产品上应有三个清楚的开始方式：继续已有会话、空白开发、按 Task 开发。短时探索不强制创建 Task；跨会话工作再挂入看板。不能为了选机器而要求用户理解 Runner。

手动工作的验收不是“iframe 加载完成”，而是：在正确机器、正确项目、正确运行账号上，发送消息产生真实代码变更；本机和 Cockpit 看到同一会话；刷新/重登能恢复；批准、停止与继续按该 Harness 的真实能力可用。

自动 Session 上的“处理一次批准”和“接管整个任务”应分开。前者在 Omnigent 原批准对象中处理；后者需先取得 durable human_control。当前嵌入页面本身不是只读权限边界，Provider 仍允许操作，因此“禁止未接管自由写入”必须有 Provider 可执行的策略，不能只靠隐藏一个按钮。若固定版本不能实现，先明确能力限制并单独补窄接口。

### B. 自动交付：用户提交工作，之后主要看今日

```text
提出结果与验收
  → 规划预演（任务、依赖、Profile、交付物、能力缺口）
  → 提交完整的可执行材料
  → Prefect 消费 Ready Task → Omnigent 执行
      ├→ 结果 + 验收证据 → 完成 Task → 放行后继
      ├→ 需要判断 → 今日 → 用户处理 → 原 Attempt/Session 继续
      └→ 暂时故障 → 有界重试；无法自动恢复 → 今日解释原因
  → 最终集成/验收 Task 完成 → 用户收到交付摘要
```

今日每条事项要直接回答：什么项目和任务、为什么需要我、推荐怎样处理、处理会影响什么、依据是什么、处理后谁继续。普通成功放在“状态更新”；后台重试和短时离线不反复打断用户。必须区分等待人、等待依赖、等待运行资源。

任务看板回答“整体走到哪里”；工作台回答“具体现场正在发生什么”；今日回答“我现在需要做什么”。Team 的入口保留在任务负责人、能力详情、咨询/讨论及学习候选处，而不是要求用户每轮先去 Team 页面配置团队。

## 5. “所有机器上的 Agent”必须有明确支持范围

Omnigent Agent 定义、在线 Host、已认证的某 Harness、活跃 Session 是不同事实。机器登录了某软件，并不能证明后台 Host 使用的是同一个 OS 用户和登录状态。

| 现场类别 | 本期处理方式 | 验收依据 |
|---|---|---|
| Omnigent 管理的 CC/Codex/Pi/Hermes Session | 直接进入同一 Session；补完整索引和动作能力 | Session ID、Host、项目目录一致；真实双端往返 |
| 尚未运行、已安装并登录的 CLI | 从对应账号通过 Omnigent 支持的 wrapper/harness 开始新会话 | 使用原账号能力；MCP、文件、批准、停止和重连实测 |
| 外部 CLI 的历史会话 | 对支持 source 提供明确的导入/恢复步骤 | 告知这是历史导入还是原 live 会话；保留 source 身份 |
| 未经 Omnigent 启动、仍在运行的任意进程 | 逐 Harness 验证 attach 能力；不能承诺无缝收养所有活进程 | 不重复启动、不双重发送、不把复制 transcript 冒充实时接入 |
| Windows 原生 | 逐项验收支持的 SDK/CLI 路线；需要 native tmux/TUI 的路线单列 WSL | 固定上游 README 明确区分；Host 和项目路径合同也要同时验证 |
| Resident Hermes | 保持既有 Resident 入口及唯一 Home，单独显示其会话来源 | 当前源码没有通用 observer-only 外部 Resident 收养接口，不用第二个 Hermes 替代 |

OC 当前 workspace 路由检查要求 `/` 开头的路径，不能直接接受原生 `C:\\...`。Windows 手动入口、自动 ProjectWorkspace、WSL 文件路径是三个必须明确验收的组合。第一轮不借“支持 Codex”隐含“支持所有 Windows Codex 场景”。

固定上游核对：[`8ad8c7bd7` 源码](https://github.com/omnigent-ai/omnigent/tree/8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e)、[`harness_capabilities.py`](https://github.com/omnigent-ai/omnigent/blob/8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e/omnigent/harness_capabilities.py)、[`session_import/models.py`](https://github.com/omnigent-ai/omnigent/blob/8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e/omnigent/session_import/models.py)。本地 checkout 已核对等于锁定 SHA；该代码支持若干本地历史 source，但不等于任意外部进程接入。平台结论来自该固定版本，不据上游 main 推测。

## 6. 三个必须先定清楚的业务契约

### 6.1 Ready 是依赖满足，dispatchable 还需要执行材料与资源完整

保留 Kanboard 的 ready 推导；另提供按请求计算的 dispatchability 解释，复用执行时同一个 resolver：

```text
dispatchable = automatic + dependencies_done + committed_materials
             + valid_profile_and_hand + confirmed_workspace
             + enabled_policy + unique_runner + live_host_harness_ready
             + available_capacity
```

这不是新任务状态机。Task 仍然在 Kanboard；检查结果是带来源和观测时间的派生投影。

规划提交必须先形成稳定任务身份，再完整写入依赖和 brief，最后才开放派发。建议用 Kanboard 内的提交准入标记保护该窗口，默认为不可派发；普通单任务也走同一提交协议。`commit_plan` 的 digest 继续用于幂等重试，必要的提交恢复 receipt 只保存外部写入进度，不保存第二份业务 DAG。重试要能补齐部分提交，不能静默建第二批卡。

Task/配置在 dispatch 到 begin 之间变化时重新验证；已有 attempt 按已冻结快照恢复。上游没有原子 CAS 的接口不能通过再读一次就声称原子，需要用 authority 端条件写或明确的串行命令边界与恢复协议兑现。此部分在代码修复前列出写入顺序及 kill points。

### 6.2 Session 一轮结束只触发结果检查

建议把自动化完成条件改为：**当次执行结果可追溯 + 所要求的验收通过 + 无未解决判断 + 完成写入时仍持有控制权**。Omnigent idle/usage 只是过程事实。

最小结果契约放 Task Context，例如 `runs/<attempt>/result.json`，按需包含：

```json
{
  "task_ref": "kanban://demo/_work/42",
  "attempt_ref": "pat_...",
  "session_ref": "...",
  "brief_etag": "...",
  "profile_ref": "team/dev-codex",
  "outcome": "succeeded",
  "artifact_refs": ["repo path + exact commit", "test receipt"],
  "checks": [{"criterion": "...", "evidence_ref": "..."}]
}
```

这是提议的交付证据，不是新 Task 表。字段和权限在该层设计 review 后固化；不同类型任务可以引用不同证据，不强制所有工作都有 Git commit。Agent 自称 succeeded 不足以自动验收：机器可判定的条件由验证器/可信测试回执核实，专业判断由独立 reviewer Task 负责，必须由人决定的条件才进入今日。

missing result、过期 brief、错误 attempt、检查失败都不能 done。可恢复的情况继续同一 Session 或按明确原因创建新 Attempt；短期不承诺任意错误都能自动修复。有界重试、最大运行时间和费用上限应有清晰结果，耗尽后进入今日。

需要同时补两个边界：其一，模型只是用普通聊天说“需要你确认”时未必产生 Omnigent elicitation，因此执行结果还需要结构化 `needs_input` 及问题/选项/影响的 Task 决策材料；不能只数 pending_elicitations。其二，所有 automatic Task 的 done 写入口必须共用完成校验，不能让执行 Agent 通过现有 `work/move-task` 绕过验收。人工明确接受或覆盖验收应有独立语义与审计，不能与普通拖动看板混同。

开始执行时冻结获准 brief 的 etag、Profile 声明摘要和输入版本，防止 Agent 改低验收要求后自证成功。必要的继续执行操作经窄的 Provider message/control 合同发送，携带稳定投递身份并复用原 Session；OC 仅协调投递和结果引用，不接管聊天记录。

任务之间的依赖放行也应依赖这个业务完成结果。大型工作的最终交付由最终集成/验收 Task 表达；不要靠“所有 Session idle”自动关整项工作。

### 6.3 今日是领域事项的索引，动作必须回到真正的 owner

建议新增薄的 attention 聚合读用例，复用现有状态源；返回 `source_ref / source_revision / project / task / attempt / reason / available_actions / evidence_refs / observed_at / availability`。

Omnigent 批准、Task 阻塞与结果待验收、Team draft 各有原始 owner。业务层决策若尚无权威对象，使用 Task 的决策材料和带 revision 的用例落地，不能把 triage mark 升格为批准结果。今日的稳定 ID 要含一次请求的身份/版本，避免旧的“稍后/已读”永久隐藏新的请求。

第一版可以深链到具体 Omnigent 批准或 Team draft；完成动作后重新读取来源，确认解决再从待处理中消失。“已读/稍后”与“批准/拒绝/回答/接管/交还/重试”分开，硬等待不能用“完成判断”假关闭。

查询先做可见页面的有界轮询、断线重读、动作后 invalidation 和分页，不必第一步就上全局事件总线。目标先登记为：健康网络下新增请求 15 秒内出现，动作确认后下一次刷新解除；待真实延迟测量后再确定 SLO。来源失败显示“该来源不可达”，不能显示“没有待办”。

Prefect pause/suspend 在是否退出进程、如何恢复执行方面有差别，实际改造应针对锁定 3.8.3 验证。[Prefect 官方说明](https://docs.prefect.io/v3/advanced/interactive)可作语义参考；不把 API state=Paused 当作运行进程已经停止的证明。HITL 与主动接管必须分别做暂停、重启和交还实验。

## 7. Team 怎样实际参与手动与自动工作

| 时机 | 用户/Agent 入口 | 复用的能力 | 必须能证明的结果 |
|---|---|---|---|
| 开始前 | “谁适合做”“请给方案” | `work/planning/context`、Team roster、咨询/讨论 Role | 按结果匹配 Profile；显示能力缺口，advisor 是规划视角 |
| 手动开发中 | 选 Profile / 请专家检查当前材料 | 真实打开 `team/<profile>`；小问题在本会话讨论 | 看到实际加载的 Role/ref；不能把同一模型扮演多角度称为多个独立 Agent 验证 |
| 自动执行前 | 由 Task assignee 驱动 | 相同的 Team Role + Task Context bootstrap | 身份、所读 brief、必要工具调用有证据；缺 MCP 时明确阻塞 |
| 独立成果/独立验证 | 拆 Task + DAG | 多个真实 Omnigent Session，各有 Task/Profile | 不同工作可独立重试、阅读相同版本材料并产生各自产物 |
| 会话内短分工 | 当前 Harness 支持的 native delegation | Omnigent/Hand 原生子 Agent | 有能力才启用；不为每个小分工强制建业务 Task |
| 协作争议/能力缺口 | 今日或 Task 的判断入口 | Task 决策材料；必要时 Team draft | 修改验收、重新分配和扩权分别处理 |
| 完成后 | “沉淀这次经验” | `/learn`、Memory append、Team Ops candidate/draft | 稳定知识附来源；共享能力变更继续经 draft/decision/PR |

运行 bootstrap 推荐只携带 Task ref、Project ref、Profile ref、brief ref/etag 和必要输入 ref。Agent 先打开所选 Profile，再按需读取 Task Context、Project Intent、相关 Memory 与 Git 文档。不要把全部 Team 或整个 Memory 预灌进每个 Session，也不要重新物化出一套 Profile 文件作为第二权威。

Profile 的 model/fallback metadata 不等于运行时已启用的模型/跨机 fallback；保持 ADR 0129 的精确路由。Team 声明变更也不能静默改变正在执行的 Profile 语义；应保留声明版本或内容摘要并明确何时允许重新加载。

`team-discuss` 中仍出现 `hermes -p <role>`、旧 `plan_commit` 等描述；Distribution 现在不分发 per-profile artifacts。应将其与当前 `/team`/Contexture 用例对齐，不能照旧正文启动一批未配置的进程。

## 8. Memory 与 Git 多文种协作怎样接起来

“沟通”按用途分三种，分别保留在合适的位置：

| 材料 | 权威与示例 | 交接规则 |
|---|---|---|
| 当次任务私有材料 | Task Context：`brief.md`、`inputs.yaml`、`runs/<attempt>/handoff.md`、`result.json` | 经 MCP 写入，文档 etag 防止旧版覆盖；关键交接带 Task/Attempt/Session/source refs |
| 项目长期知识 | `memory://...`：约定、已确定决策摘要、重复遇到的问题 | 挑选后追加并带来源；正式 ADR 以 Git 为准，Memory 引用和摘要不复制出另一份可独立修改的设计 |
| 正式交付文档 | Git：`docs/specs/<feature>.md`、接口 schema、实现说明、测试报告、ADR | 与代码一起 review，引用确切 commit；项目没有 OC 的接手人也能理解 |

例如一项功能按“设计 → 实现 → 独立验证 → 集成”协作：设计 Task 交出设计文档和 commit；实现 Task 在自己的分支读取该版本，交出代码及测试；验证 Task 读取该代码 commit，产出通过/失败及可复现证据；集成 Task 解决冲突、复核最终 commit，再形成交付。每个后继只依赖真正需要的产物。

这比把全量聊天复制进 Memory 更可追溯。Task 评论只记摘要和链接；详细讨论留 Task Context/Omnigent；批准的规范留 Git。文种可不同，语言也可不同，但 ref、版本和“哪份是有效版本”必须明确。

每个写入型 Attempt 使用独立 Git worktree/branch，冻结 base commit；handoff 给出 branch、commit、文件路径、测试依据和未解决问题。Reviewer 明确只读或单独修订分支。脏工作区、共享分支、旧 commit、冲突必须可见，不自动覆盖人的变更。非 Git 工作按资源采用互斥/串行策略，不能套用 worktree。

与 ADR 0129 的关系：优先使用其选定 Machine 上、同一项目根下的派生 worktree；ProjectWorkspace 仍是唯一项目位置权威。若 Omnigent 原生 worktree 能提供所需隔离就复用，并只保存 refs；若需要 OC 增加派生目录验证，也应限定在 Project workspace owner。未验收隔离前 Project 写入并发设为 1，人工写入也纳入协调。

**同一 Project 自动任务跨多 Machine 同时执行**超出了当前单 ProjectWorkspace 合同。先完成同 Machine、多 Session、多 Profile 的闭环。若确需跨机同项目并行，再单独设计可验证 checkout/input revision 和候选位置，扩展 ADR 0129；不能悄悄把机器塞回 Task 或恢复 Lane。手动多机现场收敛与自动跨机派发是两个验收维度。

## 9. 按盖房子的顺序交付与 review

每层交付一个可演示的纵向切片，提供变更 commit、运行地址、实际 Task/Attempt/Session refs、测试结果和回退点。开发完成、自动测试通过、实机演示通过、用户 review 通过分别记录；只有最后一项由用户决定，不自动勾选。

| 层 | 用户新增得到的能力 | 主要代码范围 | Review 时亲自操作 | 通过标准 |
|---|---|---|---|---|
| 0 地基测量（本轮） | 看清架构、断点和施工次序 | 本文、基线 JSON、离线复现脚本 | 确认两条流程及首轮 Agent/机器 | 现状/提议/未验证区分明确；每个关键缺口有代码证据 |
| 1 无 Task 的多机 CLI 现场闭环 | 从安装接入到主动打开 CLI，Cockpit 能发现并继续现场，也能在选定机器新开会话 | Distribution/Host 接入、Native Session 接线、Runtime 查询、Next Workbench | 北京 Pi 先验证：本机启动 → Cockpit 发现并聊天 → 回本机继续 → 断线恢复；再扩一台机器/Codex | 不要求 Task 或已登记 Project；机器/运行账号/目录/Session 一致；能区别安装、可运行和活跃会话；详见 §10 |
| 2 Task + Team + Context 闭环 | 能以明确负责人和验收创建任务、带材料开始、交接给另一会话 | Work planning/context HTTP、Panel/Contract、Task UI、bootstrap、`/learn` | 从项目创建 Task，选择 Profile，读/改 brief，绑定/新建会话，记录一次 handoff | U1/U2/U10、R7 修复；实际读取正确 Role/Context；提交完整性 R5 同层保护；双击/重试不建重卡 |
| 3 可靠自动执行底座 | 任务为什么能跑/不能跑说得清；重试不会乱跑 | Project policy/workspace、Runner resolver、provider delivery、Prefect、接管交还 | 新项目从未配置到 ready；断开 Host；在 create/message 间注入故障并恢复；接管交还 | U3/U4/U5、R2/R3/R4/R6/R9 通过；完整材料才派发；不重复启动、不静默丢消息；未知结果能定位 |
| 4 今日判断闭环 | 打开今日就能发现并处理真实阻塞 | attention 薄聚合、Today、动作回执/失效刷新、精确深链 | 保持今日打开；产生一条批准；进入原现场处理；回到今日；再产生第二条 | U6/U7/U8 修复；首次请求消失、第二次重新出现；来源故障不冒充空列表；拒绝/稍后语义正确 |
| 5 单 Task 自动交付闭环 | 下发一个任务，自动执行、验收、交付；需要人时只看今日 | result/acceptance 用例、Prefect observe/complete/retry、Task 展示 | 提交一个有文件和测试验收的 Task；插入一次决策；故意让测试失败后修复 | R1/R11 修复；idle 不误报完成；失败证据留存；用户处理后原链恢复；成功交付证据可打开 |
| 6 多 Agent 与 Git 协作 | 一项工作经过设计、实现、独立验证和集成自动推进 | planning DAG、输入/交接协议、worktree 隔离、Task Board | 审核一个 3–4 Task DAG；让一个后继失败重试；打开各分支和交接材料 | R8 修复；未完成输入不放行；不同 Profile 真正加载；多写者不互相覆盖；最终 commit 可复核 |
| 7 扩面与持续运行 | 扩到其余机器/Harness，长期运行后仍可信，结果能沉淀 | 接入矩阵、分页、公平性、Worker health、Team/Memory 回流、发布 | 多设备使用；过夜观察；恢复断线；审一份经验和能力候选 | R10/R12 通过；每个支持组合有实链证据；未支持明确显示；候选不直接改 live Team |

相邻层允许先做不影响行为的准备，但不把多个未经 review 的行为叠成一次大上线。自动派发扩面之前必须通过层 3–5；自动并行写项目之前必须通过层 6。

回退方式按层处理：

- Next 的 UI/入口问题回到上一个不可变 release；同源 Panel/Contract 变更须保留兼容窗口。
- 自动化问题先停新任务准入或 drain Runner，保留现有 Attempt/Session 与产物，显式处理已在执行的工作。
- 新的结果验收/准入字段先以版本化、禁用默认迁移；旧 automatic Task 标记为 legacy 待核验，不能静默按新规则放行。
- 文档、Git worktree 与交付材料保留；回退不删除机器上人的改动。数据库迁移先做可恢复演练。
- 产品地址继续是 `oc-next`，不包含 Legacy 域名切换。发布工件与本次开发 worktree 分离。

新字段或接口若同时被旧 Cockpit、Agent MCP 与中心 Worker 使用，先确认这三种调用者的兼容行为；不能只让 Next fixture 变绿。首轮固定一个隔离测试 Project，写代码的任务固定独立 worktree，预先登记可消耗的模型/时间预算和清理范围；每层的技术验收不自动授权扩到其他项目。

## 10. 第一轮：安装 → 本机 CLI → Cockpit → 本机的闭环

### 10.1 重新核对 Distribution 与北京 Pi 的结果

- `distribution/cli/oc::cmd_bootstrap` 安装 OC Client、注册 Hand 的 MCP 接口，但当前只检测 Claude Code/Codex；检测主要看命令或配置目录，不能据此证明已登录。默认将 `omnigent-host` 的 desired state 设为 absent。仅安装 OC MCP 不会自动把现场接到 Omnigent。
- `distribution/client/omnigent_host.py` 已有 install/login/pair/status/repair/leave；install 固定上游版本，pair 调官方 Host enable，可通过 `--machine` 建 RuntimeHostLink。未给 machine 时仅启动 Host；机器的 OC 稳定身份与 Host 身份关联仍须补齐到产品接入流程。
- `distribution/client/session_inventory.py` 当前只读取 CC/Codex 本地历史的 ID、cwd 等元数据，主要供 Project Adoption 使用；不支持 Pi，也不持续发现/控制活进程。不能将其扩成另一份 transcript 权威。
- 已找到的 `omnigent-pi-hy3-real-chain-2026-08-30.json` 证明了北京 Host 上 registered Pi 的真实模型回合，以及 Server 重启后的 Host 恢复；它没有证明“任意独立启动的裸 Pi 进程自动成为 Cockpit 的同一实时会话”。该方向仍需单独验证，不将历史实验清零，也不超出它的证据范围。
- 固定 Omnigent 源码 `pi_native.py` 提供 native TUI 经 Host daemon 创建/恢复 Session、绑定 runner、连接 terminal 的路径；`pi_native_bridge.py` 提供配套扩展与消息桥。接入它可以保留终端开发体验，但不等于安装 Host 后任意裸 `pi` 自动可控。

### 10.2 对用户的完整体验

```text
Cockpit「接入一台机器」
  → 按该机器 OS、运行账号执行安装/连接指引
  → 明确报告机器在线、哪些 Agent 已安装、哪些可运行、哪些仍缺登录/接线
  → 人在该机器的工作目录打开 Pi/Codex CLI
  → Cockpit 自动出现该会话，标明机器、Agent、目录、状态
  → 浏览器中继续发消息/处理批准/看文件，再回 CLI 继续
  → 也能从 Cockpit 选择机器、Agent、目录新开一个会话
  → 断线重连回到原 Session；停用/退出后如实显示状态
```

全程无需创建 Task。未登记 Project 的工作目录也可以形成现场；用户愿意时才关联 Project/Task。自动 Task 的唯一 ProjectWorkspace 约束不应误用为所有手动现场的限制。

### 10.3 第一层再拆成四个可独立 review 的小步

| 小步 | 设计和改动 | 用户怎样验收 |
|---|---|---|
| 1A 安装与可用性 | 复用 Distribution，把 OC Client/MCP 与 Omnigent Host 两种接入接成清晰指引；补 Pi 识别/引导；对齐 Machine、OS 账号与 Provider owner；分别呈现已安装、已连接、可运行 | 先以北京 Pi 核对现有安装，再验证可重复的接入过程；Cockpit 能解释“这台机器可用什么、缺什么”；不创建 Task |
| 1B 本机主动启动与发现 | 逐 Harness 明确启动接线；优先复用 Omnigent 原生桥；实现新 Session 的发现、去重和精确关联 | 在机器终端开始对话，Cockpit 自动出现并能打开同一现场；再次打开新会话不会串台 |
| 1C 统一操作面 | 支持按机器/Agent/目录找会话，浏览器与 CLI 往返，按能力提供批准、停止、文件与终端；补无需 Task 的新建会话入口、分页与刷新 | 北京 Pi 双端往返，再以第二台机器/Codex 重复；从 Cockpit 新开的会话确实在所选机器与目录执行 |
| 1D 生命周期与恢复 | 复用 Host 的 status/repair/leave，补 UI 对断网、退出和登录失效的解释；验证重连身份与现有数据保留 | 断网再恢复、退出 CLI、重启机器/Host、停用连接后，现场状态和可用动作正确，不误建重复会话 |

1B 的设计说明必须明确日常究竟怎样启动：直接 `pi/codex`、经原生扩展接入，还是经 `omnigent pi/codex` 的 CLI 入口。若需改变启动方式或安装启动钩子，先说明变化再等用户“开始”，不能默默替换原命令。已在运行但尚未接线的进程要单独说明支持的实时接入或恢复方式；只有历史记录的对象不能标成“正在运行”。

结合用户随后强调的低复杂度要求，**首期推荐使用 Omnigent 原生 CLI 启动入口**：安装引导配置好连接，用户在工作目录通过 `omnigent pi` / `omnigent codex` 打开熟悉的 CLI，或在 Cockpit 选择机器后新开现场。Session 从诞生时就有 Provider 身份，因此不依赖事后扫描和收养任意外部进程。目标是“一次接入，以后启动即出现”，不是要求用户手工登记每个 Session。启动命令需在目标机器实测；全套方案仍待用户说“开始”后实施。裸 CLI 的历史发现/既有活进程接入保留为明确的后续兼容项，不冒充首期已具备的能力。

安装 Agent 软件、Agent 账号登录、接通 OC MCP、接通 Omnigent Host、将活 Session 接入是不同动作。尽量在一个引导流程里完成，但分别检查并呈现结果；特别要验证 Host 服务的运行账号能看到用户实际使用的登录态和工作目录。

每个小步实施前重新给出简短设计、改动范围和验收动作，用户说“开始”后才实施。该层结束提供北京 Pi 与第二种 Harness 的实际回执、短操作说明、桌面/390px 截图或录屏、代码 diff 和明确的支持范围。

## 11. 验证方法与尚待确认的选择

离线基线可以在此 worktree 重跑（Python 环境按本机实际位置调整）：

```bash
PYTHONPATH=. /home/claude-user/workspace/one-creator/.venv/bin/python tools/verification/audit_workflow_seams.py
PYTHONPATH=. /home/claude-user/workspace/one-creator/.venv/bin/python -m oc_app.tests.check_work_planning
PYTHONPATH=. /home/claude-user/workspace/one-creator/.venv/bin/python -m oc_app.tests.check_task_automation
```

现有 positive tests 保留；五项审计场景在实施对应层时转成符合目标合同的回归断言。UI 测试至少跨越真实 Contract/HTTP schema，不能只返回随意构造的 fixture。关键故障以临时 Kanboard/Prefect/Omnigent 或隔离 canary 实链重复验证，特别是 `create → message → bind`、`observe → takeover → complete`、`plan cards → dependencies → briefs → enable` 三个窗口。

产品优先级按用户补充调整：先以北京 Pi 核对安装和无 Task 的 CLI 现场闭环，再覆盖第二台机器/Codex，然后进入 Task 自动化。实施中真正需要 review 的架构选择有三项：

- **完成标准**：采纳“交付/验收证明后 done”，替代当前一轮结束即 done；对应层 5 的明确行为变更。
- **自动跨机范围**：本期维持单 ProjectWorkspace，先同机多 Agent；若同项目跨机并行是首期刚需，需提前扩展层 6 的路由设计。
- **外部活会话**：先确认实际最重要的运行方式与机器，再验收原生 attach/导入路线；不宣称一个通用按钮就能接入所有进程。

后续按上述层逐步实现、调试和 review，而不是以“已有基础设施”“容器 healthy”或“历史 canary passed”替代两条真实用户流程的完成。

## 12. 2026-09-05 层 2–5 实施对账

本节记录实施后的事实，不改写上面的审计时间切片。

- 层 2：Task 创建已要求验收标准并接入 Memory-owned Task Context；依赖 Task 的 `findings.md` 自动编译进
  `inherited.md`。Agent 由 Work descriptor 进入 `work/task-execution` 或 `work/root-task-execution`，并通过
  声明的 Publication 发布结果。Task 与 Team 保持正交，未新增 Team 依赖，也未把 `/learn`/人工 Memory
  回流混入执行协议。
- 层 3：automatic Task 采用材料发布闩；Session 创建与首条消息可跨崩溃恢复；派发实时检查 Host 与
  harness；接管、交还和 HITL 恢复按 durable control mode 防竞态。
- 层 4：今日按请求组合 Task/Attempt/Session，硬阻塞必须回原 owner 解决；可见页 10–15 秒刷新，来源失败
  明示为数量未知。
- 层 5：idle+usage 只触发结果检查；非空 `findings.md`、`acceptance.md` 中独占行
  `OC-ACCEPTANCE: PASS` 和自动控制权共同决定完成；部分通过或阻塞说明不会误报完成。Attempt business outcome
  与 Prefect engine state 分开展示。普通 Task 状态操作不能绕过 automatic completion。
- “全部现场”实现保持不变；本轮只调整运行中心的“自动化现场”“运行配置”。层 6 的 worktree/Git 多写者
  隔离和层 7 的扩面、分页、公平性、长期健康仍按原计划留待下一阶段。

## 13. Review 发布记录

- 发布基线：远端 `master@45729a48`；本轮代码仍保留在
  `codex/session-workplace-stage2` 的未提交 worktree，等待 Founder review 后再提交。
- 核心服务快照：
  `/home/claude-user/.local/share/one-creator-deploy-workflow-l2l5-review-20260906a`；
  `oc-app` 与 `oc-work-automation` 均从该快照运行并复用原持久化 storage。
- Cockpit Next：`workflow-l2l5-review-20260906a`，地址仍为
  `https://oc-next.enjoyapier.cloud/`；Panel、登录门禁、静态深链和 SPA fallback 已通过公网 smoke。
- 发布时发现 Prefect 遗留 5,082 条早于本次发布的 dispatcher/reconciler 非终态维护运行，并在最终 Worker
  替换时产生 2 条孤儿 Running；仅这两类幂等维护流被标记为 `Cancelled`，未修改 `execute-task` 业务运行。
  清理后并发槽释放，两条新版本维护流均重新完成，2 分钟以上的遗留数为 0。
- 防复发：dispatcher 与 HITL reconciler 均限制为 120 秒，并在已有运行时采用 `CANCEL_NEW`；
  Task 执行流的并发、超时和业务状态语义没有改变。
- 生产只读核查显示 `algorithm_practice` 的 workspace 仍为 `unverified`，且没有 `default_runner_ref`；因此本轮没有
  静默替用户选择 Agent，也没有下发写项目的 canary。dispatcher 会按新合同 fail closed，待 Founder 在“运行配置”
  明确确认工作区和默认 Agent 后，再从 UI 创建最小 automatic Task 验收真实交付链。
- 自动门禁、Contexture、Panel、Next build/lint、核心 E2E，以及 Today/Task/Runtime Center 的桌面和移动
  a11y 均通过。仓库总账检查仍报告远端 master 已存在的 Account/Team capability ledger 漂移；本轮未越界修改 Team。

## 14. 2026-09-06 层 2–5 真实总验收

本节以 `origin/master@580ca7b0` 为基线，使用 `algorithm_practice`、Singapore L3、已登记 Pi Runner，
从 Cockpit Next 实际创建、依赖、重试并自动执行 Task。完整不可混淆的 Task、Attempt、Session/Binding、
文件、编译运行、运行中心和今日投影证据见
[真实验收回执](../evidence/task-automation-l2-l5-real-acceptance-2026-09-06.json)。

- 单 Task：Task #59 的旧 Attempt 明确写着 PARTIAL/read-only blocker，却被旧的“文档非空”门禁误判完成。
  修复沙箱重叠挂载和完成合同后，从 Cockpit 选择“重新执行”，系统保留五次旧 Attempt/Session，并以第六次
  Attempt 在真实 workspace 创建、编译、运行 `lower_bound.cc`，最终写入明确通过标记后才完成。
- DAG：从 Cockpit 建立 `#63 → #64`。下游 #64 不直接读取上游产物，只消费现有 Context Role/tool 自动编译的
  `inherited.md`，取得 `SOURCE-VALUE=42` 并产出 `INHERITED-VALUE=42`。这验证了既有 Task 文档协作机制，
  没有新增 Memory、mailbox、Team 耦合或第二套 DAG。
- 投影：运行中心“自动化现场”可见 #59/#63/#64 的机器、Agent、workspace、Project、Task 与 Session 入口；
  今日“状态更新”出现三条完成事实，Sources 为 2/2，成功工作没有进入 Founder 的“待我处理”。
- 边界：本轮不修改 Founder 上浮消息代码。当前 Pi 能力声明为 `elicitation: none`，所以没有伪造一次 native
  HITL 暂停/回答/原 Session 恢复；该链由并行 Founder/HITL 会话继续实测，不影响这里已经成立的 Task、DAG、
  Context、自动交付和只读状态上浮证据。

此次真实验收还发现并固化一个部署规则：Agent sandbox 的同一路径不能同时声明为只读与可写；可写声明已包含读取。
架构 readiness 门禁现在会拒绝重叠路径。源项目已有 `README.md` 修改被原样保留，本轮没有在该项目 commit 或 push。

最终待 review 发布为核心快照
`/home/claude-user/.local/share/one-creator-deploy-l2-l5-real-acceptance-20260906c` 与 Cockpit Next
`l2-l5-real-acceptance-20260906d`。运行中心只把每个 Task 的最新 Attempt 当作当前执行；旧失败 Session
显示为“历史失败”，不会继续占用“运行中与需处理”或 failed 摘要，但仍可从 Task 详情和自动执行历史打开。

## 15. 2026-09-07 层 3–5 续验收

以 `origin/master@0047b8f9` 为基线再次执行 `algorithm_practice` Task #65。第一次 Attempt 的 Pi 在口头说明
下一步后提前结束，系统没有用 idle/usage 误报成功，而是保留 Session 和原因并阻塞 Task。正式“重新执行”
创建第二个 revision/Attempt/Session；途中 Omnigent 读取曾真实超时一次，Prefect 复用同一 Attempt、binding、
Session 恢复，最终精确创建 22 字节目标文件并写齐现有 Context Role 的 findings/acceptance/notes，Task 才进入 done。

针对这次暴露的瞬时提前收尾，自动 flow 现在允许同一 Session 一次幂等继续：Provider 内部用有界 marker
判断 `posted/pending/responded`，不把 transcript 复制进 OC；第二个 turn 仍无证据才上浮，防止无限循环。
Worker 启动会回收超过五分钟的 dispatcher/reconciler 僵尸运行，且 reconciler 只维护每个 Task 的最新
Attempt。部署现场清除已确认的维护孤儿后，两项维护 flow 连续两轮正常结束。

今日链路同时完成两项校正：真实 HITL action 的 `entry=today` 现在能在执行台返回“待我处理”；同一 Task
新 Attempt 成功后，旧 Attempt 的阻塞信号按 Task ref 关闭并保留历史，今日只留下完成状态更新。全部精确
引用、hash、运行时间与未声明边界见
[层 3–5 续验收回执](../evidence/task-automation-l3-l5-continuation-2026-09-07.json)。
