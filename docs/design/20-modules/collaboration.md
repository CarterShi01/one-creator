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

### 3.4 候选 managed Graph 的 Team projection 接缝

本地 opt-in native bridge 从**同一个已编译 Index**里的真实 Profile 捕获惰性 metadata，
不再为 managed generation 重新调用 ROSTER factory。`NativeGraphProvider.prepare` 只从 accepted
Journal snapshot 编译计划，并将该代 `TeamGraphProjection` 放进真实 generation borrow。
Native Tool 分派期间显式绑定 `AcceptedTeamCatalog`；Team 的 Project Type resolver、roster 和
assignment 读取同一 snapshot。Profile 的现有业务 ID 不随框架 Role 的 display name/path 改名，
新增 `ProfileGraphVersion` 携带稳定 node ID、revision、definition/manifest digest、generation、
Skill node IDs 和 returned ref。普通 metadata 更新不能偷偷改变已捕获业务身份，必须显式迁移。
Orchestrator 分类按该代实际 Skill members 派生，不沿用 seed 中的旧标记。
`external-agent` 保留 provider-neutral 业务身份，但不因此变成可安装 Hand 或获得执行权限；
未知 runtime 与不受支持的 fallback 仍显式拒绝。

Scope 是单 task 的**生命周期 pin，不是 permission**：读前刷新可信 Host routing evidence，
仍必须执行原有 Team/Project domain authorization；跨 task、关闭 scope、身份/authority 漂移和
不完整 Profile subtree 不得暴露 equipment DTO。instruction material 必须来自显式审阅的 typed
template；不能回落静态正文、按名字拼 ref 或重建另一棵树。没有配置时 static 路径与 DTO 字节不变。
显式 Host/control-plane 读可用 `AcceptedTeamCatalog.request`：它拥有真实
`ManagedRuntime.request` lease，以公开的 trusted projection snapshot 取得实际 revision/generation
与当前授权 ID，再从该 pinned plan 构造同一 Team DTO。旧 scope 在发布后保留旧材料但不能扩权；
它不是 HTTP worker thread 的隐式授权，也不替代原业务 owner 的权限检查。
同步 owner 读必须显式经 `AcceptedTeamCatalog.to_thread` 移交到实际 worker：
直接继承 ContextVar 的 `asyncio.to_thread`、子 task 与逃逸 scope 均拒绝。
已移交 worker 会刷新 routing evidence，记录已披露 subtree IDs，并在返回前拒绝撤权后的
equipment 响应；反复取消调用方也必须等真实 worker 完成后才释放 scope。显式 request
scope 结束前还复核当前 Core authority 与已披露 IDs。Human HTTP 现在有具体候选接线：
`ManagedHttpApiApplication` + `TrustedHttpContexts` + 共享 operation executor，覆盖 Team/TeamOps、
Project Type、Work assignment 与 authenticated Distribution generator，而不是删除 worker thread。
响应有界暂存至 credential/live routing 与 Core fence 均完成；scope/thread 原语没有被放宽。
trusted resolver 必须明确注入，没有自动生成生产 graph policy 或授权；native HTTP 完整证据仍须
新 label 的 parent-run Journal/SQL/loopback runner，不能把静态 type/lint green 当 journey green。

Composition root 允许明确注入 Team catalog，并拒绝同时启用可编辑 ExpertCompose authority。
Managed adapter factory 在**唯一一次**实际应用编译之后接收那个 Index；涉及 Human HTTP 的
managed catalog 还要求 trusted contexts，组合根直接构造 request-pinned wrapper，不能混入静态来源
或让任意 no-op `HttpApiApplication` 返回值冒充集成。产品 prebuilt Distribution artifact 仍按 immutable
digest 读取，graph pin 不签收构建工具链与包内容的版本化迁移。
这些是候选接缝，不代表生产已激活：完整 HTTP/background scope provider、Team decision→Graph
commit/outbox、真正 worker Attempt 冻结/升级、前端同版（Panel/BFF 已删除）、141 Runtime 与24 Architecture
instruction 审阅和全部 deployment journeys 仍未签收。真实 native Journal 两代 fixture 已证明
新增 Skill、Role 改名、同代 DTO/Type/assignment、旧 pin 保真以及身份漂移拒绝，不冒充完整 WP12。
完整 Runtime 的冷构造验证还使用真实 `ApplicationServices`/`OcApplicationRuntime`，
以显式临时 Storage root 和 Personal 配置编译一次、捕获同一 Index 的全部绑定与 Profile，
按应用原有 `zh-CN` locale 完成 shadow plan，并确认没有打开 Channels 或创建业务 DB。
这关闭了 NoBusinessServices 替身造成的构造验证缺口，不代表 live Authorization、外部 Provider、
源 artifact 全闭包证明或生产 HTTP/background/worker journey 已通过。

2026-11-07 **parent2 qualification 增量**：本节此前待跑的 bounded Human HTTP native journey
现已通过真实 native/tmp（approved FileJournal 两代 release、真实 ManagedRuntime、SQL Project/
Authorization、Account credential、actual loopback HTTP）。12 gates 全绿，16 HTTP/executor tests +
40 related Graph tests 无 skip，35 当前 measured inputs source-stable 且经 parent 逐项 SHA 核对。
它关闭的是本地 request-pinned HTTP/thread/Type/assignment/material 缺口，不更改上文 production
HTTP/background/worker、authoring/outbox、前端、instruction 审阅与 deployment 的未签收限制。
Distribution 的 injected material generator 同版已测；`PrebuiltReleaseCatalog` 的生产 package/version
构建迁移仍未证明。证据与 API 配置索引：
`docs/verification/devbox-oc-http-20261107-run1/parent2-qualification.json`。

