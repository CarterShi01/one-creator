---
doc: plan
title: "Tenant Access v2 全仓库执行计划"
status: completed
owner: architect
created: "2026-10-15"
summary: "按保护性测试、Authorization 纵向切片、Authority 迁移、个人/Project/组织模块、Provider/异步、前端与最终清理的顺序完成多人数据隔离。"
design_ref: tenant-access-v2-detailed-design.md
related:
  - ../adr/0143-tenant-access-v2-separates-authentication-authorization-and-resource-scope.md
  - oc-account-permission-e2e-current-state-audit.md
  - user-dimension-implementation-plan.md
---

# Tenant Access v2 全仓库执行计划

## 0. 完成定义

完成不是“新增 Authorization 类”或“前端能配置 Project”，而是同时满足：

```text
Account AuthN
  + Authorization AuthZ
  + every owner scoped repository
  + every provider binding
  + every async actor chain
  + minimal System permission UI
  + cross-principal/tenant red-team gates
  + old authority removal
```

终局不得保留：

- `shared-team-v1` 运行分支；
- Account role/permission 作为授权 truth；
- `Project.members` 作为 Membership truth；
- Token 中静态 Project 列表作为授权 truth；
- actorless business list/search；
- founder/owner 隐式读取他人数据；
- Provider 全量 inventory 后仅靠前端裁剪；
- 无 Tenant/Scope 的业务 Job、Event、Cache 或 Search index。

## 1. 实施纪律

1. 先写文档和失败测试，再改 authority。
2. 每个 Wave 必须独立通过 Gate；未通过不得开始删除旧路径。
3. `docs/design/` 只在相应代码已落地后更新，不提前声明目标为现状。
4. 新旧 authority 只允许短期 shadow/read-compare；不发布长期双写。
5. 所有迁移先 dry-run、备份、计数、digest、约束检查，再 commit。
6. 任一授权依赖不可用时 fail closed，不回退到 founder/shared-team/token projects。
7. 不复活空占位 Module，不新增第二个一级 Module。
8. 保留用户工作树中的无关修改；每个阶段核对 `git diff`。
9. 外部 Provider 实测在离线合同测试通过后进行；失败必须保留可恢复状态。
10. 每次发现新资源类型，先加入资源登记表和 Scope 决策，再写代码。

## 2. Wave 总览

| Wave | 交付结果 | 主要退出 Gate |
|---|---|---|
| W0 ✅ | 决策、详细设计、资源清单、基线冻结 | 文档校验、基线测试、全资源有 owner/scope |
| W1 ✅ | Authorization Domain/Application/Repository | 纯领域、SQL、并发、负向测试通过 |
| W2 ✅ | Account/AuthN 分离与 AccessContext | Account 不依赖 Authorization；同请求实时授权 |
| W3 ✅ | Project Membership authority 切换 | Project members 单一真相、兼容回填对账 |
| W4 ✅ | 个人域隔离 | Desk/Assistant/Schedule/Message/Notification 跨用户负例通过 |
| W5 ✅ | Project 与组织域隔离 | Goal/Intent/Work/Memory/Notebook/Information/Team/Audit 通过 |
| W6 ✅ | Hands、Automation、Workspace 与 Provider | session/job/workspace 无未绑定旁路 |
| W7 ✅ | Storage、Search、Cache、Stream、Export | 个人 namespace、revision cache/stream、scope backup 通过 |
| W8 ✅ | System 权限管理前端 | 邀请、授权、撤销、我的权限闭环；既有 IA 不变 |
| W9 ✅ | Authority cutover 与旧路径冻结 | token/Project.members 不再是运行期授权 truth；迁移可审阅、可恢复 |
| W10 ✅ | 全链路验收、部署与文档收口 | 全测试、迁移演练、红队、恢复、docs gate 通过 |

## 3. W0：设计、资源清单与保护性基线

### 3.1 产物

- ADR-0143；
- `tenant-access-v2-detailed-design.md`；
- 本执行计划；
- 机器可检查的资源登记表；
- 当前权限/数据路径测试基线；
- 迁移与回滚清单。

资源登记表字段：

```text
resource_type
owner_module
authority/store
current_scope_fields
target_scope_kind
scope_resolver
list/get/write paths
provider/cache/search/event paths
migration_source
cutover_wave
verification_tests
```

### 3.2 基线命令

至少执行：

```text
Account domain/permission/session/credential tests
Project/Goal/Intent/Adoption tests
Work/Planning/Memory/Notebook tests
Assistant/Schedule/Message/Notification tests
Information/Team/Audit tests
Task Session/Runtime Center/Workspace/Automation tests
HTTP/Application root/platform-boundary tests
Cockpit contract/type/build tests
ADR/design/document validators
```

