---
doc: plan
title: "Task Publication 迁移规格与实施计划"
status: approved
owner: architect
summary: "以 Contexture 0.14 的 Publication 拆分 Task 执行、Task 结果交接与 Root 长期知识发布，同时保持 Work、Memory、Project 和 Kanboard 的既有 authority。"
design_refs: [context-role, context-storage, application, work]
last_reconciled: "2026-09-08"
---

# Task Publication 迁移规格与实施计划

## 0. 决策与目标

现有 `TaskContextRole` 把输入读取、执行续做、结果交接和验收收口写进同一段指令；
`ProjectContextRole` 又把长期资料查阅、文档政策、知识候选、Founder 审核和 Git 回执混在一个名为
`context` 的入口中。底层业务和存储已经分离，混乱主要集中在 Agent 能力表达和实际 Session 入口。

本次迁移采用 Contexture 0.14 的 `Role.publication`：执行 Role 说明怎样工作，Publication 说明怎样把本次
工作留下可接续、可审查的结果。它仍是渐进披露的 Role，不是析构函数、后台任务或新的存储 owner；只有
显式 Tool 调用产生副作用，服务端的完成门继续负责确定性约束。

终态新增五个类：

1. `TaskExecutionRole`：普通 Task 的执行入口。
2. `RootTaskExecutionRole`：继承 `TaskExecutionRole`，用于 DAG 唯一汇点。
3. `TaskPublication`：发布 `findings.md` 和 `acceptance.md`，供直接下游和完成门消费。
4. `RootTaskPublication`：先复用一个新的 `TaskPublication` 实例发布 Root 汇总结论，再进入长期知识判断。
5. `ProjectKnowledgePublication`：把 Root 中值得长期复用的内容提交为六文种候选，并如实处理 pending、
   rejected、approved 或 applied 结果。

同时把旧 `ProjectContextRole` 收敛为 `ProjectKnowledgeRole`：它保留跨 Task 的资料查阅、政策管理、候选
查询、审核与回执处理，不再承担“本次 Task 收尾”语义。

## 1. 架构边界

### 1.1 Role 图

```text
OC Application
├── WorkRole
│   ├── PlanningRole
│   ├── TaskExecutionRole
│   │   └── publication: TaskPublication
│   └── RootTaskExecutionRole : TaskExecutionRole
│       └── publication: RootTaskPublication
│           ├── task-result: TaskPublication
│           └── publication: ProjectKnowledgePublication
├── Team
│   └── professional Profiles
└── ProjectRole
    └── ProjectKnowledgeRole
```

`WorkRole`、`Team`、`ProjectRole` 继续是同级 root。Role 图不是运行时 Task DAG，静态 Role 实例不保存
project、task、Session、attempt 或审批状态。专业 Profile 仍由 Team 声明，Task 的选人和执行绑定仍由
Planning、Hands 与 Automation 的现有业务对象承担。

`ProjectKnowledgePublication` 的源码属于 Project capability，因为文档政策、候选和审核语言属于
Project；它由 `RootTaskPublication` 组合使用，不意味着 Work 获得 Project 文档 authority。

### 1.2 建议稳定 ref

| 责任 | canonical ref |
|---|---|
| 普通 Task 执行 | `work/task-execution` |
| 普通 Task 结果发布 | `work/task-execution/task-result` |
| Root Task 执行 | `work/root-task-execution` |
| Root 统一收口 | `work/root-task-execution/root-task-result` |
| Root 的 Task Memory 结果 | `work/root-task-execution/root-task-result/task-result` |
| Root 的长期知识判断 | `work/root-task-execution/root-task-result/project-knowledge` |
| Project 长期知识管理 | `project/knowledge` |

Session bootstrap 只给出当前 Task 的 execution ref。打开 execution Role 后，Contexture ACTIVE disclosure
提供它的 publication ref 和框架收口合同，Hands、Automation 与持久 Agent 指令不再复制输出步骤。

### 1.3 业务与技术 authority

- Kanboard：Task、生命周期、依赖边和由依赖派生的 Root 唯一事实源。
- Work：计划、DAG 校验、执行入口选择、Task Context 生命周期、直接前置交接和完成证据判定。
- Memory：Task Context Markdown 正文、稳定 URI、文件安全、锁、CAS 与归档后的读取。
- Project：六文种政策、目标解析、知识候选、Founder 决策、Desk 写入和 Project Git 回执。
- Hands：Session 创建/附加/激活、幂等消息投递和 collaboration receipt。
- Automation：Attempt、自动 Session 续做、证据恢复和自动完成。
- Contexture：Role/Publication 的声明、注册、选择和渐进披露；不保存业务运行状态，也不自动执行收尾。

