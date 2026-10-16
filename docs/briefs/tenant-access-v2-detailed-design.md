---
doc: design
title: "Tenant Access v2 详细设计"
status: approved-for-implementation
owner: architect
created: "2026-10-15"
summary: "以唯一 Authorization owner Module 统一 Tenant、Capability、ResourceScope、Membership 与 AccessDecision，在不改变既有前端信息架构的前提下完成全仓库多人数据隔离。"
related:
  - ../adr/0143-tenant-access-v2-separates-authentication-authorization-and-resource-scope.md
  - ../adr/0142-principal-message-domain-and-session-pull-only-processing.md
  - ../design/10-application/security.md
  - ../design/20-modules/modules.md
  - ../design/60-data/authorities.md
execution_plan: tenant-access-v2-implementation-plan.md
---

# Tenant Access v2 详细设计

## 0. 终局摘要

OC 从单组织互信共享模型迁移到一套可扩展的逻辑隔离模型：

```text
Credential
   │
   ▼
Account / Authentication
   │  AuthenticatedPrincipal
   ▼
Authorization
   │  AccessContext + AccessDecision
   ▼
Owner Module business policy
   │  ScopeConstraint
   ▼
Repository / Provider Adapter
```

终局只有一个新增一级业务模块 `oc_app/modules/authorization`。Account 负责认证，Authorization 负责授权，
现有 Owner Module 继续拥有各自业务事实。Cockpit 既有“空间”“知识”、Message 和导航信息架构不变；前端只新增
系统权限管理能力并消费后端裁决结果。

本设计中的 `ResourceScope` 是后端安全概念，和 Cockpit 已固定的“空间”产品概念没有关系。

### 0.1 本次发布边界

本次交付支持“一个运行实例、一个服务端配置的 Tenant、多个 Account”的完整数据隔离。Authorization 的
Tenant 主键、跨 Tenant 拒绝和备份元数据已经为未来多 Tenant 共置打好基础；但旧业务 Owner 表尚未全部改成
Tenant 复合主键，因此同一运行实例不会开放第二个 Tenant。若未来启用多组织共置，必须先完成 Owner 表
Tenant-key migration 和同 slug 差分测试，不能仅靠切换 `OC_TENANT_ID` 宣称支持。

## 1. 目标与非目标

### 1.1 目标

1. 多个用户使用同一 OC 时，个人数据默认严格私有。
2. Project 数据只对明确 Project Membership 开放，并支持不同协作角色。
3. 组织数据按 Tenant Role 与 Capability 管理。
4. HTTP、MCP、Hand、后台 Job、Provider callback 使用同一授权语义。
5. List、Search、Export、Cache、Notification、Backup 等旁路不能泄漏未授权数据。
6. 新增业务模块时，不需要复制 Account/Project 角色判断，只声明资源与政策。
7. 保留共享物理数据库与现有 Owner Module 架构，为未来 Tenant 共置或独立存储留出适配点。

### 1.2 非目标

- 不改变 Cockpit 现有一级导航、“空间”或“知识”的产品设计。
- 不新增 Today、待处理中心、前端授权空间选择器或第二套 Message。
- 不为每个用户建立独立数据库。
- 不引入任意用户可编辑的通用 ABAC/策略语言。
- 不让 Authorization 接管 Task、Project、Session、Schedule 等业务状态机。
- 不把所有 Provider 实时对象复制进 OC。
- 不在第一期实现跨 Tenant 分享、公开链接、用户组或外部访客。
- 不以 UI 隐藏、Client claim 或 Provider 名称前缀作为安全边界。

## 2. 术语与不变量

| 术语 | 定义 |
|---|---|
| Principal | Account 认证成功后得到的稳定主体 |
| Tenant | 组织级硬隔离边界 |
| Capability | 是否允许使用一类产品能力，如 `automation.manage` |
| ResourceScope | 一条业务数据的安全归属：principal/project/tenant/system |
| Membership | Principal 与 Tenant/Project 等 Scope 的授权关系 |
| Role | 在一个 Scope 内的职责级别 |
| AccessContext | 一次调用的认证与实时授权投影 |
| AccessDecision | 对某主体、动作、资源范围的允许/拒绝裁决 |
| Owner Module | 对业务事实、状态机与最终业务约束负责的模块 |

全局不变量：

