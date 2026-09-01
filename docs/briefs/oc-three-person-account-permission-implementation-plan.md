# OC 三人协作账号与能力权限实施计划

> 状态：账号/能力与 Cockpit→Omnigent OIDC repo 实现完成；生产切换与 60 秒撤销闭环待执行
>
> 日期：2026-09-01
>
> 基线：`master@3d1dac89`
>
> 目标设计：`oc-three-person-account-experience-terminal-design.md` v2
>
> 实施原则：先建后端 permission authority，再开放管理 API，最后建设前端；业务数据始终采用 `shared-team-v1`，本计划不实现数据隔离。

---

## 0. 完成定义

本计划完成时：

1. Founder 与 Partner 默认都使用 `full-collaborator`，八项产品能力全部开启。
2. `account.manage` 仅由 `role=owner` 推导，不能通过 permission override 委派。
3. Cockpit 有可用的“成员与权限”页面，Founder 可邀请、停用、恢复、踢下线、撤销设备和按人勾选能力。
4. Partner 可在“我的账号与安全”查看自己的生效能力。
5. Assistant、Schedule、Automation、Runtime、Team、Architecture 不再直接依赖 `founder`；统一检查稳定 permission id。
6. Project、Goal、ProjectIntent、Task、Memory、Notebook 等团队业务数据对所有 active member 相同。
7. Browser Account Session 和 Hand 都从 live Account 获取权限，权限变更最长 60 秒生效且不强制整站登出。
8. Cockpit、REST、Runtime MCP 的允许/拒绝矩阵一致。
9. suspended、anonymous、bootstrap/client credential 不能进入 Human business surface。
10. 现有账号和数据无需人工迁移；缺失权限字段按 `full-collaborator` 安全升级。

OIDC 与 Omnigent 单点登录的首期兼容实现已按独立设计落地：Cockpit Panel 为预登记的 Omnigent Client 提供最小 OIDC issuer，前端自动完成顶层 handoff 和 deep-link 恢复。生产 identity migration/provider 切换尚未执行；Omnigent 60 秒 Session/WS 撤销仍是 Gate C。

---

## 1. 权限契约

### 1.1 Catalog v1

```text
assistant.use
schedule.manage
automation.manage
runtime.workbench
runtime.infrastructure
team.govern
team.optimize
architecture.use
```

固定非委派权限：

```text
account.manage  <- role=owner
```

### 1.2 Account 持久化

每个用户增加：

```json
{
  "permission_profile": "full-collaborator",
  "permission_overrides": {},
  "permission_revision": 1
}
```

兼容规则：

- 旧 active/invited/suspended 用户缺字段时，读投影按 `full-collaborator` 解析；
- 第一次账号写操作时 materialize 当前 schema；
- 未知 profile、未知 permission id、非 boolean override fail closed；
- public Account projection 可返回 profile/override/revision/effective permissions；
- password、preferences、invite hash 继续不进入 public projection。

### 1.3 授权规则

```text
effective(account):
  base = catalog.defaults(permission_profile)
  apply known boolean overrides
  if role == owner: add account.manage
  else: remove account.manage

shared-team-v1:
  active Account Session / Hand -> all team business data
  capability operation          -> require matching permission
  own credential/preference     -> require self
  account lifecycle/permission  -> require account.manage
```

---

## 2. Work package 与顺序

### WP0：基线与计划

变更：

- 落本实施计划；
- 固定独立 worktree/branch；
- 记录现有相关回归基线。

Gate：

- `git status` 只包含本任务文件；
- Account、Principal、Work、Memory、Assistant、Schedule、Automation、Team、Cockpit 现有测试可执行。

### WP1：纯 Permission Domain

新增：

- `oc_app/modules/account/domain/permissions.py`
  - catalog dataclass/JSON projection；
  - profile constants；
  - normalize/validate overrides；
  - effective permission 计算；
  - `has_permission` / `require_permission`；
- `oc_app/tests/check_account_permissions.py`。

修改：

- `oc_app/modules/account/domain/__init__.py` 导出稳定 API；
- Account domain manifest 记录 authority 与 mutation。

Gate：

- owner/member 默认能力一致；
- 仅 owner 拥有 `account.manage`；
- override 可关闭/恢复能力；
- 未知 permission/profile fail closed；
- catalog id 唯一且 projection 稳定。

### WP2：Account Store 与 Application

修改：

