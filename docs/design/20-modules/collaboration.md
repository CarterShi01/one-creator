---
doc: design
title: "身份与协作：Account、Authorization、Team、Hands、Audit"
status: current
summary: "协作模块把身份凭据、团队能力、Omnigent Hands 与审计收据分开治理，运行会话不再在 OC 内复制。"
canon_ref: modules
last_reconciled: "2026-10-15"
owns: [account, authorization, team, audit]
---

# 身份与协作

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、
[Hand](../glossary.md#hand)、[Host](../glossary.md#host)、[Capability](../glossary.md#capability)、[canon](../glossary.md#canon)。

## 1. Account

Account 只拥有账户、invite/activate/recovery、session epoch 和 credential 生命周期。它签发人类、Hand、
Client、Architecture 与 bootstrap 等 credential kind，但不再签入 Tenant role、Capability 或 Project 列表。
Account 表中的旧 role/permission 字段仅作 bootstrap 与迁移证据，不是运行授权 truth。

## 2. Authorization

Authorization 是本轮唯一新增一级 Module，拥有 Tenant、ResourceScope、Membership/Role、CapabilityAssignment、
AccessContext/Decision 与 access revision。Account public PrincipalDirectory 是其身份状态端口；Project、Work、
Hands、Automation 等只调用公开授权 API，不 join 私表。`Project.members` 保留为迁移证据并冻结写入，成员管理
统一写 Authorization。最后一个 active Tenant/Project owner 由领域层保护。

## 3. Team

Team 的声明本身就是一棵 Contexture 对象树，而不是另外维护一张 roster 表：`Team` 根节点的每个子
`Role` 是一个编译后的业务 `Profile`，Role 组合它掌握的 `Skill` 和可调用的 `Tool`。Profile 是“谁”的
业务身份，Role 是框架中的职责边界；Skill 是模型遵循的程序，Tool 是框架可确定执行、带 schema 的操作；
Hand 只是该身份的执行落点元数据，不是树中的第五种节点。`uses` 表示依赖或影响关系，不能用来冒充
父子归属。完整 ref 始终保留树路径，因此同名 Skill/Tool 被多个 Role 组合时既能看见复用，也能追溯每个
真实声明实例。

Team Module 保存 DraftDecision 等声明治理。声明经 catalog 投影成普通 DTO 供 Project、Automation 和
Cockpit 查询。Team 的 active model 不包含 Squad 或运行时安装范围。automatic Task 选择一个 Profile，
并冻结该 Profile 的 Hand；运行时再按 ProjectWorkspace 的 Machine 精确匹配同 Hand Runner。Team selector
只用于目录查询，不参与 Task 派发。Team 不拥有 Project Task、机器位置或 Session 完成状态。

### 3.1 MCP 化适配原则

Team 把“外部能力都可以 MCP 化”作为适配方向，但不把所有概念抹成同一种节点。外部成熟方法论、命令、
plugin、function 或 resource 可以先包装为一个职责独立、合同稳定的 MCP 服务；Team 再用自己的 Role、
Skill、Tool、Resource 对它做业务命名、程序编排、最小操作披露和权限收窄。一个 Role 可以组合一个或多个
MCP 服务，Contexture 树就是这些知识与能力的可发现索引；MCP 是接入和执行协议，Role/Skill/Tool 仍是
内部语义。

当前集中托管的远端 MCP 通过 `AgentGatewayChannel → agentgateway` 接入：credential 集中托管，每个
Profile 以 `McpBinding` 声明实际需要的合同 Tool，网关精确授权由同一合同生成。MCP binding 不进入
`list_resources()`；Team Resource 只保留有独立业务身份和生命周期的资源。需要贴着工作区运行的 `serena`、`codebase-memory` 等
本机能力仍由 Hand/Host 持有，不为追求形式统一而绕远端 gateway。新适配至少要明确稳定名称与 schema、
读写性、credential custody、来源和版本、许可、安全审查、健康与错误语义，才可以成为 Team 内部资源。

共享 curated bindings 是 Context7、Playwright 和 GitHub。GitHub 的多个 Profile 继续拿到各自 20 个稳定
typed Tool 子集；底层官方 MCP v1.12.2 的 15 个 wire tools 只是一份共享实现合同，不能反过来成为 Team
Resource 或新的顶级业务 Role。

当前两个专用业务身份是：

- `HumanAgentCoIntent`：维护 Current Observation、Human-owned Target Design 与 versioned Implementation
  Context 的对齐。其四个原生 Contexture 工具来自 Beijing 生产端点的认证合同，固定到 `cointent`
  `McpBinding`，只在该 Role 下披露。
- `windows-vps-operation`：统一拥有 `browser → a-browser`、`windows-ui → a-win`、
  `computer-use → a-cu` 三个执行面。三个 MCP 的合同工具全部原生披露，本轮不拆普通/特权目录。

`windows-vps-operation` 是 Team 责任，Windows VPS 是 Machine，三个 a-* 是实现；三者是正交纬度。
DevCodex、CodeReviewerCodex 与 OfficeDocsCodex 不再直接声明 a-*。

### 3.2 学习与声明治理

`/learn` 是高质量人工策展入口，不是后台自动学习任务。它回顾当前 Session 后把项目知识写入 Memory，
或把 Role/Skill/Tool/绑定/下线建议写成 `team/ops/govern/create-draft`；只有明确的人类决定才调用
`team/ops/govern/decide-draft`。approve 只产生允许后续 PR/apply 的 receipt，不直接改 Contexture 声明。
`/learn` 与自动优化共用同一声明治理终点，但入口不同：前者由人主动策展，后者只消费显式审核过的
Taskset。Team 不运行独立的学习周报或维护第二份学习汇总与 freshness 状态。

### 3.3 Team 内部运营

`team/ops` 是系统内部元 Role，不是可派工 Profile。它用 `inspect / discover / develop / govern / operate`
五个子 Role 组织渐进披露；Agent 的 Contexture Tool、Cockpit Human HTTP 和后台 Provider routine 复用
同一个 [Application](../glossary.md#application) `TeamOpsApplication`。第一期只接入固定 revision 的 SkillOpt-Sleep：OC 通过 allowlisted MCP 暴露评测、
暂存、历史和日程，不暴露 adopt/auto-adopt。Provider 的输出必须先成为 candidate，再送入现有 Team
DraftDecision，最后仍由 PR/apply 修改 Contexture 声明。

后台物理时钟直接复用 SkillOpt-Sleep 的原生 cron。TeamRoutine 只保存 OC 治理所需的所有权、目标 Skill、
已审 Taskset、运行参数、权限上限与状态；当前支持粒度就是上游的每日时分。没有系统 cron 的部署会如实
报告 unavailable，而不会落一条仅存在于 OC 的伪日程。

## 4. Hands 与 Omnigent

Omnigent 原生拥有 Agent、Host、Harness、Session、消息、批准、终端、文件与 usage。用户在 Workbench
手动切换 Agent，并可为同一 Agent 打开多个 Session。OC 的 Hands facade 只做受限的 inventory 和业务
引用，不保存 transcript 或复制 Session 状态机；Project 长链路仍用 Kanboard Task 跟踪。

OC registered Hand 的静态安全 bootstrap 只有一份 provider 级 canonical source，不属于任何具体 Agent。
Agent declaration 仅保存 executor、model、sandbox 与 Tool 连接差异；物化器自动发现全部 declaration，
把 canonical source 确定性嵌入每个 Omnigent 所需的自足 bundle。bundle-local instructions 是带 digest 的
生成物，不可单独维护；新增、删除或改名 Agent 不需要修改共享指令或 roster。具体 Task Role、Tool 与
Publication 由当前 Session 和 Contexture disclosure 提供，不进入静态 bundle。

## 5. Audit

Audit 追加不可变 receipt，记录 actor、动作、对象和结果。它用于追踪高影响操作和 Distribution 安装，
不承担业务对象的当前状态查询。失败的审计写必须按调用政策显式处理，不能默默伪造成功。

## 6. 边界示例

团队能力变更先形成 Draft，由可信主体决策后才进入运行治理；Agent 自己不能通过一条消息给自己
增加权限。Omnigent Session 回答“交互和执行怎样”，Kanboard Task 回答“业务工作处于什么状态”，
Task Session binding 只关联二者，不成为第三套状态机。

代码锚点：`oc_app/modules/account/application/service.py:16`、
`oc_app/capabilities/team/role.py:9`、`oc_app/capabilities/team/profile.py:34`、
`oc_app/capabilities/team/tools/__init__.py:1`、`oc_app/modules/team/application/service.py:24`、
`oc_app/modules/team/application/ops_service.py:1`、`oc_app/modules/team/providers/skillopt_sleep/server.py:1`、
`oc_app/capabilities/commands/bodies/learn.md:1`、`hands/task_sessions/application.py:1`、
`hands/providers/omnigent/materialize_agents.py:1`、
`oc_app/modules/audit/application/service.py:10`。