已知环境依赖失败必须与行为失败分开记录，不得把 import/version 问题计为授权测试通过。

### 3.3 保护性测试

在实现前增加目标不变量测试：

- 只能存在一个新一级 Module `authorization`；
- Account 禁止 import Authorization；
- Owner Module 禁止直接读 Authorization 私表；
- Authorization schema/catalog id 稳定；
- 任意 Repository 新 list/search 必须接收 ScopeConstraint；
- forged Tenant/Scope/body fields 被忽略或拒绝；
- A 不能 get/list/search/update B principal 资源；
- 非 Project 成员不能访问 Project 资源；
- Tenant admin 不能读他人 Desk/Assistant 正文；
- 缺 Scope 的 Job/Event 被拒绝。

### 3.4 Gate W0

- ADR validator/index 通过；
- 设计/执行文档互链；
- 所有现有资源进入登记表，不留“稍后分类”的核心资源；
- 基线结果与已知失败记录完成；
- `git diff` 只包含本任务文件。

## 4. W1：Authorization 核心纵向切片

### 4.1 目标结构

```text
oc_app/modules/authorization/
├── __init__.py
├── api/
│   ├── __init__.py
│   ├── facade.py
│   └── types.py
├── application/
│   ├── __init__.py
│   ├── ports.py
│   └── service.py
├── domain/
│   ├── __init__.py
│   ├── model.py
│   ├── policies.py
│   ├── roles.py
│   └── errors.py
└── adapters/
    ├── __init__.py
    └── sql_repository.py
```

测试：

```text
oc_app/tests/check_authorization_domain.py
oc_app/tests/check_authorization_repository.py
oc_app/tests/check_authorization_application.py
oc_app/tests/check_authorization_architecture.py
```

### 4.2 Domain

实现并纯测：

- Tenant、ResourceScope、Membership、CapabilityAssignment；
- scope/ref 规范化；
- role catalog 与角色动作矩阵；
- capability catalog 兼容导入；
- AccessRequest/Decision；
- scope mismatch 与 cross-tenant deny；
- personal owner invariant；
- membership state/revision/CAS；
- capability revision；
- non-enumerating deny reason mapping。

### 4.3 SQL

在 Object DB owner migration 中增加 Authorization schema；不修改现有 Account/Project authority：

- authority marker；
- tenant；
- scope；
- scope membership；
- capability assignment；
- access revision。

测试唯一约束、事务回滚、CAS、并发、外键、非法 role/scope、查询索引和 SQLite upgrade。

### 4.4 Application/API

实现：

- bootstrap single Tenant；
- create/suspend/remove Membership；
- set capability assignment；
- current access snapshot；
- authorize one resource；
- query ScopeConstraint；
- list effective memberships；
- idempotent import API；
- PrincipalDirectory Port。

### 4.5 Gate W1

- Domain/Application/Repository 测试全绿；
- Account、Project、Work 尚未改行为；
- Authorization 对未知主体、未知资源、依赖失败全部 deny；
- 不出现对其他 Module 私表的 join；
- schema migration 可 fresh DB 与 legacy DB 重复 check。

## 5. W2：Account 认证分离与 AccessContext

### 5.1 Additive 导入

编写 dry-run/import：

- 创建默认 Tenant；
- 每个 Account 建 principal Scope；
- Account.role 导入 tenant membership role；
- permission profile/overrides 导入 capability assignment；
- 记录行数、digest、未知字段、冲突和回滚材料。

此阶段 Account 旧字段仍可读，Authorization 做 shadow compare，不作为最终 write authority。

### 5.2 请求链

新增平台组合：

```text
verify credential via Account
→ load live authorization snapshot
→ bind AccessContext in contextvar
→ invoke Module API
→ release context
```

修改 Caller/Actor composition：

- 新调用点读取 AccessContext；
- 不再以 founder bool 作为业务放行；
- Token projects 只作迁移观察字段，不参与最终裁决；
- permission/access revision 进入缓存 key。

### 5.3 跨模块旅程

建立 composition service：

- invite member；
- activate member；
- suspend/resume tenant member；
- lock Account；
- revoke sessions/credentials；
- effective-access projection。

编排接口幂等，部分完成 fail closed 并可重试；不得让 Account import Authorization。

### 5.4 Gate W2

- Account 单元测试保持；
- Authorization unavailable 时业务请求拒绝；
- Account authenticate 可独立测试且不 import Authorization；
- Session/Hand 同一 principal 得到同一 AccessContext；
- Capability/Membership 修改按 revision 及时失效；
- forged header/claim 不能覆盖 Tenant/Scope。