- `oc_app/modules/account/adapters/users.py`
  - 新用户默认 permission 字段；
  - 旧记录兼容投影；
  - `set_permissions(user_id, overrides, expected_revision)` CAS；
  - status/invite/ensure_owner 保存时规范化 schema；
- Account ports/facade/application：
  - `permission_catalog()`；
  - `get_effective_permissions(user_id)`；
  - `set_account_permissions(...)`，要求 `account.manage`；
- Contexture Account Role 增加 catalog/read/update tools；
- domain.yaml 增加 permission mutation。

Gate：

- Account Store 原子写、lock、CAS；
- Partner 不能修改权限；
- Founder 可修改自己或 Partner，但不能通过 override 委派 `account.manage`；
- Account 公开投影不泄密；
- 既有 Account 测试无回归。

### WP3：Session、Hand 与 Principal 传播

修改：

- `session_tokens.py`：
  - verify 时从 live Account 计算 `permissions`；
  - shared-team 下 active member 获得全部非 archived Project；
  - claims 返回 permission revision；
- `credentials.py`：
  - Hand verify 使用 live effective permissions；
  - member 可在拥有 `architecture.use` 时签发 architecture credential；
  - shared-team 下可见全部非 archived Project；
- `platform/invocation/principal.py`：Caller 增加 permissions；
- `InvocationContext` 与 ApplicationServices actor composition 增加 permissions；
- Cockpit Panel Principal 增加 effective permissions。

Gate：

- Account Session 与 Hand 对同一用户得到相同 permissions；
- 修改权限后旧 token 的下一次验证得到新权限，不必重发 token；
- suspend/revoke session 语义保持；
- client/bootstrap 不继承 Human permissions；
- Partner 默认拥有全 Project scope。

### WP4：能力 Gate 迁移

按顺序迁移，每个 Domain 单独测试：

| Domain | 当前 | 目标 |
|---|---|---|
| Assistant | `require_founder` | `assistant.use` |
| Schedule | founder + owner | `schedule.manage`，shared-team job |
| Automation | `_founder` | `automation.manage` |
| Project Workspace / Host placement | founder | `runtime.infrastructure` |
| Runtime/Task Session/Workbench control | founder/project branch | `runtime.workbench` |
| Team governance | founder | `team.govern` |
| Team Ops | `_require_founder` | `team.optimize` |
| Architecture credential/surface | owner | `architecture.use` |
| Account admin | founder | 保留 owner-derived `account.manage` |

实现纪律：

- Actor 增加 `permissions`，Domain 调用共享 `require_permission`；
- 不在 Controller/Panel 重复实现授权；
- UI 可以按 permission 改善入口，但后端 Domain 是最终 Gate；
- 稳定拒绝码为 `permission_required` + permission id；
- Provider unavailable 与 permission denied 分开。

Gate：

- Partner full-collaborator 可使用上述全部能力；
- 单项 override=false 后对应 Domain 拒绝；
- Founder 若主动关闭某能力也被同样拒绝，只有 `account.manage` 固定；
- direct REST/MCP 无法绕过；
- 现有 owner/receipt/CAS/safety gate 保留。

### WP5：shared-team 数据访问一致化

修改：

- Account project projection 不再依赖 Project.members；
- Project/Goal/ProjectIntent/Notebook 补 active team member 最终 Gate；
- Work/Project Context/Memory 将 active member 视为全部 Project；
- Global Memory 改为 team-shared；
- Schedule team data 不再按创建者隔离；
- Audit 增加团队业务 receipt 投影，security audit 保持 Account manager only；
- `members` 暂不作为 UI/授权 truth，不删除字段和历史数据。

Gate：

- Founder、Partner A、Partner B 对业务资源 list/get/write 结果一致；
- Desk、preferences、credential plaintext 仍按 self；
- anonymous/suspended/workload credential fail closed；
- 未来 `project-scoped-v2` seam 集中在 AccessDecision，不散落常量。

### WP6：Founder Account Admin HTTP

新增 Account Human endpoints（仅 Account Session + `account.manage`）：

```text
GET  /v1/account/permission-catalog
GET  /v1/account/accounts
POST /v1/account/accounts/invite
POST /v1/account/accounts/status
POST /v1/account/accounts/revoke-sessions
GET  /v1/account/accounts/permissions?user_id=
POST /v1/account/accounts/permissions
GET  /v1/account/accounts/credentials?user_id=
POST /v1/account/accounts/credentials/revoke
```

约束：

