# OC 账号与权限体系 E2E 现状审计

> 状态：现状基线，供重构讨论；本文不提出重构方案
>
> 日期：2026-09-01
>
> 代码基线：`master@3d1dac89`
>
> 运行数据快照：2026-09-01（仅记录脱敏后的账号、数量、权限结构和文件模式，不记录密码 hash、token hash、文档正文或业务内容）

---

## 0. 执行摘要

当前 OC 已经不是“只有一个共享密码”的系统。它具备一套可工作的单租户多成员基础：

- 平台账号表，角色 `owner/member`，状态 `invited/active/suspended`；
- 一次性邀请码激活，scrypt 密码 hash；
- 12 小时默认的签名 Session，验证 active/role/`session_epoch`；
- 浏览器账号 Session、Hand、bootstrap、client、architecture credential 分型；
- Project `members` 作为 Partner 项目范围的唯一声明来源；
- Principal 从 Browser/Hand 传播到 OC App invocation context；
- Work、Memory、Desk、Audit、Schedule、Team Ops 等若干域已经执行项目、owner 或 Founder 闸门。

但它还不是一套端到端一致的权限系统。准确结论是：

> **账号与身份传播主干已经建立；数据以共享物理存储为主，依赖逻辑隔离；不同 Domain 的授权实现不一致，部分关键对象只有 Cockpit 投影过滤，底层通用 API 并未执行相同限制。**

目前最需要重视的事实：

1. Founder 开户、邀请、停用、踢人没有 Cockpit 管理页面，也没有公开 Human REST；主要通过私域 CLI 或 founder-only Account Tool 完成。
2. Partner onboarding 的登录/激活和“我的手”已经自助化，但静态接入文案仍写“向创始人要 token”，与页面顶部的自助签发相矛盾。
3. 当前生产快照没有真实 active Partner，也没有任何 `project_member` 记录；所以 Partner E2E 主要由代码和测试定义，未被真实多人数据持续验证。
4. Project、Goal、ProjectIntent 和 Notebook 的底层授权存在明显缺口；有效的人类/Hand credential 可绕开 Cockpit 的页面过滤，直接触达未一致授权的通用接口。
5. Work/Task 在 Project 级有可靠闸门，但项目内部是共享看板：项目成员可读写该项目全部任务，不是“每个人只操作自己的 Task”。
6. OC 核心 Object DB 和 Kanboard 都是全局共享数据库，不是每用户物理分库；只有 Desk 已按 principal 建独立目录。
7. Omnigent 与 OC Account、Kanboard admin 仍是三个独立账号域，尚未统一身份和生命周期。

因此，当前安全性不能用一句“有隔离”或“没隔离”概括，必须按资源域分别判断。

---

## 1. 范围与术语

本文沿用产品语义：

- **Founder**：OC Account `role=owner`，Invocation Principal 带 `oc:founder`；
- **Partner**：OC Account `role=member`，项目范围来自 Project `members`；
- **Account Session**：Cockpit 浏览器登录后使用的 `oc1.*` bearer，浏览器只持有 HttpOnly cookie；
- **Hand credential**：Claude Code/Codex/Hermes 代表某个 Account 调用 OC；
- **Client/bootstrap credential**：安装、分发、设备管理等窄用途机器凭据；
- **Project membership**：能否进入一个业务项目的授权关系，不等于资源 owner；
- **物理隔离**：不同用户数据落在不同数据库/目录，存储层天然分开；
- **逻辑隔离**：数据共库/共目录，应用查询必须按 principal/project/owner 过滤。

本文审计三层，不能互相替代：

1. UI 是否显示；
2. Cockpit Panel 是否过滤/拒绝；
3. OC App Domain/API 是否在最终执行点拒绝。

只有第 3 层成立，才可称为后端权限边界。

---

## 2. 当前存在的身份域