1. 除 system 数据外，每条运行期业务数据恰好属于一个 Tenant。
2. 每条业务数据恰好有一个 `ResourceScope`；共享通过 Membership，不通过多重 owner。
3. `created_by`、`updated_by`、`owner_ref` 和 assignee 是归因字段，不等于 ACL。
4. 客户端不能决定 Tenant 或资源 Scope；服务端从身份、父资源或受控命令推导。
5. Tenant/Scope 变更只能经过显式 transfer/promote 命令，不允许普通 update 修改。
6. 任何跨资源引用必须验证 Tenant 一致；跨 Tenant 引用默认禁止。
7. 未声明授权政策的新资源、新事件、新 Provider binding 默认拒绝。
8. Owner/Admin 不隐式读取他人的 principal 私有正文；恢复访问必须另行设计 break-glass。
9. Project 中 Task assignee 不改变 Project 成员的可见性；分工不是 ACL。
10. 认证成功不等于授权成功。

## 3. 模块边界

### 3.1 Account：只负责 AuthN

Account 拥有：

- Principal 基本身份与显示信息；
- invite/activate/password reset；
- password/OIDC binding；
- Account active/locked/tombstoned 安全状态；
- Browser Session 与 `session_epoch`；
- Device、Hand、client、architecture credential 生命周期；
- credential hash、撤销、过期与安全恢复。

Account 不再拥有：

- Tenant owner/member 角色；
- Capability profile/override；
- Project Membership 或 `allowed_projects`；
- founder 业务数据放行。

### 3.2 Authorization：只负责 AuthZ

Authorization 拥有：

- Tenant security root；
- Tenant/Project/principal/system scope registry；
- Membership 与 Role；
- Capability assignment；
- Role/Capability catalog version；
- policy/access revision；
- AccessContext 解析；
- AccessDecision 与 list-query ScopeConstraint。

Authorization 不拥有：

- Account secret、Session 或 credential；
- Project title/status、Task lifecycle 或正文；
- Provider Session/Job/Workspace live state；
- Message、Notification 或 Audit 内容；
- 业务对象是否 archived、ready、blocked 等状态规则。

### 3.3 Owner Module

Owner Module 负责：

- 定义资源类型和支持的动作；
- 从父对象或已索引字段解析 ResourceScope；
- 调用 Authorization；
- 执行自身状态机、CAS、幂等、审批与业务约束；
- 向 Repository 传入不可省略的 ScopeConstraint；
- 记录必要 Audit/Message 事实。

### 3.4 依赖方向

```text
Account ──public PrincipalDirectory──► Authorization
                    （通过 Port 注入，不读私表）

Host/Bootstrap ──► AccountAPI + AuthorizationAPI ──► AccessContext

Project/Work/... ──► AuthorizationAPI
Authorization ──X─► Project/Work 私有 Repository
Account ────────X─► Authorization 私表
```

Account 永远不 import Authorization。Authorization Application 可以依赖抽象 `PrincipalDirectory` Port，
其 Adapter 在组合根调用 Account public API。邀请/激活等跨模块旅程由 composition application service 编排。

## 4. 领域模型

### 4.1 ResourceScope

```python
ResourceScope(
    tenant_id: str | None,
    kind: Literal["principal", "project", "tenant", "system"],
    ref: str,
)
```

规范引用：

```text
principal://<principal-id>
project://<project-slug>
tenant://<tenant-id>
system://oc
```

约束：

- principal/project/tenant Scope 必须带 `tenant_id`；
- principal Scope ref 必须指向该 Tenant 的 active/preserved Membership 主体；
- project Scope 必须指向同 Tenant Project；
- system Scope 不携带用户业务正文；
- kind/ref 创建后不可由普通更新改变。

### 4.2 Membership

```python
ScopeMembership(
    membership_id,
    tenant_id,
    scope_kind,        # tenant / principal / project
    scope_ref,
    principal_id,
    role,
    status,            # pending / active / suspended / removed
    revision,
    created_at,
    updated_at,
)
```

第一期不实现用户组；迁移时为每个既有用户/Project 生成显式 Membership。未来若引入 group，作为新的
subject type 扩展，不改变资源表或 Owner Module 合同。

角色闭集：

| Scope | Roles | 说明 |
|---|---|---|
| tenant | owner/admin/member/auditor | 组织治理，不自动授予 Project 内容 |
| principal | owner | 只能是本人，不能手工增加他人 |
| project | owner/editor/contributor/viewer | 项目业务访问层级 |
| system | operator | 部署显式配置，不由普通 UI 委派 |