Capability 只能调用本域 `module.api`；Domain 不依赖 Contexture。跨域业务协作仍在 composition root 注入的
Module API 之间完成，不能让 Work capability 导入 Project application、policy 或 adapter。

## 2. 业务流程

### 2.1 普通 Task

1. Work 由 Kanboard DAG 推导当前节点为 `task`，返回 `work/task-execution` descriptor。
2. Hands 在投递前调用 `prepare_context`，重算直接前置 Task 的 `inherited.md`。
3. Agent 打开 `TaskExecutionRole`，读取 `brief.md`、`inherited.md` 和所需材料，执行中维护 `notes.md`。
4. Contexture 的 owner contract 要求在结束前打开 `TaskPublication`。
5. `TaskPublication` 指导写入可审查的 `findings.md` 与逐项 `acceptance.md`；只有真实通过时才写独立
   `OC-ACCEPTANCE: PASS`。
6. Work 的 `completion_decision` 和 `move_task(done)` 继续确定性验证结果；指令不是唯一安全门。

普通 Task 不获得 `ProjectKnowledgePublication`，也不能通过 Project API 绕过 Root 直接创建长期六文种候选。

### 2.2 Root Task

Root 是 DAG 唯一汇点，不是另一类持久 Task。Work 由下游边推导当前节点为 `root`，选择
`work/root-task-execution`。单节点 DAG 的唯一 Task 也是 Root。

Root 先按普通 Task 规则执行，并按需读取整个 affair 的 Task refs 与各节点结果；不能假定
`inherited.md` 已包含所有传递闭包。收口时：

1. `RootTaskPublication` 先打开其 `TaskPublication`，把整件事的聚合结果写入 Root `findings.md`，并完成
   Root `acceptance.md`。
2. 再打开 `ProjectKnowledgePublication`，只挑选跨任务仍有复用价值的内容，按文种、目标和来源提交候选。
3. 候选必须以 Root `findings.md` 为来源；它通过 Root 汇总保留对普通 Task findings 的传递 provenance。
4. 没有值得长期沉淀的内容时，明确报告“不提出候选”，不能复制整段 transcript 或整个 Task Context。

Task done 只等待 Task 结果和 acceptance 完成，不等待异步 Founder 审核。知识候选处于 `pending` 或
Project Git 的 `approved` 状态时必须如实报告，不能伪装为 applied，也不能绕过审批。

### 2.3 Project 长期管理

`ProjectKnowledgeRole` 是跨 Task 持续存在的治理入口：读取六文种资料和实际目标、维护 storage policy、
查看候选、Founder 决策以及登记 Project Git 回执。它与 `ProjectKnowledgePublication` 使用同一
`ProjectAPI` 和同一套 application/policy/repository，不复制发布逻辑。

长期文种仍固定为 `product / design / adr / research / runbook / reference`。Desk 和 Project Git 仍是单写
目标，现有 pending → rejected/applied 或 pending → approved → applied 状态机不变。

## 3. 保持不变的合同

1. `memory://project/<project>/tasks/<task>/context/...`、`project://...`、Desk/Git 路径不迁移。
2. `spec.md`、`brief.md`、`inherited.md` 仍由流程管理；`notes.md`、`findings.md`、`acceptance.md` 仍在
   Task Context 中。
3. `inherited.md` 只编译直接依赖的非空 `findings.md`；不引入第二张 DAG、mailbox 或 Root membership 表。
4. HTTP 与 Cockpit 继续调用 Work/Project Module API；不代理 Contexture Tool，也不因 Role 改名搬正文。
5. Task Session 的 create/attach/activate、provider intent digest、delivery key、takeover 和 retry 语义不变。
6. Founder 审核、Project CAS、Desk 原子写、Project Git manifest/receipt 和 provenance 保持。
7. `ContextRole` 仍可服务 Goal 等真正的长期 Context，不做全仓机械改名。
8. `ProjectKnowledgePublication` 只贡献候选流程，不成为 Project 文档或 Task 输出的新 owner。

## 4. ordinary / root 选择合同

Work 提供一个结构化、只读的 execution descriptor，Hands、Automation 和测试都消费这一份结果。选择逻辑
只读 `get_task()` 已有的 `task["dag"]["role"]`：

| DAG role | execution | publication |
|---|---|---|
| `task` | `work/task-execution` | `work/task-execution/task-result` |
| `root` | `work/root-task-execution` | `work/root-task-execution/root-task-result` |
| `shared` 或未知 | fail closed | 不创建或激活协作投递 |