| 身份域 | 用户/主体 | 凭据 | 资源 | 当前关系 |
|---|---|---|---|---|
| OC Account | Founder、Partner | 密码 → Account Session | OC 业务对象、Cockpit | 主账号域 |
| OC Hand | 某 Account 的机器/Agent | `oc_hand_*` hash ledger | OC MCP/REST | 归属 Account，可单独撤销 |
| OC bootstrap/client | 安装器、OC Client | 短期/窄 scope token | Distribution、设备管理 | 与 Human 分离 |
| OC architecture | Founder 的架构 Hand | architecture token | Founder 扩展能力 | 仅 owner 可签发 |
| Kanboard | 内置 `admin` | Kanboard 自身账号/API | 物理 task DB | OC Work Adapter 的后端实现，不等于 OC 用户 |
| Omnigent | Omnigent user/admin、Host、Runner | Omnigent Session/device grant | Session/terminal/files | 与 OC Account 尚未统一 |
| Provider | Hermes/Claude/Codex 等 | Provider 原生登录 | 模型与运行时 | 不由 OC Account 保存或搬运 |

用户看到的是一个 Cockpit，但底层并非一个账号体系。尤其不能把 Kanboard `admin` 或 Omnigent `root/admin` 理解为 Founder 的同一身份。

---

## 3. 账号模型和生命周期

### 3.1 Authority 与物理位置

账号 authority 是：

```text
Storage platform.users
  -> durable/git/platform/users.json
```

credential authority 是：

```text
Storage platform.credentials
  -> durable/git/platform/credentials.json
```

两者是平台级共享文件，位于任何用户 Desk/Home 之外。运行实例中两个文件均为 `0600`。这防止普通 OS 用户直接读取，但业务层仍需要 owner/project 授权。

### 3.2 角色与状态

| 字段 | 当前值 | 含义 |
|---|---|---|
| role | `owner` / `member` | Founder / Partner 的粗粒度平台角色 |
| status | `invited` / `active` / `suspended` | 邀请待激活、可用、停用 |
| session_epoch | integer | 踢下线、停用或主动撤销 Session 时递增 |

约束包括：

- 用户 id 只允许小写字母、数字和连字符；
- 密码最少 8 位，持久化为 salted scrypt record；
- 邀请码只存 SHA-256，明文只在签发返回中出现一次；
- 邀请默认 7 天，可重发并立即作废旧码；
- 最后一个 active owner 不能被停用；
- 最多 200 个账号；
- 当前没有自助注册、找回密码、MFA、SSO 或邮箱验证。

### 3.3 浏览器 Session

登录/激活成功后，Account 签发：

```text
oc1.<base64 claims>.<HMAC>
claims = sub, role, epoch, iat, exp, jti
default TTL = 12h; maximum = 7d
```

Cockpit 通过 host-only `oc_session` Cookie 保存，属性为 `HttpOnly; SameSite=Strict`，生产可配置 `Secure`。

每次 Account Session 验证会检查：

- HMAC 和到期时间；
- Account 仍存在且为 active；
- role 与当前账号一致；
- `session_epoch` 与当前账号一致；
- 从实时 Project 数据反查非 archived membership。

因此 suspend/kick/role 变化可以使旧 OC Session 失效，不必等待 12 小时自然到期。Cockpit Panel 每次请求通过 `/v1/account/self` 取得 principal；代码注释仍提到 60 秒缓存，但当前该调用路径没有跨请求缓存，应以实际实现而非注释为准。

### 3.4 Machine credential

Hand/bootstrap/client/architecture token 的明文同样只在签发时返回一次，持久化只存 SHA-256。验证时会重新检查：

- credential 未撤销、未过期；
- owner Account 仍 active；
- 角色允许该 credential kind；
- 当前实时 Project membership。

公网 gateway 缓存 hash-only admission projection，撤销最坏约 60 秒完全生效。每个 Account 只能在自助接口中列出/撤销自己的 Hand；architecture credential 仅 owner 可签发。

---

## 4. Founder E2E 当前流程

### 4.1 第一个 Founder 建立

第一个 owner 无人可邀请，只能在私域执行 Account adapter CLI 的 `bootstrap`。这不是 Cockpit onboarding 页面的一部分，也不是公网入口。