Tenant owner/admin 可以管理 Membership，但不隐式读取 principal 私有正文。Project owner 管理本 Project
成员；Tenant owner 可以通过显式 Project 授权管理动作修改 Membership，所有操作审计。

### 4.3 Capability Assignment

Capability catalog 保留稳定 permission id，但 assignment authority 从 Account 迁到 Authorization：

```python
CapabilityAssignment(
    tenant_id,
    principal_id,
    profile_id,
    overrides: dict[str, bool],
    revision,
)
```

第一期继续复用现有 catalog id：

```text
assistant.use
schedule.manage
automation.manage
runtime.workbench
runtime.infrastructure
team.govern
team.optimize
information.manage
architecture.use
account.manage            # 改为 tenant member-management action 的兼容投影
```

`account.manage` 终局不再从 Account.role 推导，而由 Tenant owner/admin 政策给出；它作为兼容 permission id
保留到所有调用点迁移完成，之后是否重命名为 `tenant.members.manage` 另立窄 ADR，避免本次扩大合同变化。

### 4.4 AccessContext

```python
AccessContext(
    principal_id,
    tenant_id,
    account_epoch,
    credential_id,
    credential_kind,
    tenant_role,
    capabilities,
    membership_revision,
    permission_revision,
    request_id,
    actor_type,           # human/device/agent/service
    on_behalf_of=None,
)
```

Token 可以携带 subject、credential kind、account epoch 和短期 revision hint，但不能把 Project 列表作为长期
authority。每次请求从 Authorization live state 或有版本的短期缓存解析 AccessContext。

### 4.5 AccessRequest 与 AccessDecision

```python
AccessRequest(
    resource_type,        # work.task / memory.document / assistant.session
    action,               # discover/read/create/update/delete/execute/approve/share/administer/export
    scope,
    resource_ref=None,
)

AccessDecision(
    allowed,
    reason_code,
    policy_version,
    scope,
    required_capability=None,
    effective_role=None,
    audit_required=False,
)
```

稳定动作闭集：

```text
discover read create update delete execute approve share administer export
```

模块用 `resource_type + action` 表达政策，不再创造 `founder_only`、`writable`、`can_control` 等平行词汇。

### 4.6 ScopeConstraint

List/Search/Export 使用：

```python
ScopeConstraint(
    tenant_id,
    allowed_scopes: tuple[ResourceScope, ...],
    policy_revision,
)
```

Repository 方法不得接受裸 `principal_id` 后自行猜测范围，也不得 `list_all()` 后在 Application 过滤。

## 5. 持久化设计

### 5.1 Authorization 表

建议表：

```text
oc_authorization_authority
oc_tenant
oc_scope
oc_scope_membership
oc_capability_assignment
oc_access_revision
```

关键约束：

```text
UNIQUE tenant id
UNIQUE (tenant_id, scope_kind, scope_ref)
UNIQUE (tenant_id, scope_kind, scope_ref, principal_id)
UNIQUE (tenant_id, principal_id) capability assignment
CHECK role belongs to scope-kind catalog
CHECK principal scope owner equals principal ref
```

Membership 使用 soft terminal `removed`，不物理删除授权历史。普通授权查询只读取 active。Revision/CAS 用于
管理端并发；`oc_access_revision` 提供 Tenant 级快速失效版本。

### 5.2 业务表公共列

每个可持久化业务主对象至少具有：

```text
tenant_id          TEXT NOT NULL
access_scope_kind  TEXT NOT NULL
access_scope_ref   TEXT NOT NULL
created_by         TEXT NOT NULL
updated_by         TEXT NOT NULL
```

并非所有表必须复制完整字段：严格从父表不可分离的子表可以通过复合外键继承，但高频独立查询、异步消费或
外部引用表必须冗余 Tenant/Scope，避免授权依赖多层跨 Owner join。

所有业务唯一约束应以 `tenant_id` 开头；外键尽可能使用 `(tenant_id, id)`，防止跨 Tenant 误连。

### 5.3 Repository Contract

禁止终局接口：

```python
list_all()
get(id)
search(text)
```

目标接口：

```python
list(constraint: ScopeConstraint, query: Query) -> Page
scope_of(tenant_id: str, resource_ref: str) -> ResourceScope | None
get(locator: AuthorizedResourceLocator) -> Entity
search(constraint: ScopeConstraint, query: SearchQuery) -> Page
```