不能用“没有 upstream dependencies”判断 Root；源 Task 经常没有 dependencies，却仍有下游。Root 是没有
下游依赖者的唯一 sink。descriptor 至少包含 schema version、policy id/version、Task/Root ref、execution ref、
publication ref、Task revision 和 Context ref，供 collaboration receipt 与恢复消息复用。

## 5. 代码布局

```text
oc_app/capabilities/
├── work/
│   ├── role.py                 Work lifecycle tools + WorkRole
│   ├── execution.py            TaskExecutionRole / RootTaskExecutionRole
│   ├── publication.py          TaskPublication / RootTaskPublication
│   └── tools.py                Task Context 输入、notes 与结果工具
└── project/
    ├── role.py                 ProjectRole
    ├── knowledge_role.py       ProjectKnowledgeRole
    ├── publication.py          ProjectKnowledgePublication
    └── knowledge_tools.py      policy/read/propose/review/receipt Tools

oc_app/modules/
├── work/
│   ├── application/
│   │   ├── service.py          Work lifecycle facade
│   │   └── task_context.py     执行 descriptor、Context 编译与完成协调
│   └── policies/
│       └── task_collaboration.py
└── project/
    ├── application/knowledge_promotion.py
    └── policies/knowledge_promotion.py
```

迁移后的 capability 文件只声明 Agent 可见对象和薄 Tool adapter。输入准备、Root 判定、完成检查和
Root-only proposal gate 都必须在 Module service/policy 层成立，不能只靠 Role 指令或 UI 隐藏。

## 6. 实施 Wave

### Wave 0：冻结基线与文档

- 确认 `master == origin/master`，只保留已有未跟踪用户目录。
- 写本计划；实现完成时同步当前 design 章节。
- 冻结 Contexture 0.14 commit `a108b314bb3f37622fb082759f726468bbb09163`。
- 跑当前 Work Context、Task Session、Automation、Project promotion 和 application root 基线。

退出门：基线失败有清楚分类；本改造不以放宽既有安全断言开始。

### Wave 1：升级 Contexture

- `pyproject.toml` 改为 `contexture-mcp>=0.14,<0.15`。
- source lock 指向完整 40 位 `a108b314bb3f37622fb082759f726468bbb09163`。
- 通过现有 source manager 物化 `vendor/contexture`，重建 `uv.lock`。
- 先证明未接入 Publication 的现有 OC app 可编译、现有行为测试不回归。

回滚：恢复版本范围、source lock 和 `uv.lock`；不涉及业务数据。

### Wave 2：Work 业务合同与能力图

- 在 Work policy/application 中建立单一 execution descriptor 与 fail-closed Root 选择。
- 从巨型 `WorkApplication` 抽出 Task Context 协调对象，但保留 `WorkAPI` 外观与现有方法。
- 新增 Work execution/publication 类和窄 Task Context Tools。
- 新增 Project publication、knowledge role 与可复用 Project knowledge Tools。
- Work/Team/Project root 集合不变；编译新 Role 图并更新精确 tool/ref 断言。

退出门：普通、Root、单节点 Root 和 shared 图均有测试；Role declaration 不持有运行态。

### Wave 3：实际执行入口切换

- `TaskSessionApplication.start()`、`activate()` 使用 Work descriptor。
- Hands bootstrap 仅保留动态 Task facts、execution ref、Context ref、依赖和用户附加要求。
- Automation recovery 使用 binding 中已记录的同一 descriptor，不重新猜测 Role。
- 清理 Pi/持久 Agent 中重复的 findings/acceptance 静态规则，只保留如何进入 OC 合同的最小说明。

退出门：manual blank、manual activate、manual dispatched、automatic initial、automatic recovery 五条路径使用同一
ordinary/root 选择，并保留幂等 delivery/receipt。

### Wave 4：Root-only 长期发布与旧表面退役

- `ProjectKnowledgeApplication.propose()` 确定性拒绝非 Root Task。
- Root 候选继续要求同一 Task 的 `findings.md` 来源；不放宽为任意跨 Task ref。
- 删除 `TaskContextRole` 和 `work/context` Agent 表面。
- 以 `ProjectKnowledgeRole` 替换 `ProjectContextRole`/`project/context`；保留 Module API 与 HTTP compatibility。
- 全仓搜索并删除旧 ref、重复收尾指令和兼容-only 测试。

退出门：旧 Role/ref 无生产消费者；历史 Task Context 和 promotion 数据无需迁移即可读取。

### Wave 5：投影、文档与全量验证