```text
私域运维/CLI bootstrap
  -> 创建 owner Account
  -> 设置初始密码并直接 active
  -> Founder 打开 Cockpit 登录页
  -> 用户名 + 密码
  -> Account Session Cookie
  -> Cockpit
```

这意味着首个 Founder onboarding 当前依赖部署者/仓库操作知识，产品内没有“初始化组织”向导。

### 4.2 邀请与管理 Partner

当前 AccountApplication 已实现 founder-only：

- list accounts；
- invite account；
- set status（suspend/resume）；
- revoke sessions（CLI 名称 `kick`）。

但这些操作只暴露为 private CLI 或 Contexture Account Tool。Cockpit Web 和 Account Human HTTP 没有成员管理入口。因此真实流程是：

```text
Founder 进入私域 CLI / founder Account Tool
  -> 创建 user id、display name、member role
  -> 得到一次性邀请码
  -> 通过系统外渠道发给 Partner
```

当前缺少：成员列表页、邀请状态、重发/作废、项目授权编辑、停用确认、Session/Hand 影响预览和审计汇总。

### 4.3 分配项目权限

Project `members` 是 Partner 项目权限的唯一 truth。Account 不另存授权项目。Founder 需要修改 Project declaration/Project API，使 Partner id 进入 `members`；Account Session 和 Hand credential 在验证时反向计算可见项目。

当前 Cockpit 没有完整的“成员 × 项目”权限管理矩阵，Founder 无法从账号页面一次看清某人的实际项目范围。

### 4.4 Founder 自己接入 Hand

Founder 登录后进入“系统与设置 → 接入”，页面顶部“我的手”可：

- 选择机器名和 engine；
- 自助签发一个归 Founder 的 Hand token/install command；
- 明文仅显示一次；
- 查看自己的活动 Hand；
- 撤销自己的 Hand，网关最多 60 秒刷新。

Founder 的 owner 角色使其 Hand 获得全部非 archived Project，并可签发 architecture credential。Founder 在多数 Founder-only Domain（Schedule、Team Ops、Project Workspace 写操作、Assistant 第一阶段）由后端再次检查 `founder`，不是只靠页面显示。

### 4.5 停用与踢下线

- `suspend`：Account 变 suspended，并递增 epoch；Browser Session 和该 Account 的 Hand 验证失败。
- `kick` / revoke sessions：账号保持 active，但递增 epoch，只使浏览器 Account Session 失效；长期 Hand 不随 session epoch 失效。
- 撤销 Hand：按 owner + label 精确撤销指定机器凭据。

当前没有统一的“停用一个人”编排来同时处理 OC Session、全部 Hand、Omnigent Session、Provider Session 和正在运行的自动任务。

---

## 5. Partner E2E 当前流程

### 5.1 收到邀请与激活

Partner 从 Founder 的系统外渠道得到一次性邀请码，打开与登录相同的 Cockpit 页面，点击“我有一个邀请码”，输入：

- 邀请码；
- 新密码；
- 密码确认。

激活成功后直接获得 Account Session 并进入 Cockpit。无效、过期、已使用邀请码统一返回同一错误，避免邀请码状态枚举。

### 5.2 进入 Cockpit

Cockpit Shell 不再根据 Founder/Partner 切两套导航；两者看到相同的能力入口。注释明确声称“隔离在数据侧完成”。Panel 用当前 Account Session 调 OC App，再把页面投影为当前 principal 可见数据。

这是一个正确的产品方向，但当前实现不能完全兑现：部分 Panel 资源确实过滤，部分底层 Domain API 没有同样的最终授权。详见 §8。

### 5.3 接入自己的机器

Partner 同样可在“接入”页自助签发自己的 Hand，无需 Founder SSH 发 token：

```text
Partner Account Session
  -> POST /v1/account/hands
  -> Account 强制 owner=当前 principal
  -> 一次性 install command
  -> 本机 OC Client / Hand 使用独立 bearer
```

凭据不能签给别人，列表也只显示自己的 credential。Partner 不能签发 architecture credential。