- Account Session required；Hand/architecture/client/bootstrap 全拒绝 admin；
- 邀请码明文只在 invite/resend 成功响应出现一次；
- permission write 使用 expected revision；
- 账号不存在与越权按接口威胁模型返回 404/403；
- last owner、suspend、session epoch 现有约束保留。

Gate：Account HTTP 集成测试覆盖 Founder/Partner/suspended/Hand、CAS 冲突和秘密字段。

### WP7：Cockpit Panel API

新增：

```text
GET/POST /api/admin/accounts/...
GET      /api/account/permissions
```

Panel 只做：

- cookie admission；
- schema/size 校验；
- 同 principal bearer 转发；
- 私域错误到稳定 UI 错误的映射；
- 邀请 install/activation link 所需 public origin 组装。

Panel 不保存 permission、不猜 Founder、不维护 catalog。

Gate：Panel unit/integration 测试证明 Partner 无法访问 `/api/admin/*`，但其 Assistant 等能力不再被 Panel role 分支挡住。

### WP8：Cockpit“成员与权限”页面

信息架构：`系统与设置 -> 成员与权限`，仅 Account manager 导航可见；Partner 自身权限在“我的账号与安全”只读。

桌面：三人列 × 九项权限行；移动：单成员 detail。沿用 Cockpit token、density、Button/StatusBadge/ErrorState，不引入新视觉体系。

组件：

- `MembersPermissionsDomain.tsx`：数据加载、矩阵、draft、CAS save；
- `MemberSummary.tsx`：状态/登录/设备；
- `PermissionMatrix.tsx`：catalog-driven rows；
- `InviteMemberDialog.tsx`；
- `MemberLifecycleActions.tsx`；
- API/query keys/types；
- E2E mock routes 和 specs。

交互 Gate：

- 默认 full-collaborator 八项全开；
- `account.manage` 锁定；
- unsaved diff 与一次保存；
- reset profile；
- CAS 冲突可恢复；
- Provider unavailable 与 permission denied 分开；
- keyboard、focus、mobile、reduced motion；
- 不出现 scope/Role/Tool/session_epoch 等内部术语。

### WP9：Onboarding 与设备闭环

- 邀请链接/激活页面；
- 首次 Checklist；
- HandsPanel 等待 heartbeat；
- 删除“找 Founder 要 token”和 Omnigent 独立登录提示；
- Partner 默认进入共享业务首页。

Gate：真实 Partner 从 invite 到 Assistant 提问/Workbench 进入的桌面和手机 E2E。

### WP10：OIDC、Omnigent 与撤销

按 `cockpit-omnigent-seamless-auth-terminal-design.md`：

- IdP 选择和两个 OIDC Client；
- current Founder identity binding；
- Partner invite claim；
- automatic top-level handoff/deep-link restore；
- single logout；
- suspend/permission revoke event；
- Omnigent HTTP/WS 最长 60 秒收敛；
- local password migration closeout。

Gate：一次登录；Assistant/Workbench 默认 Partner 可用；停用或撤销 runtime permission 后活动控制连接收敛。

---

## 3. 数据迁移

本计划不搬业务数据。Account 采用 lazy-compatible schema：

1. 备份 `platform.users`；
2. 新代码先能读取旧 schema；
3. admin/permission 首次写时写入 permission fields；
4. migration report 只输出 user id/status/revision，不输出 password/invite hash/preferences；
5. rollback 代码忽略新 public permission fields，但不得丢失 Account secret record；
6. OIDC 字段迁移另设 Gate。

迁移检查入口（默认只读；输出不含 password/preferences/invite hash）：

```bash
python -m oc_app.modules.account.adapters.users permissions-migration
python -m oc_app.modules.account.adapters.users permissions-migration --apply
```

---

## 4. 验证矩阵

每个 permission 至少覆盖：

```text
owner + granted       allow
owner + revoked       deny（account.manage 除外）
member + granted      allow
member + revoked      deny
suspended             deny
account session       according to live permission
hand                   according to live permission
client/bootstrap      deny Human capability
anonymous              deny
```

协议面：

```text
Domain Application
Contexture Runtime MCP
direct Human REST
Cockpit Panel API
Cockpit Web E2E
```

回归至少包括：

- Account domain/store/http/session/credential；
- Principal propagation；
- Assistant HTTP/domain；
- Schedule；
- Automation control/runtime center；
- Project Workspace/Hands/Task Session；
- Team/Team Ops；
- Architecture auth；
- Work/Memory/Notebook/Project/Goal shared-team；
- Cockpit typecheck/build/e2e。