Get 路径先只读 `tenant_id/scope` 索引列，再授权，再加载 doc/body。对外把“不存在”和“不可见”统一映射为
not found；内部 Audit 可以区分原因但不得进入普通响应。

### 5.4 Storage Catalog

Catalog 增加 scope 参数能力，但业务路径不直接拼接：

```text
tenants/{tenant}/principals/{principal}/...
tenants/{tenant}/projects/{project}/...
tenants/{tenant}/organization/...
```

第一期 Object DB 仍是共享 `state/oc.db`。未来支持：

```text
partition_strategy = shared | tenant-database | dedicated-instance
```

物理策略只能由 Storage Runtime 解释，Owner Module 不分支。

## 6. 授权策略

### 6.1 统一公式

```text
authenticated
AND account active
AND tenant membership active
AND capability permits feature
AND scope role permits action
AND resource tenant/scope matches
AND owner domain state permits action
```

Capability 与 Membership 是交集，不是替代关系。例如用户具有 `automation.manage`，但不是 Project A 成员，
仍不能管理 Project A Automation。

### 6.2 角色基础矩阵

| Action | tenant owner/admin | tenant member | project owner | editor | contributor | viewer | principal owner |
|---|---:|---:|---:|---:|---:|---:|---:|
| discover/read tenant metadata | yes | yes | n/a | n/a | n/a | n/a | n/a |
| tenant membership administer | yes | no | n/a | n/a | n/a | n/a | n/a |
| project discover/read | explicit membership required | explicit membership required | yes | yes | yes | yes | n/a |
| project update | no implicit grant | no implicit grant | yes | yes | limited | no | n/a |
| project membership administer | explicit admin action | no | yes | no | no | no | n/a |
| principal private read/write | no | no | no | no | no | no | yes |

具体 Project Task、Memory、Automation 等动作由各 Owner policy 在此基础上细化。

### 6.3 管理员与个人数据

Tenant owner/admin 只能管理个人的授权元数据、账号状态和 credential revocation，不读取 Desk、Assistant
transcript、个人 Schedule 正文或未绑定 Session。Break-glass 不在本期；任何临时恢复流程只能由后续 ADR
定义强认证、限时、原因、通知与审计。

## 7. 逐模块终局归属

### 7.1 OC App Modules

| Module | ResourceScope | 终局授权要点 |
|---|---|---|
| account | subject-secret / system | 自己的认证资料；Tenant 管理动作由 Authorization 决定后编排 |
| authorization（新） | tenant/system | Tenant、Membership、Capability、Scope、Decision authority |
| assistant | principal | Conversation/Run/Approval 仅本人；Provider session 必须有 owner binding |
| audit | 与 receipt 来源一致 | 普通用户看本人；Project/Tenant 审计按明确角色；正文仍 metadata-only |
| desk | principal | 每个 active principal 独立逻辑根；取消 founder-only 产品限制 |
| distribution | system/tenant/principal | release 系统级；安装与 credential receipt 带 Tenant/Principal |
| goal | principal 或 tenant | 既有组织数据回填 tenant；未来创建入口明确选择既有业务语义，不改变前端结构 |
| information | tenant/project/principal | Connector/Event 继承受控 source binding，不进入无 Scope 全局池 |
| memory | principal/project/tenant | project/task context 按 Project；个人记忆按 principal；消除模糊 global |
| message | principal recipient | 继续精确收件；source action 回源重授权，不新增 Attention authority |
| notebook | binding 指定的 scope | 每个 Vault binding 绑定一个 Tenant/Scope；不能直接列共享 Provider 全量 |
| notifications | principal | endpoint、preference、delivery credential 仅本人；系统投递按 recipient |
| operations | tenant/system | 运维拓扑只向 Tenant operator/admin 或 system operator 披露 |
| project | project | 生命周期和业务元数据；members 改读 Authorization projection |
| project_adoption | principal，完成后 project | 草稿/saga 属于发起人；commit 创建 Project Scope 与 owner Membership |
| project_intent | project | 完全继承 Project Scope |
| schedule | principal 或 project | 个人 Job 随本人；Project Job 使用 Project service principal |
| speech | request principal | 默认不持久化音频；usage 带 Tenant/Principal，不回传 provider secret |
| team | tenant | declaration/governance/draft/learning 属于组织；写操作叠加 team Capability |
| work | project | Task/DAG/Work Plan/Context metadata 对 Project 成员按角色开放 |