但静态 onboarding 文案 Step 0 仍写“由创始人给你的准入 token”，与页面顶部的自助能力矛盾；用户可能误以为仍需联系 Founder。

### 5.4 Project adopt/bind 与日常使用

Partner 的 Account Session/Hand principal 带 `projects=(members reverse index)`。正常路径：

1. 安装 OC Client；
2. 在项目目录执行 `/adopt` 或 `/project bind <slug>`；
3. Project Binding 在签发时检查 Partner 是 project owner 或 member；
4. 使用 `/work`、`/team`、`/learn` 等 surface；
5. Work、Memory、Project/Goal Context 等已正确接入的 Domain 按 allowed_projects 拒绝越权。

### 5.5 使用中的实际权限语义

Partner 当前不是“只能操作自己的个人任务”，而是“进入被授权 Project 后，共享操作项目看板”：

- WorkApplication 对每次操作先执行 Project gate；
- 通过后可 list/get/create/update/move/archive 该项目内的 Task；
- Task 没有 OC Account owner 维度，Kanboard `owner_id` 是看板用户/assignee 语义，不是 OC principal 授权；
- 因而同一 Project 内的 Partner 之间不存在 Task 级数据隔离。

这可能是团队协作语义，也可能偏离旧文档中“执行严格归个人”的目标；本文只记录现状，不在这里裁决。

### 5.6 被停用后

Partner Account suspended 后：

- 旧 Account Session 验证失败；
- 新登录失败；
- 该 Account 的 Hand 在实时验证中失败；
- gateway 的旧准入缓存最多 60 秒后失效；
- per-principal Desk 数据仍保留；
- 业务对象、评论和 audit attribution 仍保留，不做级联删除；
- Omnigent/Provider 的独立 Session 不会由当前 OC Account 自动撤销。

---

## 6. Principal 传播链

### 6.1 Browser

```text
Browser oc_session
  -> Cockpit Panel /api/*
  -> Account /v1/account/self 验证 token + live Account + epoch
  -> Panel Principal(id, founder/member, projects, credential)
  -> Panel 以同一个 Account bearer 调 OC App
  -> BearerAuthenticator 验证并生成 Contexture Principal
  -> bound(principal)
  -> Invocation Caller(principal_id, founder, allowed_projects)
  -> actor-bound Domain Application
```

Panel 在每次下游调用显式携带 principal，不使用进程级可变“当前用户”，避免并发请求串 identity。

### 6.2 Hand / machine

```text
Hand bearer
  -> public gateway hash admission
  -> OC App CompositeTokenVerifier
  -> live Account + credential kind + current Project membership
  -> Contexture Principal
  -> Invocation Caller
  -> actor-bound Domain Application
```

### 6.3 Credential kind 只限制入口，不代替业务授权

通用 Human HTTP 只拒绝 `bootstrap` 和 `client` kind。Account Session、Hand 和 architecture credential 都可以进入 HUMAN_ROUTES；随后必须由每个 Domain Application 自己检查 project/owner/founder。

这正是当前风险根因：如果 Domain Application 没有 actor gate，合法 Hand 可以直接调用该通用 REST，而不经过 Cockpit 页面过滤。

---

## 7. 物理数据布局与隔离方式

### 7.1 当前 authority 布局

| 数据 | 物理落点 | Scope 声明 | 实际隔离 |
|---|---|---|---|
| Account | `durable/git/platform/users.json` | platform | 单文件，共享；应用逻辑控制 |
| Credentials | `durable/git/platform/credentials.json` | platform | 单文件，共享；owner 过滤 |
| OC Object DB | `state/oc.db` | global | 单 SQLite，共享；表内 owner/project 字段 |
| legacy tenant DB | `state/tenants/{principal}/oc.db` | recovery/principal | 恢复资产，`normal_read=false`，不是当前业务 authority |
| Project/Memory/Context | `durable/git/projects/{project}/...` | project | 按项目目录，不按用户 |
| Goal Context | `durable/git/goals/{goal}` | goal | 按 Goal，不按用户 |
| Global Memory/Resources/Team | `durable/git/global/...` | global | 全局共享 |
| Desk | `durable/desks/{principal}` | principal | 每 principal 独立目录，强物理分界 |
| Work/Kanboard | `kanboard/db.sqlite` | 全局实例 | 单 SQLite，共享；OC Adapter 以 Project gate 逻辑隔离 |
| Notebook | `OC_NOTEBOOK_DIR` 指向的单一 Vault | global config | 单 Vault；当前 API 无 principal/project gate |
| Omnigent | Provider 自有 data/database | provider | Omnigent 自己的 user/ACL；与 OC Account 分离 |

