---
id: "0143"
title: "Tenant Access v2 分离认证、授权与资源作用域"
status: accepted
date: 2026-10-15
decision: "新增唯一 Authorization owner Module；Account 只拥有认证身份与凭据，Authorization 统一拥有 Tenant Membership、Capability assignment、Project role binding、ResourceScope 与 AccessDecision，所有业务入口按同一请求身份和资源作用域授权。"
why: "当前账号与身份传播已存在，但 shared-team-v1 让 active 成员共享核心业务数据，Account role/permission、Project.members、Token project claims 和各模块局部 owner 检查形成多处授权真相；多人使用要求个人数据严格隔离、项目数据按成员协作、组织数据按角色治理，同时不能改变既有 Cockpit 空间、知识和 Message 产品结构。"
design_refs: [security, composition, modules, collaboration, message, knowledge, project-workspace-lifecycle, http, runtime, authorities, storage, cockpit, e2e]
deciders: [founder, architect]
tags: [authorization, tenancy, identity, access-control, data-isolation, migration]
project: "one-creator"
supersedes: "0091"
related_to: ["0115", "0136", "0142"]
---

# 0143. Tenant Access v2 分离认证、授权与资源作用域

> **一句话(Y-statement)**：在 OC 已具备 Account 认证、Capability gate 和请求级 principal，
> 但核心业务仍采用 `shared-team-v1` 且各 Domain 授权不一致的情况下，我们决定只新增一个
> `Authorization` owner Module，把认证身份、授权关系、业务状态和物理存储四个责任拆开，
> 以一套 `tenant-access-v2` 支撑个人私有、项目协作、组织治理和未来多 Tenant；接受全仓库数据回填、
> Provider 绑定和负向测试的迁移成本，拒绝前端隐藏、每用户分库和逐模块散落判断三种替代。

## 1. 产品裁决

1. 不改变 Cockpit 既有“空间”“知识”、Message 和其他一级产品结构。
2. 不新增 Today、待处理中心或授权意义的前端“空间”。
3. 数据隔离中的边界称为 `ResourceScope`，不使用产品词“空间”。
4. Message 继续是唯一 principal 收件 Domain；源业务动作回源 Owner Module 再授权。
5. 前端只在“系统”中增加成员、Capability、Project 授权、我的权限和授权审计。

## 2. 唯一新增一级 Module

新增：

```text
oc_app/modules/authorization/
```

它拥有：

- Tenant 的安全身份与状态；
- Tenant Membership 与 Tenant Role；
- principal 的 Capability assignment；
- Project/Resource Role Binding；
- `ResourceScope`、Role Catalog、Policy revision；
- `AccessContext` 投影与 `AccessDecision`。

它不拥有：

- Account 密码、OIDC、Session、Device 或 Credential；
- Project、Task、Memory、Message 等业务状态；
- Provider Session/Job/Workspace 的实时状态；
- Audit receipt；
- 各 Owner Module 的业务状态机。

## 3. Account 与 Authorization

```text
Account        = Authentication / AuthN：证明你是谁
Authorization  = Authorization / AuthZ：决定你能碰什么
```

Account 不依赖 Authorization，也不再保存组织角色、Capability override、`allowed_projects` 或
Project Membership。平台请求组合层先让 Account 验证 credential，再让 Authorization 解析当前授权，
形成 `AccessContext`。Authorization 如需验证 principal，只通过注入的 `PrincipalDirectory` Port 调用
Account public API，不读取 Account 私表。

账号邀请、激活、Tenant Membership 建立和停用是跨 Module application orchestration；任一步不完整时
fail closed，不通过共享 Repository 或循环依赖换取伪原子性。

## 4. 资源作用域

每条业务资源必须归入一个 Tenant，并具有一个安全作用域：

```text
principal     个人数据
project       项目协作数据
tenant        组织共享数据
system        平台系统数据
```

业务表至少持有可索引的 `tenant_id`、`access_scope_kind`、`access_scope_ref` 与创建/修改归因。
`created_by`、`owner_ref`、Task assignee 和 Project exposure 均不自动构成 ACL。

物理共库可以继续使用；逻辑隔离是必须条件。Storage 可以在未来把同一 `ResourceScope` 映射成共享库、
Tenant 独立数据库或独立 Provider，但业务 Module 不感知物理分区策略。

## 5. 统一裁决

所有 Human HTTP、Runtime MCP、Agent/Hand、后台 Job 与 Provider callback 使用同一公式：

```text
allow = authenticated account
    AND active tenant membership
    AND required capability
    AND permitted resource-scope role
    AND owner-module business invariant
```

List/Search/Export 必须先在 Authority 侧按授权 Scope 过滤再分页；Get/Write 必须先定位最小 scope metadata，
授权后才读取正文或执行副作用。无权限与不存在对普通调用者使用同一非枚举错误。

## 6. 三项 Authority 迁移

1. `Account.role` 的组织语义迁移到 `TenantMembership.role`；Account 只保留安全生命周期状态。
2. Account permission profile/override 迁移到 Authorization Capability assignment；credential claim 只是短期投影。
3. `Project.members` 迁移到 Authorization Project Role Binding；Project UI 和 API 读取统一投影，不保留第二份成员真相。

既有 active 用户与非 archived Project 在迁移时生成显式 membership，以保持切换瞬间行为；切换后新用户默认
只有 Tenant Membership 和个人数据范围，Project 权限必须由邀请或后续授权明确赋予。

## 7. 外部 Authority 与异步执行

Hermes、Omnigent、Prefect、Notebook、OpenViking 等对象必须由现有 Owner Module 保存带 Tenant/Scope 的
binding；Authorization 不吞并这些业务关联。未绑定或无法证明归属的历史 Provider 对象进入 quarantine，
不得出现在普通用户列表。

后台命令必须携带 Tenant、Scope、发起人、执行主体、credential 和 policy revision；执行时重新授权。
用户拥有的 Job 随用户/Tenant Membership 停用，Project Automation 使用受限 Project service principal。

## 8. 后果

- 好：认证、授权、业务状态和存储职责清晰；新增业务 Module 只声明资源、动作、Scope resolver 与 policy。
- 好：个人、Project、组织与系统数据使用同一机制，HTTP/MCP/后台路径可做等价测试。
- 好：保留模块化单体与共享 Object DB，不需要先做高风险物理分库。
- 代价：Account 与 Project 有一次 authority cutover，全仓库 Repository/Provider/缓存/搜索必须迁移。
- 代价：旧 `shared-team-v1`、Token 内静态 Project truth 和散落 founder/owner gate 必须在 Gate 通过后删除。
- 风险：双 authority 期间可能产生漂移，因此只允许有界 shadow/read-compare，不发布长期双写终态。

详细终局合同见
[`../briefs/tenant-access-v2-detailed-design.md`](../briefs/tenant-access-v2-detailed-design.md)，
实施与 Gate 见
[`../briefs/tenant-access-v2-implementation-plan.md`](../briefs/tenant-access-v2-implementation-plan.md)。

> 注：这是决策档案；实施完成前，运行现状仍以 `docs/design/` 和当前源码为准。