## 6. W3：Project Membership Authority Cutover

### 6.1 回填政策

为保持当前 shared-team 行为：

- 每个 active Account 对每个 non-archived Project 建显式 Project Membership；
- Project.owner_ref 对应主体为 project owner；
- 其他当前 active 成员默认 editor；
- archived Project 仍回填历史 membership，但写操作由 Project 状态拒绝；
- `Project.members` 中存在但 Account 不存在/不 active 的条目进入报告，不静默创建。

### 6.2 切换

- Project create 同事务/编排创建 Project Scope 与 owner Membership；
- Project list/get/context 使用 Authorization ScopeConstraint；
- members DTO 从 Authorization projection 组装；
- Project member administration 通过 Authorization command；
- Account `my_projects` 从 Authorization 查询；
- Session/Hand 不再把全部 active Project 签为 authority。

旧 `Project.members` 暂只用于 shadow compare，然后冻结写入，最终 W9 删除。

### 6.3 Gate W3

- 回填前后既有用户 Project 可见集合一致；
- 新用户默认无 Project；
- invite 指定 Project 后才可见；
- A/B 跨 Project list/get/update 负例；
- Project owner/editor/contributor/viewer 矩阵；
- Account Session 与 Hand parity；
- direct REST/MCP 无绕过。

## 7. W4：个人域隔离

按风险从高到低，每个子批次独立提交 Gate。

### W4.1 Desk

- 去除 founder-only；
- 每 principal 独立 provider namespace/binding；
- list/search/read/write/move/trash 全路径 Scope；
- A 无法猜 B path/ref；
- 旧 founder Desk 回填 founder principal。

### W4.2 Assistant

- Session/Run binding 持有 tenant/principal scope；
- list/get/start/continue/control 全部 owner filter；
- 禁止只靠 `oc_cockpit_` 前缀；
- 历史无可靠 owner 的 Session quarantine；
- HTTP/Provider gateway 负向测试。

### W4.3 Schedule

- list 与 detail/mutation 使用同一 ownership filter；
- 个人 Job envelope 带 actor/scope；
- suspend/revoke 后不再执行；
- provider 全量 job list 不直接返回。

### W4.4 Message/Notification/Adoption

- Message 保持 recipient authority，增加 tenant 归因与源动作重授权合同；
- Notification endpoint/list/update/delete tenant+principal scoped；
- Adoption run/checkpoint 明确 principal Scope，commit 转 Project Scope；
- 无新增 Attention Domain。

### Gate W4

- 两 active 用户的个人资源交叉矩阵全拒绝；
- Tenant admin 无个人正文读取；
- search/count/cursor 不泄漏；
- logout/suspend/access revision 清理 cache/stream；
- Provider unavailable 与 unauthorized 区分。

## 8. W5：Project 与组织域隔离

### W5.1 Goal/Focus

- 既有数据按当前产品共享语义回填 tenant Scope；
- Repository list/get/write 必带 Tenant Constraint；
- owner_ref 保留归因，不作为 ACL；
- 若未来支持 principal Goal，另行开放创建政策，不在本轮改前端产品结构。

### W5.2 Project Intent/Knowledge/Work

- Intent node、promotion、Task/DAG、Work Plan、Task Context 全部继承 Project Scope；
- list/search/pagination 在 authority 侧过滤；
- Project role 与动作矩阵；
- Task assignee 不改变 visibility；
- cross-project refs 与 Task Session binding 校验。

### W5.3 Memory/Notebook

- global memory 分类为 tenant 或 principal，不再含糊；
- Project/Task memory 按 Project Scope；
- OpenViking namespace/metadata 带 Scope；
- Vault binding 明确 Tenant/Scope；
- Notebook search/read/capture 不返回未绑定 Vault。

### W5.4 Information/Team/Audit

- Information Connector/Event pipeline 继承入口 Scope；
- Team state、draft、usage/learning 按 Tenant；
- Audit receipt 记录 Tenant/Scope，查询按 actor/target Scope；
- 普通用户与 Tenant auditor/owner 的 Audit view 分开。

### Gate W5

- Project A/B 成员矩阵覆盖所有 read/write/search；
- 同 Tenant 非成员无 Project 数据；
- 另 Tenant 即使同 slug/ref 也不可见；
- Notebook/Memory/Information Provider 查询前置过滤；
- 组织治理 Capability + Tenant role 取交集。

## 9. W6：Hands、Automation、Workspace 与 Provider

### W6.1 Host/Device/Session