`state/tenants/{principal}/oc.db` 容易造成“已经每用户分库”的误解。Storage catalog 明确把它标为 `recovery.legacy-runtime-db`、`normal_read=false`；当前 authoritative Object DB 是全局 `state/oc.db`。

### 7.2 运行快照

脱敏快照显示：

- Account 共 6 个：1 个 active Founder（`carter`），5 个 suspended 性能审计 owner；
- 没有 active `member`；
- credential 共 2 个，均为 `carter` 的 active Hand；
- Project 7 个，全部 owner 为历史语义 `principal://founder`；
- `project_member` 为 0；
- Goal 4、Area 7、ProjectIntent node 7、Audit record 736；
- Kanboard 有 16 个 project、57 个 task、1 个内置 `admin` user，`project_has_users` 为 0；
- per-principal Desk 目录存在 `carter`、`founder` 和一个性能审计账号；
- legacy tenant DB 存在 `carter`、`founder`、`e2e-founder`。

这个快照说明当前多人隔离主要由代码设计和自动测试证明，而不是由真实 active Partner 数据持续演练。

### 7.3 OS 文件权限

- Storage 根和 `state/` 为 `0700`；
- Account、credential、`state/oc.db` 为 `0600`；
- Desk 根为 `0700`；
- Kanboard 目录/DB 自身显示为 `0755/0644` 且 owner 为容器映射用户，但其父级 Storage 根是 `0700`，宿主其他用户仍不能穿透父目录读取。

OS 模式只是最后一道本机边界；它不能弥补应用层 API 越权。

---

## 8. Domain 权限现状矩阵

### 8.1 已有明确后端闸门

| Domain / 资源 | 当前规则 | 隔离强度 |
|---|---|---|
| Account self | 只能读当前 Account 的公开投影 | 强 |
| Account admin | list/invite/status/revoke session 必须 Founder | 强，但只有私域 surface |
| Account Hands | issue/list/revoke 强制当前 owner；architecture 仅 Founder | 强 |
| Desk | Repository factory 直接选择 `desks/{principal_id}` | 强物理隔离 |
| Audit receipts | append/list 固定当前 `owner_ref` | 强逻辑隔离 |
| Work/Task | 所有入口调用 `_project()`；非 Founder 必须在 allowed_projects | 强 Project 隔离；项目内不隔离 Task owner |
| Memory | Project memory 需 membership；global memory 仅 Founder | 强逻辑隔离 |
| Project Context | 非 Founder 需 allowed project；越权隐藏为不存在 | 强逻辑隔离 |
| Goal Context | Founder 或 Goal `owner_ref == caller.ref` | 强 owner 隔离，但与 Goal 元数据读取规则不一致 |
| Project Workspace | read 按 Project；write/confirm Founder-only；Partner 隐去 workspace path/fingerprint | 强 |
| Project Binding | owner 或 Project member 才能签发 | 强 |
| Schedule | 全部操作 Founder-only，并有 job ownership ledger | 强 |
| Team Ops | 服务层统一 `_require_founder()` | 强 |
| Assistant | 第一阶段 Founder-only；Provider run 还检查 owner | 强 |
| Automation control | Runner/policy 关键变更执行 Founder 或 Project policy gate | 有 actor gate，需纳入回归矩阵 |
| Task Session binding | 以 principal/project/owner 元数据约束候选、创建和释放 | 有 actor gate，需持续 E2E |

### 8.2 已确认的不一致/缺口