空占位目录 `activity/agent_run/conversation/execution/founder_communication/infra/runtime_session/work_plan/workitem/workspace`
不因本项目复活；真实职责继续留在既有 Owner。

### 7.2 顶层 Owner 与基础设施

| 边界 | 终局处理 |
|---|---|
| `hands/` | Host Link、Session binding、Task Session 候选与 attach 全部验证 Tenant/Principal/Project |
| `automation/` | Runner/Policy/Attempt 带 Tenant/Project；后台执行使用 actor chain 和 service principal |
| `oc_app/platform/` | 只负责认证绑定、AccessContext lifecycle、transport error mapping |
| `storage/` | 路径与数据库位置接收受验证 Tenant/Scope 参数 |
| `cockpit/web-next/` | 既有 IA 不变；System 增加权限管理；Query cache 带 principal/access revision |

## 8. 关键模块细化

### 8.1 Project 与 Work

- Project 创建事务必须同时创建 project Scope 和 creator owner Membership；任一失败不公开 Project。
- Project DTO 的 members 来自 Authorization 查询投影，Project 表不保存第二份成员真相。
- 所有 Task/DAG/list/board query 先取得 Project ScopeConstraint。
- assignee、created_by、Task owner 是业务字段，不改变 Project visibility。
- archived Project 保留 Membership 与历史读取政策，但禁止新写；是否可读由 Project policy 决定。

### 8.2 Desk、Memory 与 Notebook

- Desk factory 对每个 principal 解析独立根，不再只允许 founder。
- Memory URI 必须可确定推导 Tenant/Scope；`memory://global` 迁移为 tenant 或 principal 明确路径。
- Task Context 继承 Task Project Scope。
- Notebook Provider inventory 不直接成为用户列表；先建立 Vault binding，再在 binding Scope 内 search/read/capture。
- Search 必须向 Provider 发送 namespace filter；若 Provider 不能可靠前置过滤，应使用按 Tenant/Scope 分 namespace，
  不能依赖返回后裁剪。

### 8.3 Assistant、Hands 与 Session

- Resident Assistant Session 默认 principal 私有，即使携带 Project context 也不自动共享 transcript。
- Run control、list/get/continue 都校验 session binding owner，而不只校验 metadata 前缀。
- Task Session binding 是 Project 可见的执行关联；Provider Session 正文仍按 Provider binding 政策控制。
- Project 成员看到结构化 Execution Record、状态、结果与证据；完整 terminal/files/transcript 只有明确支持的
  collaborative session 才能共享，后者不在第一期。
- Candidate list 与 attach 必须证明当前 actor 对 Provider Session 与目标 Task 同时有权。

### 8.4 Schedule 与 Automation

- Schedule list 与 detail/mutation 使用同一 ownership/scope filter。
- Personal schedule 保存 `principal` Scope；Membership/Account 失效时不再执行。
- Project schedule/automation 保存 `project` Scope，使用最小权限 service principal；创建/修改要求
  Project role 与 Capability 同时满足。
- Job envelope 固定包含 tenant/scope/requested_by/executed_by/on_behalf_of/policy_revision/idempotency_key。
- Worker 每次开始和恢复副作用前重新授权；不能把旧 Web request 的布尔 founder 值持久化当权限。

### 8.5 Message 与 Notification

- Message 继续只按精确 recipient 隔离，其有界摘要是已经交付给收件人的通信事实。
- Producer 在 publish 前选择当前有权处理的 recipient；不能按 owner 排序猜主用户。
- 点击 subject ref 后由源 Owner Module 重新授权；旧 Message 不能成为访问票据。
- Notification endpoint 属于 principal；Push 只带最小摘要，敏感详情回 OC 读取。

### 8.6 Information

- Connector registration 决定入口 Tenant/Scope；callback 不能自报任意 Tenant/Principal。
- Event、enrichment、triage、action、delivery receipt 继承同一 Scope。
- Officer 作为 service principal，只能在绑定 Scope 内调用明确 Capability。
- 向 Message 投递时收件人由配置/授权关系确定，不由模型自由选择。

### 8.7 Team、Operations、Distribution