- Role map 生成器读取 Contexture 编译后的 ACTIVE instructions，并遍历 Publication member，而不是只读
  `role.instructions`/`role.children`。
- 重编 capability manifest、Role map 和设计索引。
- 更新当前 design 为实际终态，执行文档、架构、模块合同、Work/Project/Hands/Automation 回归。

退出门：生成物 diff 可解释；架构闸无跨层 import；工作树只含本任务变更和原有用户未跟踪目录。

## 7. 测试矩阵

| 范围 | 必须证明 |
|---|---|
| Contexture 编译 | owner ACTIVE 提供 publication ref 和框架合同；完整 subtree 可打开嵌套 Publication。 |
| Work DAG | sink 才是 Root；单节点为 Root；shared/cycle fail closed。 |
| Task Context | 直接依赖交接、managed 文档保护、CAS、archive read-only、URI 与 view schema 不变。 |
| Task publication | findings 非空且 acceptance 有独立 PASS 才能完成；普通 Task 没有 Project publication。 |
| Root publication | Root 同时完成 Task Memory 汇总，并可从 Root findings 提交长期候选。 |
| Project promotion | 非 Root proposal 被拒；Founder、Desk CAS、Git manifest/receipt 和状态机不回归。 |
| Hands | blank create 不投递；activate/dispatch 记录相同 descriptor；重复激活幂等。 |
| Automation | 初始与 recovery 使用相同 ref；证据缺失先续做，再按原策略 blocked。 |
| API/HTTP | Work/Project public methods、Context URI 和 HTTP 路由兼容。 |
| 投影 | capability manifest 和 Role map 包含 Publication、组合后 instructions 和新 refs。 |
| 架构 | capability 只导入同域 Module API；Domain 无 Contexture；生成物为最新。 |

重点回归入口：`oc_app/tests/check_work_context.py`、`check_work_planning.py`、
`check_project_knowledge_promotion.py`、`check_task_sessions.py`、`check_task_automation.py`、
`check_application_root.py`、`check_architecture_disclosure.py`、
`tools/architecture/check_oc_app_architecture.py`、`tools/distribution/compile_capability_manifest.py --check`。

## 8. 删除、回滚与非目标

删除必须晚于消费者切换：`TaskContextRole`、`ProjectContextRole`、`work/context`、`project/context`、Hands 和
Automation 中重复的收尾 prose、旧 tool/ref golden。双表面只能存在于当前改造的短暂加法阶段，不能成为
长期两套 policy。

本轮不做：Planner engine 重构、Team reparent、Task/Root 新表、Task Context 正文迁移、HTTP endpoint 改名、
Cockpit 信息架构重做、Desk/Git 路由重做、审批放宽、自动 finish hook 或对任意外部 Agent 的 100% 合规承诺。

任一 Wave 失败时，只回滚该 Wave 的代码/生成物；Memory、Kanboard、ObjectDB 和 Project 文档无 schema/data
迁移，不需要通过删除用户数据回滚。

## 9. 实施记录（2026-09-08）

Wave 0–5 已完成：Contexture 0.14 source lock、execution descriptor、五个 execution/publication/knowledge
类、Task Context 协调对象、Hands/Automation 接线、Root-only knowledge gate、旧 Role 删除、capability ledger、
manifest、Role map 和 current design 均已落地。Automation recovery 优先使用 Task Session activation receipt
冻结的 descriptor；只有 v2 之前的历史 binding 才回退到当前 Work 推导。

Omnigent registered Agent 不保存 Task/Publication 协议副本。所有 bundle 的静态安全 bootstrap 从 provider
级 `OC-HAND-BASE.md` 单一来源确定性物化；生成器按目录发现 declaration，不感知 Agent 数量、名称或 roster，
并由部署与离线架构门执行 freshness 检查。具体 Role、Tool 与 Publication 始终由 MCP disclosure 和当前
Session 消息提供。

锁定 Linux 环境已通过 Work Context/Planning、Project domain/promotion、Task Sessions、Task Automation、完整
Application root、Work architecture、Runtime HTTP、Contexture compile、OC architecture/contract ledger、vertical
ownership、source lock 和生成物 freshness 检查。文档 validator 中由本迁移引入的 glossary 问题已清零；全仓
仍有四个与本任务无关的存量问题：重复 ADR 0134、Cockpit floorplan 缺 glossary 链接，以及两篇 research 缺
去锚定 banner。Golden contract 的 Work/Automation 路径通过；Workbench browser 路径受 WSL Node 12 阻塞，
其 Playwright 要求 Node 20 以上。未改动用户原有未跟踪目录 `.claude/` 与 `team/`。