#### A. Project 元数据和 CRUD

`ProjectApplication.list_projects()`、`get_project()`、`upsert_project()`、`transition_project()`、`replace_components()` 没有 actor，也不执行 Project membership/Founder 检查。

通用接口：

- `GET /v1/projects`
- `POST /v1/projects`

只要求通过 Human authenticator。有效 Account Session、Hand 或 architecture credential 均可到达。后果是 Partner 即使在 Cockpit 投影中只看到成员项目，仍可能通过直接 API：

- 枚举所有 Project，包括 `exposure=private`；
- 读取 owner、members 和其他元数据；
- 创建/修改任意 Project（受 schema/CAS 约束，但不受 caller 权限约束）。

Project Context 和 Project Workspace 已正确授权，形成“同一 Domain 内不同接口安全语义不一致”。

#### B. Goal / Area / Focus

`GoalApplication` 的 list/get/upsert/update_focus 没有 actor gate：

- `GET /v1/areas`、`GET /v1/goals`、`GET /v1/focus` 可被任意 Human credential 读取；
- `POST /v1/goals`、`POST /v1/areas` 可被任意 Human credential 写入；
- Goal Context 却按 owner/founder 授权。

因此 Goal 的元数据与其 Context 不是同一个权限边界。

#### C. ProjectIntent

`ProjectIntentApplication` 记录 `created_by_ref`，但 get/read/create/patch/transition 不校验 caller 是否能访问该 Project。HTTP 当前开放 read，其他 adapter 仍可能开放 mutation。`created_by_ref` 是审计属性，不是授权。

#### D. Notebook

`NotebookApplication` 只有一个全局 `MarkdownGitNotebook` repository，没有 actor、owner 或 project 参数。任意进入 Human route 的 credential 可：

- 列出整个 Vault 的 Markdown metadata；
- 按 ref 读取文档；
- capture 到共享 inbox。

路径穿越和 symlink 防护是健全的，但那是文件系统安全，不是用户权限隔离。

#### E. UI projection 不能当后端 ACL

Cockpit Panel 的 `space/overview/resource` 组装会按 principal 做若干过滤和 Founder-only 伪 404，这减少了正常 UI 的暴露面，但无法保护直接 REST、MCP Tool 或未来新入口。授权必须下沉到 Domain Application/Repository query。

### 8.3 需要进一步逐项验证的共享域

以下已有部分 actor policy，但对象多、入口多，重构前需要建立自动生成的 route × role × resource matrix：

- Team 的只读 roster、draft 和 founder decisions；
- Automation attempt、runner、project policy、Runtime Center 聚合；
- Hands agent inventory、Host link、Task Session；
- Infrastructure/Operations 的全局只读投影；
- Project adoption 的跨 Goal/Project/Intent 组合操作；
- Resources/Common docs 和旧 Contexture Tools。

本文不把“发现 actor 字段”等同于所有方法已安全，也不把“暂未发现漏洞”等同于证明完备。

---

## 9. 按 Founder / Partner 对照的全局流程

| 阶段 | Founder | Partner | 当前权限控制点 | 当前缺口 |
|---|---|---|---|---|
| 初始开户 | 私域 CLI bootstrap | Founder 私域 invite | Account adapter | 无产品化组织初始化/成员管理 |
| 激活 | bootstrap 已直接 active | Cockpit 邀请码 + 设置密码 | invite hash、TTL、状态 | 系统外发码，无 MFA/SSO |
| 登录 | 用户名密码 | 用户名密码 | scrypt、限流、Account Session | 与 Omnigent 分离 |
| 进入 Cockpit | 全局 Founder 投影 | 项目范围投影 | Panel + Domain actor | 部分 Domain 只在 Panel 过滤 |
| 项目授权 | 默认可见全部非 archived | Project members | session/credential 动态反查 | 无账号页授权矩阵；当前真实 members=0 |
| 接入机器 | 自助 Hand，可 architecture | 自助自己的 Hand | owner pin、kind、hash-only | 静态 onboarding 文案过时 |
| Project bind/adopt | 可管理 | 仅 member project | Binding gate | 组合流程需回归 |
| Work | 所有 Project | member Project | Work `_project` | Project 内 Task 不按用户隔离 |
| Memory | global + all Project | member Project | Memory policy | 与 Notebook 权限不一致 |
| Desk | 自己目录 | 自己目录 | principal physical root | 历史 `founder` 与 `carter` identity 并存 |
| Schedule/Team Ops/Assistant | 可用 | 后端拒绝 | Founder service gate | 正常 UI 是否应隐藏需产品裁决 |
| Workbench | Omnigent 独立登录/ACL | Omnigent 独立登录/ACL | Omnigent | 身份、登出、停用未联动 |
| 踢下线 | Founder 工具操作 | Session epoch 失效 | Account live verify | 无统一设备/Omnigent Session 收口 |
| 停用 | 最后 owner 保护 | Account + Hand 失效 | Account status | 业务运行与 Provider 不联动 |