2026-11-07 **Team human metadata 候选增量**：`AcceptedTeamCatalog.tree` 在同一个真实 request pin
内从 accepted plan 生产 readonly summary NodeCatalog、filtered roster 与实际 graph/node/generation
refs，`ManagedHttpApiApplication` 将它接到 authenticated `/v1/team/tree`，先通过现有 Team domain
read，再沿现有 worker/current authority fence 返回。根身份是实际编译 Team 类型捕获并被 accepted
声明保存的 `one-creator:team` marker，不是 source path/name 查询；既有 accepted graph 没有这个
marker 时诚实报告 unsupported，不能偷偷从 source Index 或 ROSTER 补齐。
浏览器视图层（原 Panel `/api/team/tree`，现直接读 `/v1/team/tree`）与 Web 只接受同一个 `/2` 版本化授权视图；静态 `/1` authority 保留在明确 static
模式。human digest 不包含隐藏结构，global definition/manifest digests 不进入这个 DTO；这些公开 owner
Profile 字段不是权限。所有 managed metadata 标成只读候选，`assignable=false`，无 installed worker
capability / adoption 承诺。协议、identity/cache/refusal 与 static compatibility 见
[`30-interfaces/cockpit.md`](../30-interfaces/cockpit.md)。本轮无 Journal unit、Node 与 fixture browser
gate 不替代 native Journal/SQL + actual Node BFF（该 BFF 已随 Panel 删除）；独立 parent runner 与全量 raw log/fingerprint label
是 `docs/verification/devbox-team-cockpit-20261107-run2/run-parent-native.py`（latest master 后的独立
23 local gates，含真正 native tmp 与完整 Node/browser regression）。run1 的 9p TMPDIR failure 和中断
保留，不作为 native proof；inactive/active browser query 的 actor 拒绝回归已分别加测。本段不修改原 HTTP
parent2 历史 receipt，也不签收 production/deployment、authoring outbox 或实际 worker 升级。

2026-11-07 Work candidate 增量：Team 的 accepted `graph_version` 不再被 Work assignment
normalization 丢弃，而是进入 approved digest、allocation metadata 与有界 execution descriptor。
新的 author assertion 只能与真实 Team snapshot 比对，不能代替它；更换旧 allocation 要重新
review 精确版本并提供当前 Task revision。Provider 的现有 Agent/Host inventory 尚无可信
installed per-worker graph capability，因此 managed Automation/TaskSession 明确 fail closed，
不补造 Attempt adoption evidence。Work native Journal/SQL receipt 仍待 parent 跑独立新 label，
本节上面的 12-gate HTTP qualification 与 40-test 证据保持原样，不转作 worker acceptance。

2026-11-07 **Runtime 指令与 Team authoring 本地资格增量**：最新确认后恢复此前完整实施方案，
保留原 141 个程序正文与原 fixture identities，增加三个显式归属的薄 Skill：
Architect 的 `write-adr-from-decision`、`threat-modeling` 和 Security 的 `secret-scan`；
SocialMedia 显式 uses 现有 ContentWriter creative。它们是程序声明，不是新增扫描器、Tool 实现、
自动审批或自动发布。144 个程序均完成 source-pinned typed-template 审阅；冷构造 11 tests、
instruction regressions 5 tests、types/lint 与真实 native Journal 两个 tests 通过。
原 Runtime 创建时的 locked flags 没有放宽：即使 fixture 提供 approval，修改 locked 程序仍以
`mutation_protected` 拒绝且不追加 Journal；同一 accepted definition 的两次真实 release
正确重绑定 generation refs。审阅不是写入审批或生产 source adoption。
证据：[Runtime parent-restored3 receipt](../../verification/devbox-runtime-review-completion-20261107-agent1/parent-restored3/receipt.json)。

Team 治理接缝由唯一 native GraphOwner、其 NativeGraphProvider/ReleaseIntentCoordinator 和
显式注入的 trusted `AuthoringSources` 组成。新增 review/dispatch/status 公开面及 managed-mode
`decide_draft` 使用 exact review/approval subjects；原 Team SQL CAS 保存 decision 与 outbox，
不保存第二棵 live graph。恢复先查询原 native receipt，再决定是否 preview/commit/request release，
不把 approved、committed、requested、desired、historical observed 或 worker adoption 混为同一状态。
19 个真实 native Journal/registered SQL/HTTP tests 已通过，包括新增 Skill 后真实读取、
Role rename 后稳定业务 Profile/Type、Tool 退役拒绝旧 ref、approval/source/registry/policy 撤回、
failed prepare 保留旧服务、unknown commit、重复 dispatch 和 commit/release 后 SQL receipt 丢失恢复。
另有 45 个 graph/HTTP regressions、原 static draft/ops/domain/assignment/selectors/source-pack/
Copilot-Hand 七个脚本、types 与 scoped lint 通过且 source-stable；
lint 只保留已逐句确认存在于 upstream HEAD 的 routing TRY004/BLE001 baseline，不屏蔽新增问题。
证据：[Team authoring parent4 receipt](../../verification/devbox-team-authoring-20261107-parent4/receipt.json)；
此前 parent3 的两脚本资格保留为历史证据。
这些关闭的是本地 candidate authoring 闭环与明确边界，不提供生产 source resolver、worker installed
capability、实际 Session adoption 或部署通过证据；WP12 的其余 owner/consumer/journey 仍需逐项验收。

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