- Team 是 tenant scope；Team Capability 决定治理/优化能力，Tenant role 决定组织责任。
- Operations system topology 与 Tenant-visible deployment projection 分开，普通 member 不读取 secret/path。
- Distribution artifact 可以 system public，安装/设备/credential receipt 必须 Tenant/Principal scoped。

## 9. 外部 Authority 与 Binding

Authorization 不建立一个吞并所有 Provider 的通用业务表。每个现有 Owner 的 binding 表/Repository 增加统一
Tenant/Scope 元数据，并实现共同合同：

```python
ExternalResourceBinding(
    tenant_id,
    scope,
    provider,
    resource_kind,
    external_ref,
    owner_principal_id,
    state,              # active/revoked/quarantined
    metadata_digest,
)
```

适用对象：

- Hermes/Omnigent Session；
- Host/Device；
- Workspace instance；
- Prefect flow run；
- Provider cron job；
- Notebook Vault；
- OpenViking namespace；
- Information connector。

不变量：

1. 外部对象出现在 list/get/control 前必须有 active binding。
2. external ref、前缀、label 或客户端 metadata 不能单独证明归属。
3. 同一个 external resource 不能 active 绑定到两个 Tenant。
4. 历史无法确认的资源进入 quarantine；管理员只能迁移/丢弃，不能普通使用。
5. Provider 不支持可靠多 Tenant namespace 时，Deployment 必须按 Tenant 独立实例或声明不支持多 Tenant。

## 10. 异步、事件与 Service Principal

### 10.1 Actor Chain

```python
ActorChain(
    requested_by,
    executed_by,
    on_behalf_of,
    credential_id,
    tenant_id,
    scope,
    request_id,
)
```

Human/Hand 是用户委托执行；Project automation 是 project service principal；system maintenance 是 system
service principal。Service principal 不是伪造的用户 ID，必须有独立 credential kind 与 Capability ceiling。

### 10.2 Domain Event / Outbox

业务事件必须含：

```text
event_id
tenant_id
access_scope_kind/ref
actor_chain
resource_ref
occurred_at
schema_version
```

Consumer 收到缺失 Tenant/Scope 的业务事件直接 dead-letter，不默认为 global。重放仍执行当前授权或明确的
service policy，不能因为事件曾被接受就永久拥有权限。

## 11. Search、Cache、Stream 与 Export

### 11.1 Search

索引条目携带 Tenant、Scope、resource ref、visibility revision。查询必须前置过滤；分页与 total count 均在
过滤后计算。Vector/embedding 继承源正文 Scope，不能进入无隔离的全局索引。

### 11.2 Cache

用户可见缓存 key 至少包含：

```text
tenant_id
principal_id 或 access fingerprint
membership/access revision
resource/query version
```

Account suspend、Membership/Capability 变更递增 revision；Browser/Server query cache 必须失效。禁止把用户 A
的完整投影缓存为无 principal key 的“overview”。

### 11.3 Stream/WebSocket

连接建立和订阅时授权，Membership revision 变化后主动断开或重新授权。连接期间收到的 Provider event 仍按
绑定 Scope 过滤，不能只依赖最初页面路由。

### 11.4 Export/Backup

Export 是显式 action，使用与 read 不同的高风险政策。备份可以物理共享，但 manifest 必须列出 Tenant 与
owner schema；恢复支持验证 Scope 完整性，禁止把一 Tenant 恢复进另一 Tenant 而不经过显式 import。

## 12. 前端合同

### 12.1 信息架构

保持现有导航、“空间”“知识”、Message、Assistant、Automation、Workbench 和 System 结构。授权 Scope 不成为
前端 Space，也不新增 selector。

### 12.2 System 增量

System 增加：

- 成员邀请、激活、停用、恢复；
- Tenant Role 与 Capability；
- Project Membership/Role；
- 我的有效权限；
- Session、Device、Credential；
- 授权变化与高影响操作 Audit。

Project 内若展示成员，只读取同一 Authorization API 投影，不形成第二写面。

### 12.3 Access Manifest

前端会话初始化获得：

```json
{
  "principal": {"id": "..."},
  "tenant": {"id": "...", "role": "member"},
  "capabilities": [],
  "project_memberships": [],
  "access_revision": 1
}
```

Manifest 用于导航和 UX，不是服务端授权票据。资源 DTO 可以附 `allowed_actions`，但后端每次命令重新裁决。

账号登出、切换、Access revision 变化时，前端取消 stream、清理敏感 query cache 并重新取 Manifest。