---

## 10. 文档与实现漂移

`user-dimension-account-and-onboarding-spec-and-plan.md` 是 2026-08-04 的 draft，不是当前实现说明。它曾设计：

- `hermes-home/_platform` 账号表；
- `users/<user>/` 独立 Home；
- Phase 2 每用户独立 `kanban.db`；
- Work/Card/Run 严格个人 owner；
- “抢单靠不下发”实现个人执行隔离。

当前实现已经选择了不同的 Storage authority：

- Account 落 `storage/durable/git/platform`；
- 当前 Object DB 是 global `state/oc.db`；
- Kanboard 仍是一个共享 DB；
- Desk 做到了 per-principal；
- Work 做到 Project gate，没有 Task owner gate；
- `state/tenants/{principal}/oc.db` 已降为 legacy recovery。

因此旧 draft 不能作为“系统已经物理隔离”的证据。后续重构讨论应先明确保留或废弃哪些旧裁决，再更新/归档旧文档。

---

## 11. 当前安全判断

### 已成立

- 无明文密码、邀请码或 Hand token 持久化；
- Browser、Hand、Client、Host/Provider 凭据开始分型；
- Account 停用和 Session epoch 有实际校验；
- Principal 能贯穿 Panel → OC App → Domain；
- Desk、Audit、Work Project、Memory、Context 和多项 Founder-only 操作有真实后端闸门；
- 项目授权只有 Project `members` 一个声明来源，没有再复制到 Account 表。

### 未成立

- 不能声称 Partner 只能读写自己有权的全部 OC 数据；
- 不能声称当前 OC 已实现每用户物理数据隔离；
- 不能声称项目内任务/执行严格归个人；
- 不能用 Cockpit 页面隐藏证明 REST/MCP 安全；
- 不能声称 OC Account 停用会联动 Omnigent/Provider；
- 不能声称 Founder 已有完整产品化账号管理流程。

### 风险优先级

| 等级 | 现状 |
|---|---|
| P0 | Project/Goal 通用读写接口缺少 caller 授权；一旦启用真实 Partner 即构成跨项目读取/修改风险 |
| P0 | Notebook 全 Vault 对 Human route 无用户/项目闸门 |
| P1 | ProjectIntent 与组合入口授权不一致 |
| P1 | OC 停用/登出不联动 Omnigent human Session 和活动连接 |
| P1 | Founder 成员管理只在私域工具，权限变化难以全局观察和审计 |
| P2 | onboarding 静态文案与自助 Hand 流程漂移 |
| P2 | 历史 `principal://founder`、实际 `carter`、Kanboard `admin`、Omnigent user 多种 identity 命名并存 |

P0 表示在引入真实 Partner 前应先建立或验证后端拒绝；不代表当前单 Founder 实例已经发生数据泄露。

---

## 12. 下一轮重构讨论必须先回答的问题

本文不在这里给出方案，但重构前必须共同裁决：