---

## 5. 提交与回滚边界

建议按可独立回滚的竖切提交：

1. `docs(account): plan three-person permission rollout`
2. `feat(account): add versioned capability permission authority`
3. `feat(auth): propagate live permissions through sessions and hands`
4. `feat(authz): replace founder gates with capability permissions`
5. `feat(account): expose founder member and permission administration`
6. `feat(cockpit): add members and permissions control surface`
7. `feat(account): enable explicit shared-team business access`
8. `feat(onboarding): close invite device and first-use journey`
9. `feat(auth): unify cockpit and omnigent identity lifecycle`

不在一个提交中同时迁移全部 Domain 和前端；任何 Gate 失败可以回退一个竖切，不回退 Account/Storage 文件。

---

## 6. 当前执行状态

| WP | 状态 | 证据 |
|---|---|---|
| WP0 | complete | 独立 worktree `one-creator-account-audit`；基线与验证命令固定 |
| WP1 | complete | versioned catalog、`full-collaborator`、override/fixed permission 与纯 domain tests |
| WP2 | complete | Account schema v2、旧账号 lazy projection、CAS、非委派 owner、dry-run/apply migration report |
| WP3 | complete | Account Session/Hand live permission；client/bootstrap 不携带 Human permissions；全 active Project scope |
| WP4 | complete | Assistant/Schedule/Automation/Runtime/Team/Architecture 全部改为稳定 permission id；Account 保留 `account.manage` |
| WP5 | complete | Work/Goal Context/Project Intent/Memory/Notebook/ActionFlow 统一 shared-team；业务 receipts 团队共享，Account security receipts 分离 |
| WP6 | complete | Account Human admin HTTP、稳定 403、CAS 409、设备与 Session 撤销、lifecycle receipt |
| WP7 | complete | Panel `/api/members*` 与 `/api/my-permissions` 同 principal 转发；不保存 catalog/permission |
| WP8 | complete | catalog-driven 成员矩阵、邀请、状态、下线、设备撤销、只读“我的能力”、桌面/手机 E2E |
| WP9 | complete（当前密码阶段） | fragment 安全激活链接、onboarding 自助设备文案、真实 Partner login→能力→Assistant→Workbench E2E；删除第二套登录提示 |
| WP10 | repo implementation complete；production/Gate C pending | Panel 单 Client OIDC issuer、Omnigent 原生 OIDC 配置、自动顶层 handoff、deep-link 恢复、统一 logout、密钥 bootstrap 和备份优先 identity migration 已实现；生产 provider 切换未执行，Omnigent back-channel/WS 60 秒撤销仍需上游能力 |

### 6.1 实际实现决策

- Panel 路径采用 `/api/members*`，而不是草案中的 `/api/admin/accounts*`；Web 只需要一个成员资源族，所有路径仍由 `account.manage` 保护。
- 权限勾选采用逐项即时 CAS 保存，不保留浏览器 draft。三人规模下它少一次“保存”动作，同时每次变更都有独立 revision 与 lifecycle receipt。
- 激活链接使用 `#invite=<one-time-code>`。fragment 不发送给服务器、不进入 Referer；Login 复制到内存后立即从地址栏移除。
- Account 权限写不 bump `session_epoch`。Session/Hand 每次验证读取 live Account，因此旧登录无需退出即可看到新权限；停用/踢下线仍通过 epoch 回收整段会话。
- `account.manage` 不能 override，普通 invite 也不能传 `role=owner`；唯一 owner 建立路径仍是私域 bootstrap/recovery。
- shared-team business audit 使用团队视图；`cockpit://account/*` security receipt 从业务视图排除，只允许 `account.manage` 读取。

### 6.2 已执行的发布 Gate

```text
Domain layout: 16 owner modules × 4 layers PASS
OC App target architecture: PASS
MCP Role map freshness: PASS
OC App module contracts: 15 owner-module checks PASS
Account permissions/domain/http/session/credentials/audit: PASS
Assistant/Schedule/Automation/Runtime/Workspace/Task Session/Team/Memory/Work: affected suites
Cockpit Panel: TypeScript build
Cockpit Web: TypeScript/Vite build + oxlint + UI boundary
Members/permissions + Assistant + Workbench: Chromium 10/10
Real Partner login + invitation activation: Chromium 2/2
```

仓库 hygiene Gate 仍会报告基线已有的 retired path
`.gen/oc-app-goal-declarations.v1.json`；本任务没有删除或改写该非本任务文件。