- Host link 带 Tenant/Principal；
- Runtime Center inventory 只组合当前 principal links 与有权 Project bindings；
- zero allowed projects 不得退化成全量；
- Provider Session list/get/control 只接受 active binding。

### W6.2 Task Session

- candidate list 同时验证个人 Session 与目标 Project Task；
- attach 验证 owner/project/tenant、未占用与 capability；
- Task Session binding 冗余 Tenant/Project Scope；
- 项目成员只获得 Execution Record 权限，不隐式共享 transcript/terminal。

### W6.3 Workspace

- Workspace instance 标识 execution-site owner；
- Project binding 是显式跨 Scope 关系；
- manual Workspace 只来自当前 actor 有权机器；
- Project automation route 只选择明确 delegated/tenant-managed site；
- path/host metadata 按 runtime capability 分级投影。

### W6.4 Automation

- runner/policy/attempt 增加 Tenant/Project Scope；
- Prefect binding 不能跨 Tenant/Project；
- Project service principal 与 actor chain；
- retry/resume/HITL 执行时重新授权；
- Message recipient 由明确配置/责任关系确定。

### Gate W6

- A 不能 list/get/attach/control B 未绑定 Session；
- 非 Project 成员不能访问 attempt/route/workspace；
- Provider prefix/metadata 伪造测试；
- 撤权后旧 async job/retry 失败关闭；
- Provider 离线合同测试与至少一个真实 provider smoke。

## 10. W7：Storage、Search、Cache、Stream 与 Export

### W7.1 Storage

- Catalog schema 支持 tenant/principal/project 参数；
- path normalization、symlink escape、cross-tenant collision 测试；
- Object DB 全局物理布局保留；
- owner migrations 与 activation receipt 记录 scope version。

### W7.2 Search

- Memory/Desk/Notebook/Information 等索引带 Tenant/Scope/revision；
- Provider pre-filter 或 namespace isolation；
- total/count/suggestion 不泄漏；
- 旧无 Scope 索引重建，不混用。

### W7.3 Cache/Stream

- Server/Cockpit query key 带 principal/access revision；
- logout/account switch/revision change 主动清理；
- WebSocket/stream 在 revision 改变时重授权/断开；
- background snapshot 不使用全局用户无关 key。

### W7.4 Export/Backup/Restore

- Export 独立高风险 action；
- backup manifest 带 Tenant/owner/scope version；
- restore staging 验证 Scope 完整性；
- 单 Tenant/Scope 恢复演练；
- secret/正文不进入普通 Audit/log。

### Gate W7

- 路径逃逸、缓存串用户、索引串 Scope、stream 撤权、export 越权负例全绿；
- 共享 SQLite backup/restore 后 Authorization 与业务数据引用完整；
- 旧 cache/index 无运行读取。

## 11. W8：System 权限管理前端

### 11.1 不改变的内容

- 一级导航；
- 现有“空间”“知识”产品结构；
- Message/Assistant/Automation/Workbench 信息架构；
- 不新增 Today、待处理或授权空间 selector。

### 11.2 新增 System 能力

- 成员列表与邀请；
- pending/active/suspended 状态；
- Tenant Role；
- Capability profile/override；
- Project Membership 与 role；
- effective access preview；
- 我的权限；
- Session/Device/Credential；
- 授权 Audit。

Project 内成员视图调用同一 Authorization API，写操作不形成第二 authority。

### 11.3 前端安全适配

- 初始化 Access Manifest；
- action visibility 使用 allowed actions；
- deep link 失权统一恢复；
- query key/persisted cache 隔离；
- 401/403/404/409/503 明确状态；
- Phone/Desktop 相同 authority。

### Gate W8

- Owner 邀请并分配 Project 的完整 UI journey；
- Member 看自己有效权限；
- 非管理员无管理入口且 direct API 拒绝；
- 权限撤销后页面、cache、stream 更新；
- 现有导航/Space/Knowledge/Message UI contract 无非预期变化；
- typecheck/build/accessibility/critical E2E 通过。

## 12. W9：Authority Cutover 与旧路径删除

只有 W1–W8 全绿后执行。

### 12.1 Cutover 顺序

1. 冻结账号/Project 授权写面；
2. 备份 Object DB、Provider binding 和 Account 数据；
3. dry-run + digest；
4. import/回填；
5. shadow compare 零差异；
6. 切换 Authorization 为唯一 read/write authority；
7. 验证 Browser/Hand/worker journeys；
8. 删除旧运行分支；
9. 保留只读恢复材料，不允许运行 fallback。

### 12.2 删除目标