1. 权限粒度终态是 Project collaboration，还是 Project 内仍需 Task/Run/Memory 的个人 owner 隔离？
2. Founder 是否天然可读所有个人数据，还是只能管理授权、需 break-glass 才读私有内容？
3. Goal/Area 是 Founder 全局战略对象，还是 Partner 可拥有/共享？
4. Notebook 是 Founder 私有 Vault、每用户 Vault、Project Knowledge，还是三者拆分？
5. Project `exposure=public/private` 对登录用户意味着什么，是否影响 membership gate？
6. Account authority 最终由 OC 自己持密码，还是迁到统一 IdP，OC 只持 profile/entitlement？
7. suspend、kick、删除账号分别要回收 Browser、Hand、Client、Omnigent、自动任务中的哪些能力？
8. 物理隔离的边界应落在 Desk、Notebook、Kanboard、Object DB 还是备份/加密层？
9. 是否保留 `owner/member` 两级，还是引入 organization/project roles；角色应如何避免重新散落到各 Domain？
10. 如何把 route × role × resource 的授权矩阵变成自动测试和发布 Gate，而不是继续依赖页面行为与人工审计？

这些问题裁决后，才能设计一套不会把旧混乱换成新混乱的重构方案。

---

## 13. 主要代码证据索引

| 主题 | 位置 |
|---|---|
| Cockpit 登录/邀请码 UI | `cockpit/web/src/components/Login.tsx` |
| Partner 静态接入路径 | `cockpit/web/src/components/OnboardingDomain.tsx`, `cockpit/web/src/onboarding.ts` |
| 自助 Hand | `cockpit/web/src/components/HandsPanel.tsx` |
| Panel Session/Cookie/principal | `cockpit/panel/src/server.ts`, `cockpit/panel/src/session.ts` |
| Account 用户、邀请、CLI | `oc_app/modules/account/adapters/users.py` |
| Account Session | `oc_app/modules/account/adapters/session_tokens.py` |
| Machine credentials | `oc_app/modules/account/adapters/credentials.py` |
| Account Human HTTP | `oc_app/http_api/account.py` |
| Human credential kind gate | `oc_app/platform/http/authentication.py`, `oc_app/http_api/application.py` |
| 通用 REST 路由 | `oc_app/http_api/routes.py`, `oc_app/http_api/routing.py` |
| Project/Goal 缺口 | `oc_app/modules/project/application/service.py`, `oc_app/modules/goal/application/service.py` |
| Work Project gate | `oc_app/modules/work/application/service.py` |
| Memory gate | `oc_app/modules/memory/application/service.py` |
| Desk per-principal | `oc_app/modules/workspace/application/service.py` |
| Notebook 单 Vault | `oc_app/modules/notebook/application/service.py`, `adapters/markdown_git.py` |
| ProjectIntent | `oc_app/modules/project_intent/application/service.py` |
| 物理布局 truth | `storage/core/layout.yaml` |
| Omnigent 当前边界 | `docs/briefs/omnigent-runtime-plane-detailed-design.md` |

---

## 14. 本次核验方式与边界

本次审计使用三类证据：

1. 静态追踪 Browser/Hand credential 经 HTTP authenticator、bound principal、Invocation Caller 到各 Domain Application 的完整调用链；
2. 只读检查当前 Storage catalog、脱敏后的 Account/Credential 记录、Object DB/Kanboard table count 和 OS 文件模式；
3. 在本 worktree 独立 `.venv` 中执行现有回归脚本。

已通过的相关回归：

- `check_account_domain.py`
- `check_account_http_session.py`
- `check_account_credentials.py`
- `check_request_principal.py`
- `check_work.py`
- `check_memory_use_cases.py`
- `check_project_workspace.py`
- `check_automation_control.py`
- `check_runtime_center.py`
- `check_notebook_domain.py`

这些测试证明 Account、principal propagation 和已声明闸门的当前行为；它们**没有**提供 Project/Goal/Notebook 的 Partner 越权负例。后者的风险结论来自最终执行服务缺少 actor 参数、通用 Human route 只做 credential-kind admission、以及对应 list/write 方法不读取 bound principal 的组合证据。重构时应把这些负例补成发布 Gate。