## 13. 邀请、激活、停用和移除

### 13.1 邀请

邀请用例输入：

- Principal 登录身份/显示名；
- Tenant Role；
- Capability profile/overrides；
- 初始 Project Role Bindings。

编排顺序：

```text
authorize member.manage
→ Account create invited principal
→ Authorization create pending tenant/project memberships and capabilities
→ issue Account activation grant
```

激活成功后，编排器将 Tenant Membership 激活。任一部分不完整都不能形成可用 AccessContext。

### 13.2 停用

区分：

- Account lock：全局凭据和 Session 失效，用于泄露或平台安全；
- Tenant Membership suspend：只失去该 Tenant 数据；
- Project Membership remove：只失去该 Project；
- Credential revoke：只撤销指定设备/程序。

产品中的“停用成员”可以编排 Account/Tenant 两步，但底层事实不混合。历史 Task、Audit 和 created_by 不删除。

## 14. 错误、安全与审计

稳定错误：

```text
authentication_required
account_inactive
tenant_membership_required
capability_required
scope_membership_required
resource_not_found          # 对外合并不存在/不可见
access_revision_conflict
authorization_unavailable
```

高影响授权变化写 Audit：actor、tenant、target principal、scope、before/after digest、reason、request id、time。
不写密码、token、Desk/Message/Assistant 正文。Authorization unavailable 时 fail closed；不得回退到 founder、
shared-team 或 Token 内旧 projects。

## 15. 迁移策略

### 15.1 兼容原则

- 不长期双 authority；允许有界 shadow compare。
- schema 先 additive、回填、验证、再切 read authority、最后删除旧字段/分支。
- 业务行为切换前，所有既有 active 用户显式获得所有既有 active Project 的兼容 membership。
- 切换后新用户默认无 Project Membership，邀请时明确授权。
- 个人历史数据按可靠 owner metadata 回填；无法证明的 Provider 对象 quarantine。

### 15.2 Authority Cutover

```text
Account role/permissions ──import──► Authorization tenant/capability
Project.members/current shared model ──import──► Project memberships
Token.projects ──retire──► live Authorization resolution
owner-only personal resources ──backfill──► principal scopes
global business rows ──classify──► tenant/project/principal scopes
```

每次 import 提供 dry-run、行数、唯一约束、digest、反向引用和恢复材料；旧字段只在 cutover 完成后删除。

## 16. 威胁模型与测试不变量

必须覆盖：

1. IDOR：A 猜 B 的资源 ID。
2. Enumeration：count、cursor、404、search suggestion 泄漏。
3. Stale authorization：旧 Token、旧 cache、旧 stream。
4. Confused deputy：Agent/Worker/Provider callback 冒用其他 principal。
5. Cross-tenant reference：Task/Session/Project 外键串 Tenant。
6. Provider inventory：共享 Provider 返回全量对象。
7. Async replay：撤权后旧 Job 重放。
8. Search/vector：索引召回跨 Scope 文档。
9. Export/backup：导出范围扩大或恢复串 Tenant。
10. Admin overreach：Tenant owner 直接读取个人正文。

最小矩阵：

```text
principal A/B
tenant T1/T2
scope principal/project/tenant/system
role owner/editor/contributor/viewer/none
entry HTTP/MCP/Hand/worker/provider callback
action list/get/search/create/update/delete/execute/export
```

任何未经授权的跨 Tenant 或跨 principal 正文读取均为 P0，阻断发布。

## 17. 完成标准

1. Authorization 是唯一授权 authority；Account/Project 无第二份角色、Capability、Membership truth。
2. 所有现有非空 OC App Module 均完成 Scope 分类和授权 Gate，轻量模块也有明确政策。
3. Hands、Automation、Provider、Storage、Search、Cache、Stream、Export 无旁路。
4. 所有 Repository list/search 在 Authority 侧先过滤再分页。
5. 所有后台 Job 有 ActorChain 并在执行时重新授权。
6. Cockpit 既有 IA 不变，System 权限管理可完成邀请、授权、撤销与有效权限检查。
7. 旧 shared-team、static allowed_projects、founder 数据放行和 Project.members authority 被删除。
8. 全量单元、领域、Repository、HTTP、MCP、前端和跨主体红队测试通过。
9. `docs/design/`、Handbook、ADR、生成 Role Map 与实现一致。