- Account persisted role/permission authority；
- Project.members persisted/API write authority；
- Session token `projects` 的授权作用；
- `_authorize_project_context` shared-team no-op；
- founder/owner 数据读取捷径；
- actorless repository list/search；
- Provider prefix-only ownership；
- `shared-team-v1` current handbook/code statements。

### Gate W9

- active tree 对旧 authority 标识的受控零命中；
- import 行数、membership/capability digest 与预期一致；
- 新账号默认无 Project，既有账号行为按显式 membership 保持；
- rollback rehearsal 可恢复到切换前备份；
- 无 runtime fallback/dual write。

## 13. W10：全链路验收与文档收口

### 13.1 测试层级

```text
pure domain
repository/migration
application policy
HTTP contract
MCP capability
worker/provider adapter
frontend unit/type/build
cross-surface parity
two-principal/two-tenant red-team
backup/restore
real provider smoke
```

### 13.2 红队矩阵

对每个资源类生成 A/B、T1/T2、member/non-member、role、entry、action 组合，重点验证：

- list/get/search/count/export；
- guessed ID/ref；
- stale token/cache/stream；
- async replay；
- cross-provider external ref；
- Tenant admin personal-content denial；
- direct REST/MCP 绕 UI；
- same slug/id in different Tenant。

### 13.3 文档收口

代码落地后更新：

- `docs/design/10-application/security.md`；
- `docs/design/10-application/composition.md`；
- `docs/design/20-modules/modules.md`；
- `docs/design/20-modules/collaboration.md`；
- `docs/design/20-modules/message.md`（只补 source reauthorization，不改模型）；
- `docs/design/20-modules/knowledge.md`；
- `docs/design/20-modules/project-workspace-lifecycle.md`；
- `docs/design/30-interfaces/http.md`、`cockpit.md`；
- `docs/design/40-runtime/runtime.md`；
- `docs/design/60-data/authorities.md`、`storage.md`；
- `docs/design/80-verification/e2e.md`；
- Handbook Account/Owner Administration/Recovery/Product Review；
- generated Role Map、capability/dependency artifacts。

### 13.4 最终 Gate

- 全量可运行测试通过；
- 环境缺失/外部依赖失败单独列明且无授权语义空洞；
- 两主体业务红队与 Authorization 跨 Tenant 决策红队零泄漏；
- 生产迁移与恢复演练证据完整；
- docs/code/generated artifact 无漂移；
- `git diff` 无无关或临时文件；
- Acceptance 报告列出所有命令、结果、未覆盖和后续观察项。

## 14. 回滚策略

### 14.1 W1–W8

均为 additive/shadow 或单模块 scoped cutover；失败时关闭新 read path，保留新表/字段供诊断，不把不完整授权
当作成功。任何回滚都不能回退成“Authorization 不可用时 shared-team 全放行”。

### 14.2 W9

Cutover 维护窗口内允许恢复切换前一致性备份并回到旧 release。切换后产生新授权写入前必须完成 smoke；一旦
接受新 authority 写入，不做字段级逆向双写，恢复只能使用完整数据库/配置备份和明确 replay procedure。

### 14.3 数据破坏防线

- 删除旧列/表前解析精确 DB 与 schema version；
- 先 SQLite backup/export 与 readback；
- 不使用宽目录递归删除；
- Provider 历史对象只 quarantine，不自动删除；
- migration commit 每步有 receipt 与 digest。

## 15. 实施进度表

| Wave | 状态 | 证据 |
|---|---|---|
| W0 | done | `docs/evidence/tenant-access-v2-w0-baseline-2026-10-15.md`：29 类资源、6 个横切面、26 项领域基线与结构门禁通过 |
| W1 | done | `docs/evidence/tenant-access-v2-w1-authorization-core-2026-10-15.md` |
| W2 | done | `docs/evidence/tenant-access-v2-w2-w3-access-and-project-2026-10-15.md` |
| W3 | done | `docs/evidence/tenant-access-v2-w2-w3-access-and-project-2026-10-15.md` |
| W4 | done | `docs/evidence/tenant-access-v2-w4-personal-scope-progress-2026-10-15.md` |
| W5 | done | `docs/evidence/tenant-access-v2-acceptance-2026-10-15.md` |
| W6 | done | `docs/evidence/tenant-access-v2-acceptance-2026-10-15.md` |
| W7 | done | `docs/evidence/tenant-access-v2-acceptance-2026-10-15.md` |
| W8 | done | `docs/evidence/tenant-access-v2-acceptance-2026-10-15.md` |
| W9 | done | `docs/runbooks/tenant-access-v2-cutover.md` |
| W10 | acceptance | 全量测试、文档与最终 diff 审计进行中 |
