# OC 三人协作账号与使用体验终态设计

> 状态：Proposed v2，已纳入“成员与权限”前端和可配置能力授权
>
> 日期：2026-09-01
>
> 目标周期：未来 2 个月
>
> 规模假设：1 位 Founder + 2 位 Partner，单组织、彼此信任、共同使用全部 OC 业务数据
>
> 代码基线：`master@3d1dac89`
>
> 承接文档：`oc-account-permission-e2e-current-state-audit.md`、`cockpit-omnigent-seamless-auth-terminal-design.md`

---

## 0. 最终裁决

未来两个月不建设企业级 RBAC、Project ACL、Task owner 隔离或每用户数据库。终态采用：

> **单组织、三名实名成员、业务数据默认共享、账号与设备独立、安全管理权归 Founder。**

具体含义：

1. Founder 和两位 Partner 都有自己的账号，所有操作按真实个人归因；禁止共享 Founder 账号、共享密码或共享 Hand token。
2. 三名 active 成员默认可读写全部 OC 业务数据，包括 Goal、Area、Project、ProjectIntent、Task、Memory、Notebook、Team 业务投影和共享运行记录。
3. Founder 与 Partner 默认使用同一个“完整协作者”能力集。唯一不可配置的差异是 Founder 拥有 `account.manage`，可以管理成员、权限和身份安全；其他能力不再由 `founder` 身份隐式决定。
4. 每个人只能查看和管理自己的浏览器 Session、Hand、Client 和个人设置；Founder 可以撤销别人的凭据，但永远看不到其 token 明文。
5. OC-bound 的 Omnigent Session 默认团队可见；个人临时创建且没有 OC binding 的 Session 保持 Omnigent owner-only，除非主动共享。
6. Desk 保持现有 per-principal 私人草稿空间，不为“两个月共享模式”拆掉已经正确的物理隔离；需要团队共享的内容进入 Project/Memory/Notebook。
7. 所有“共享”是明确的产品策略，不再由缺少鉴权偶然产生。直接 REST、MCP、Cockpit 必须得到同样结果。
8. 未来数据隔离只保留清晰 seam 和 TODO，不在本期实现。
9. Cockpit 提供“成员与权限”页面，以用户能理解的能力分组勾选 Assistant、Schedule、Automation、Runtime 等权限；两位 Partner 初始全部勾选。

这不是降低安全标准。它把安全边界从“谁能看哪一行数据”收缩成当前真正需要的三件事：

- 只有三名 active 成员能进入；
- 每个动作可归因、可撤销；
- 账号和权限管理只有 Founder 能做；其他能力按显式 entitlement 执行，默认三人相同。

---

## 1. 产品目标与反目标

### 1.1 目标

- Founder 不需要 SSH 或运行私域 CLI 才能邀请、停用成员。
- Partner 从收到邀请到完成首次有效工作，只有一条连续路径。
- 三个人登录一次即可使用 Cockpit 和 Omnigent，不出现第二套用户名/密码。
- 新项目、新 Goal、新 Notebook 内容默认对三个人可见，不需要逐项目授权。
- 每个人自助接入和撤销自己的 Claude Code/Codex/Hermes 设备。
- Founder 能在一个页面看清“谁、什么状态、有哪些设备、最后活跃、是否已回收”。
- Founder 能在同一页面查看和修改每个人的能力权限；Partner 默认与 Founder 相同，不再遇到无理由的 founder-only 拒绝。
- suspend/offboard 是一个完整动作，不留下旧浏览器 Session、Hand 或 Omnigent 控制连接。
- 所有入口实施同一权限规则；不再出现“页面看不到，但直接 API 可以改”的隐式差异。

### 1.2 本期明确不做

- Project membership 与 Project role；
- Task、Memory、Notebook 的个人 owner ACL；
- 每用户 Object DB、Kanboard DB 或 Notebook Vault；
- 跨组织、多租户、客户账号；
- 数据权限编辑器、Project ACL 和通用 policy DSL；
- 复杂审批流、数据水印、DLP；
- hard delete Account；
- 把 Desk 变成共享网盘；
- 重写 Omnigent Workbench。

---

## 2. “所有人访问所有数据”的准确边界

为了避免“所有数据”误包含密码和密钥，本期定义如下。

### 2.1 三名 active 成员共同访问

| 数据/动作 | Founder | Partner | 说明 |
|---|---:|---:|---|
| Goal / Area / Focus | 读写 | 读写 | 共同战略与执行视图 |
| Project / Components / ProjectIntent | 读写 | 读写 | 不再逐 Project 配 members |
| Work / Task / Comment / Context | 读写 | 读写 | 项目内共享协作，不做个人 Task ACL |
| Project Memory | 读写 | 读写 | 团队知识 |
| Global Memory | 读写 | 读写 | 本期把它定义为组织级，不再 Founder-only |
| Notebook Vault | 读写 | 读写 | 本期是团队 Notebook |
| Team roster 与业务投影 | 读 | 读 | 组织共同事实 |
| Infra/Operations 状态 | 读 | 读 | 三人均可观察系统状态 |
| Audit/Activity | 团队业务审计可读 | 团队业务审计可读 | 敏感安全日志另行限制 |
| OC-bound Omnigent Session | 使用 | 使用 | 默认共享团队现场 |

### 2.2 仍然不共享

| 数据/动作 | 原因 | 规则 |
|---|---|---|
| 密码 hash、MFA secret、IdP token | 认证秘密 | 任何 UI/API 都不可返回 |
| Hand/Client/Host token 明文 | 机器秘密 | 只在本人签发时显示一次 |
| Provider API key、Claude/Codex 登录态 | Provider 秘密 | OC 不搬运、不展示 |
| Break-glass admin credential | 紧急安全能力 | 独立保管和审计 |
| 个人 Cockpit preference | 个人体验 | 本人读写 |
| Desk | 私人草稿空间 | 继续 `desks/{principal}` |
| 未绑定 OC 的个人 Omnigent ad-hoc Session | 个人临时现场 | 默认 owner-only，可主动共享 |
| 账号与安全管理日志 | 可造成攻击面暴露 | Founder-only |

### 2.3 动作权限与数据可见性分开

业务数据访问本期不进入权限系统：三名 active 成员始终相同。权限页面只管理“能不能使用某类能力”。

两位 Partner 的默认状态是除 `account.manage` 外全部允许，包括 Assistant、Schedule、Team Ops、Automation、Runtime、Architecture。Founder 可按人关闭其中某项，而不是修改他能看到哪些数据。

唯一固定差异：

- 邀请、停用、恢复成员；
- 修改他人的能力授权；
- 管理 IdP、登录策略和 break-glass；
- 撤销他人的账号 Session/设备凭据。

这些都归 `account.manage`，只允许 Founder，页面显示但锁定，不能勾给 Partner。对外发布、花钱和生产破坏继续经过 safety gate；它与账号角色、能力勾选正交。

---

## 3. 角色与能力模型

角色只回答“能否管理账号”，能力 entitlement 回答“能否使用某个系统能力”。二者不能再混成一个 `founder` 布尔值。

### 3.1 两个账号角色

| 角色 | 固定能力 | 业务数据 | 默认能力 Profile |
|---|---|---|---|
| Founder / owner | `account.manage`，最后 owner 保护 | 全部共享 | `full-collaborator` |
| Partner / member | 无账号管理权 | 全部共享 | `full-collaborator` |

`full-collaborator` 让三人拥有完全相同的日常使用能力。Founder 的区别只剩 `account.manage`。

### 3.2 稳定的能力目录

权限页面不展示内部 Role、Tool、HTTP route 或 scope，而展示八个稳定产品能力：

| Permission id | 页面名称 | 覆盖的当前能力 | 默认 Partner |
|---|---|---|---:|
| `assistant.use` | 助理 | 提问、会话、run、approve/clarify/stop | 开 |
| `schedule.manage` | 定时任务 | 查看、创建、修改、暂停、恢复、立即运行 | 开 |
| `automation.manage` | 自动执行 | Runner、Project automation policy、takeover/return | 开 |
| `runtime.workbench` | 执行台 | Omnigent Workbench、OC-bound Session、terminal/files/control | 开 |
| `runtime.infrastructure` | 执行基础设施 | Host link、Project workspace、Runner placement | 开 |
| `team.govern` | 团队治理 | draft、decision、Team 配置变更 | 开 |
| `team.optimize` | 团队优化 | Team Ops、taskset、Skill evolution、routine | 开 |
| `architecture.use` | 架构能力 | Architecture surface/credential、架构查询与操作 | 开 |

另有一个不可委派权限：

| Permission id | 页面名称 | Founder | Partner |
|---|---|---:|---:|
| `account.manage` | 账号与权限管理 | 锁定开启 | 锁定关闭 |

普通业务数据读写、自助管理自己的设备、读取系统健康状态不是可关闭的 checkbox；它们是 active member 的基础能力。以后若确有真实需求，再新增稳定 permission id，不能把每个方法做成一项权限。

`account.manage` 必须由 `role=owner` 推导，不能写进 `permission_overrides`，防止 Partner 通过 catalog、旧 Session 或存储篡改把自己提升为账号管理员。

### 3.3 Profile 与覆盖

Account 保存一个 Profile 和少量显式覆盖：

```text
permission_profile = full-collaborator
permission_overrides = {"schedule.manage": false}
permission_revision = 3
```

页面显示最终生效值，并标注“完整协作者默认”或“自定义覆盖”。新增产品能力时，catalog 必须明确它是否属于 `full-collaborator`；不能因为开发者忘写判断而自动开放。

不要增加 `admin/editor/viewer/project-owner`，也不要让用户创建角色。三人团队用一个默认 Profile + 按人覆盖，已经能满足“默认相同、必要时细调”。

---

## 4. 统一身份模型

### 4.1 终态

使用一个标准 OIDC IdP 负责登录、密码/MFA 和身份恢复；Cockpit 与 Omnigent 是两个 Client。OC Account 保留：

```text
id                 OC 内部稳定 id，例如 carter
identity_sub       IdP immutable subject，唯一且不可变
display_name       展示名
role               owner/member
status             invited/active/suspended
session_epoch      OC 紧急撤销版本
permission_profile full-collaborator
permission_overrides 按 permission id 的少量覆盖
permission_revision 权限变更 CAS 与失效版本
created_at
activated_at
last_login_at
```

不再让 OC 自己长期承担密码、找回密码和 MFA 产品能力。现有 scrypt 密码只作为迁移期兼容入口，三个人全部绑定 OIDC 后关闭。

### 4.2 为什么两个月规模也值得统一身份

用户只有三人，但系统已有 Cockpit 和 Omnigent 两个登录面。继续维护两套本地账号会立即产生：

- 两次登录和 iframe 登录循环；
- 停用时漏掉另一边 Session；
- 用户名映射漂移；
- 两套密码恢复和 MFA；
- Founder 误用 Omnigent admin 作为日常账号。

统一 OIDC 是减少流程，不是为未来企业化提前过度建设。

### 4.3 迁移现有 Founder

1. Founder 以当前密码登录 Cockpit；
2. 进入“账号与安全 → 绑定统一登录”；
3. 完成 IdP 登录/MFA；
4. Cockpit 用一次性 server-side state 将 IdP `sub` 原子绑定到 `carter`；
5. 显示绑定成功和 recovery/break-glass 状态；
6. 两位 Partner 激活完成后，关闭本地密码登录；
7. 本地 password record 进入不可用迁移状态，之后安全删除，不并行保留长期后门。

绑定必须要求当前 Founder Session 最近重新认证，不能只凭已打开的旧页面完成。

---

## 5. Founder 全流程

### 5.1 组织初始化

第一个 Founder 的部署 bootstrap 仍可保留为一次性运维动作，但完成后 Cockpit 必须出现一个明确的 Setup Checklist：

1. 绑定统一登录并开启 MFA；
2. 检查组织名称和公网 origin；
3. 检查 Omnigent 无感登录；
4. 邀请 Partner；
5. 接入 Founder 自己的第一台 Hand；
6. 完成一次 suspend/revoke 演练。

Checklist 完成后不再占据首页，只在“系统与设置”保留状态。

### 5.2 邀请 Partner

Cockpit 新增“成员”页。Founder 输入：

- 展示名；
- 登录标识/email；
- 内部 id（默认自动生成，可在激活前修改）；
- 角色固定为 Partner；
- 权限 Profile 默认为“完整协作者（除账号管理外与 Founder 相同）”。

系统原子创建 Account invitation，并返回：

- 一次性邀请链接；
- 过期时间；
- “复制邀请”按钮；
- pending 状态。

邀请链接建议使用 `/activate#code=<one-time-code>`：fragment 不发送到服务器日志和 Referer；前端读取后立即用 `history.replaceState` 清除，再 POST 到激活接口。链接只能用一次，默认 72 小时过期；重发即作废旧链接。

若 IdP 支持原生 invitation，Cockpit invitation 与 IdP invitation 必须由一个 workflow 关联，不能出现 IdP 用户创建成功但 OC Account 仍 pending 的半状态。失败时可安全重试。

### 5.3 成员与权限管理

Cockpit 新增一级“成员与权限”页面。只有 Founder 可进入；Partner 在“我的账号与安全”中只能查看自己的生效权限。

页面上半部分只展示三行成员，信息必须一眼可判断：

| 字段 | 内容 |
|---|---|
| 人 | display name、id、role |
| 状态 | invited/active/suspended、邀请是否过期 |
| 活跃 | 最近登录、最近 Hand 活跃 |
| 设备 | active Hand/Client 数量，不展示 token |
| 登录 | OIDC 是否绑定、MFA 状态 |
| 操作 | 重发邀请、踢下线、停用、恢复、撤销设备 |

页面下半部分是权限矩阵：行是 §3.2 的八个产品能力，列是三名用户。Founder 可勾选/取消每个人的能力；`account.manage` 单独一行，Founder 列锁定开启、Partner 列锁定关闭。

桌面端最小线框：

```text
成员与权限                                      [邀请 Partner]
3 名成员 · 数据访问：团队全部共享

成员          carter / Founder    Partner A          Partner B
状态          Active              Active             Invited
登录安全      MFA 已开启           MFA 已开启          待激活
设备          2 台                 1 台                —

能力权限
账号与权限     🔒 开                🔒 关               🔒 关
助理           ☑                   ☑                  ☑
定时任务       ☑                   ☑                  ☑
自动执行       ☑                   ☑                  ☑
执行台         ☑                   ☑                  ☑
执行基础设施   ☑                   ☑                  ☑
团队治理       ☑                   ☑                  ☑
团队优化       ☑                   ☑                  ☑
架构能力       ☑                   ☑                  ☑

Partner A：完整协作者 · 无自定义          [恢复默认] [保存 2 项修改]
```

桌面端适合三列矩阵；手机端点击成员进入单人权限清单。交互规则：

- 新 Partner 默认选择“完整协作者”，八项全部开启；
- 支持“一键恢复完整协作者”；
- 修改先进入本地 draft，页面底部显示变更摘要，再一次保存；不采用安全配置 auto-save；
- 保存请求携带 `expected_permission_revision`，冲突时刷新比较，不静默覆盖；
- 移除正在使用的能力时明确提示影响，例如关闭 Assistant 会终止新的提问并使旧 Assistant control 请求失效；
- 保存后只递增 permission revision 并发布权限失效事件，在最长 60 秒内作用于 Browser、Hand、REST、MCP；不把正常权限调整变成强制整站登出；
- 每次变更记录 `who changed whose permissions, before, after, at`；
- 权限开启但 Provider 未配置时显示“已授权 · 服务未配置”，不能错误显示成“无权限”。

不要做复杂筛选、批量角色编辑、权限树或每个 Tool 的 checkbox。

### 5.4 停用 Partner

Founder 点击“停用”时先显示明确影响：

```text
将立即禁止新登录，并在 60 秒内终止：
- Cockpit Browser Session
- OC Hand / Client access
- Omnigent Browser Session 与活动控制连接

不会删除：
- 已创建的 Goal/Project/Task/Memory/Notebook
- 评论、审计和历史 Session
- 个人 Desk（只冻结）
```

确认后执行一个有 receipt 的 account suspension workflow。部分下游失败时成员状态仍先变为 suspended，系统 fail closed，并把未完成的回收项显示为红色待重试，不能因为 Omnigent 暂不可达而继续允许 OC 登录。

### 5.5 恢复

恢复只恢复 Account 登录资格，不自动恢复已经撤销的长期 Hand、Client 或 Omnigent device credential。Partner 重新登录后自行签发新设备凭据，避免旧机器悄然复活。

本期不提供删除账号。离开的人永久 suspended，历史归因保持稳定。

---

## 6. Partner 全流程

### 6.1 激活

Partner 点击邀请链接：

```text
邀请校验
  -> 显示组织名、邀请人和将获得的 Partner 权限
  -> 进入统一 IdP 注册/登录并设置 MFA
  -> callback 校验 state/nonce/sub
  -> 原子 claim OC invitation
  -> Account: invited -> active
  -> 自动建立 Cockpit Session
  -> 进入首次使用 Checklist
```

用户不再手工输入 OC 邀请码、用户名和另一套密码。失败页面只给可行动结果：链接过期、已使用、账号已停用或服务暂不可达。

### 6.2 首次使用 Checklist

Partner 首次进入只做三件事：

1. 确认姓名和头像/时区；
2. 接入自己的第一台 Claude Code/Codex/Hermes；
3. 打开一个现有 Project，并完成一项真实动作。

不要求 Partner 理解 tailnet、gateway、token、Project membership、Omnigent origin 或 Runtime Role。

### 6.3 设备接入

重做当前“接入”页的顺序：

1. 点击“连接一台设备”；
2. 输入易识别的设备名，engine 默认自动检测，也允许选择；
3. 生成一次性 install command；
4. 用户复制执行；
5. 页面等待 heartbeat，成功后自动显示“已连接”；
6. 若 2 分钟未连接，给出检查命令和重新签发，不暴露内部 admission 术语。

每台机器一把凭据，显示：设备名、engine、签发时间、最近活跃、状态、撤销。撤销确认中明确“旧 token 不可恢复，最多 60 秒失效”。

当前 onboarding Step 0“向 Founder 索取准入 token”删除。Founder 不再参与 Partner 的设备日常接入。

### 6.4 第一次进入业务

Partner 激活后自动看到所有现有业务数据，不出现空白页和“尚未分配项目”。首页提供：

- 当前主线/Focus；
- 最近活跃 Project；
- 可领取或正在进行的 Task；
- “打开执行台”；
- 接入状态异常。

新建 Project 时不再询问成员；所有 active Account 自动具备团队访问。`members` 字段本期不作为授权 truth，可保留为空或仅作为未来迁移数据，但 UI 不暴露它。

Partner 初始使用 `full-collaborator`，因此 Assistant、Schedule、Team Ops、Automation、Runtime 和 Architecture 都不应再提示“需要 founder 身份”。只有 Founder 后续在“成员与权限”中明确关闭某项后，对应入口才显示权限不足。

### 6.5 Omnigent

Partner 点击执行台：

- Cockpit 自动完成 Omnigent OIDC 顶层 handoff；
- 不显示第二套登录页；
- OC-bound Session 默认对三名 active 成员可见和可进入；
- deep link 在登录恢复后保持；
- “独立打开”只作为窗口布局 fallback，不是登录步骤。

未绑定 OC 的个人 ad-hoc Session 不自动进入团队目录，避免临时 shell、个人实验和可能含 Provider secret 的现场意外共享。

---

## 7. 日常账号与安全体验

### 7.1 “我的账号与安全”

每个成员都有一个简单页面：

- display name、id、role、status；
- 统一登录/MFA 状态；
- 最近登录；
- 我的设备；
- 撤销某台设备；
- “退出当前浏览器”；
- “退出所有浏览器”；
- 安全事件：登录、设备签发/撤销、账号状态变化。
- 我的生效能力：只读展示八项 permission 及来源（完整协作者默认/Founder 自定义）。

Founder 不能代替 Partner 查看 token 或 Provider 登录态。

### 7.2 Session 策略

- Cockpit 和 Omnigent 分别保存 host-only、Secure、HttpOnly Cookie；
- 用户只体验一次 OIDC 登录；
- 默认 idle 12 小时，绝对期限按 IdP 策略；
- “退出所有浏览器”递增 OC `session_epoch` 并触发 IdP/Omnigent logout；
- permission change 刷新 live effective permissions；只终止被撤销能力的活动控制连接，不注销其他 Cockpit 能力；
- suspend/role change 在最长 60 秒内影响 HTTP 和 WebSocket；
- 生产环境禁止 `OC_LOGIN_BYPASS`；启动时发现 bypass 配置直接 fail startup 或高危报警。

### 7.3 安全动作分级

| 级别 | 例子 | 体验 |
|---|---|---|
| 普通协作 | 改 Task、写 Memory、建 Project | 直接执行，记录 actor |
| 可恢复破坏 | archive、批量 move、覆盖文档 | 明确确认，可恢复/有 revision |
| 能力控制 | Assistant、Schedule、Runner policy、Team Ops | 对应 entitlement；默认三人全部开启 |
| 账号管理 | 邀请、停用、修改权限 | `account.manage`，Founder-only，再认证或确认 |
| 外部/花钱/生产破坏 | 发布、付费调用、删生产资源 | 继续走 safety gate，不因 Partner 共享数据而放开 |
| Break-glass | 恢复 IdP/Omnigent admin | 独立凭据、强 MFA、告警和审计 |

---

## 8. 后端正确性：把“共享”实现成统一 policy

### 8.1 访问模式成为显式平台事实

增加一个部署级、可审计但本期不可由普通 UI 随意切换的策略：

```yaml
account_access_model: shared-team-v1
```

`shared-team-v1` 只有三条规则：

```text
active member -> all team business data
permission    -> non-data capability use
account.manage -> organization/identity/permission administration
self          -> own credentials, preferences and Desk
```

不要通过“把两个 Partner 自动写进每个 Project.members”模拟共享模式。那会保留一份没有产品意义、还可能漂移的 ACL。Account verifier 在 shared mode 直接给 active member 全部非 archived Project scope；Domain Application 再按统一 AccessPolicy 判断。

### 8.2 最终执行点仍要有闸门

即使 active member 可访问全部数据，也必须补齐当前 Project/Goal/ProjectIntent/Notebook 的 actor 接入：

- unauthenticated：拒绝；
- suspended：认证阶段拒绝；
- bootstrap/client credential：不得进入 Human business route；
- active Account Session/Hand：shared-team policy 允许；
- Assistant/Schedule/Automation/Runtime/Team/Architecture：要求对应 permission；
- organization/identity/permission mutation：要求 `account.manage`；
- 所有路径记录 actor。

这样当前“缺少检查”会变成“检查后明确允许”，未来切换 `project-scoped-v2` 才有统一改造点。

### 8.3 一个 AccessDecision seam

不建立通用 DSL，只提供少数稳定方法：

```text
require_team_member(actor)
require_permission(actor, permission_id)
require_account_manager(actor)
require_self_or_account_manager(actor, owner)
can_access_project(actor, slug)
can_access_team_data(actor, resource)
```

`can_access_project` 在本期对所有 active member 返回 true；未来数据隔离只替换这里和 repository query，不重写每个 Controller。

### 8.4 REST、MCP、Cockpit 同表测试

建立最小角色和能力矩阵。Founder/Partner 的数据列完全相同，差异只来自显式 permission：

| Principal | 业务读写 | 已勾选能力 | 未勾选能力 | Account admin | 自己 credential | 别人 credential | Desk |
|---|---:|---:|---:|---:|---:|---:|---:|
| Founder | allow | allow | deny | allow | allow | revoke-only | self |
| Partner A | allow | allow | deny | deny | allow | deny | self |
| Partner B | allow | allow | deny | deny | allow | deny | self |
| suspended | deny | deny | deny | deny | deny | deny | deny |
| bootstrap/client | deny | narrow protocol only | deny | deny | narrow protocol only | deny | deny |
| anonymous | deny | deny | deny | deny | deny | deny | deny |

同一矩阵分别打 Browser Panel、direct REST、Runtime MCP。任何入口差异都阻止发布。

### 8.5 Permission catalog 是后端 truth

后端提供版本化 catalog：

```json
{
  "version": 1,
  "permissions": [
    {
      "id": "assistant.use",
      "label": "助理",
      "description": "提问并控制助理运行",
      "default_profiles": ["full-collaborator"],
      "risk": "standard"
    }
  ]
}
```

Cockpit 从 catalog 渲染页面，不在前端维护第二份 permission 列表。route/Tool 到 permission 的映射在后端声明并由测试检查：

- 每个非数据敏感操作恰好映射一个 permission；
- `founder-only` 只允许残留在 `account.manage`/break-glass 路径；
- 新增能力若未声明 permission，编译或发布 Gate 失败；
- Account Session 和 Hand 都从 live Account 解析最终 permissions，不信任签发时的长期快照。

Contexture Principal claims、Invocation Caller 和各 Domain Actor 增加 `permissions: frozenset[str]`。`founder` 仅继续服务 `account.manage`/迁移兼容，Assistant 等 Domain 不再读取它。权限变更通过 `permission_revision` 使 Panel/OC App cache 失效；不靠重新登录才能生效。

`/v1/account/self` 和 Cockpit `/api/me` 返回 `effective_permissions` 与 `permission_revision`，前端据此启用入口。后端拒绝使用稳定错误：

```json
{
  "error": "permission_required",
  "permission": "assistant.use"
}
```

页面将其翻译为“助理能力未授权，请联系 Founder”，不再显示“需要 founder 身份”。UI 状态只改善体验；直接 REST/MCP 仍必须由 Domain policy 拒绝。

---

## 9. 需要在现有实现上修改什么

### 9.1 Account 后端

新增/调整：

- `identity_sub` 唯一映射和迁移状态；
- invitation workflow 与 OIDC callback；
- founder-only Human HTTP：list/invite/resend/suspend/resume/revoke sessions/revoke credentials；
- versioned permission catalog、Profile、override、effective permission projection；
- founder-only Human HTTP：读取/更新成员权限，使用 revision CAS；
- Account verifier -> Contexture Principal -> Invocation Caller 的 live `permissions` 传播；
- Account lifecycle receipt；
- shared-team access policy；
- suspend coordinator：OC epoch、credential invalidation、Omnigent logout/disconnect；
- Account 删除继续不开放。

复用：

- 现有 user id/role/status；
- invite hash 和一次性明文原则；
- `session_epoch`；
- live Account status/permission revision 验证；
- last active owner 保护；
- credential owner/kind/hash ledger；

### 9.2 Domain authorization

必须补 actor/policy seam：

- Project list/get/upsert/transition/components；
- Goal/Area/Focus list/get/write；
- ProjectIntent read/write；
- Notebook list/read/search/capture；
- Global Memory 从 Founder-only 调整为 shared-team member；
- Audit 增加团队业务视图，同时保留 security audit Founder-only。

Work 和 Project Context 的数据 gate 在 shared-team 下统一允许 active member。当前直接写死 `founder` 的能力必须改成 permission：

| 当前 gate | 目标 permission |
|---|---|
| Resident Assistant `require_founder` | `assistant.use` |
| Schedule `require_founder` | `schedule.manage` |
| Automation Runner/Policy `_founder` | `automation.manage` |
| Project Workspace mutation / Host placement | `runtime.infrastructure` |
| Runtime Workbench / OC-bound Session control | `runtime.workbench` |
| Team draft/decision founder gate | `team.govern` |
| Team Ops `_require_founder` | `team.optimize` |
| Architecture credential/surface owner gate | `architecture.use` |
| Account list/invite/status/session/permission | `account.manage`，不可委派 |

不能只把 Cockpit 的“需要 Founder”文案隐藏；Domain Application 和 direct REST/MCP 必须一起替换。Assistant run 的 owner 检查可保留，用于避免一个人误控制另一个人的未共享临时 run，但 Founder 与 Partner 都受同一规则。Schedule 的现有 founder + owner 限制在 shared-team 下改为 entitlement + 团队共享，不再因创建人不同而拒绝。

### 9.3 Cockpit Panel/Web

新增：

- OIDC login/callback/logout；
- Founder“成员”页；
- Founder“成员与权限”矩阵、完整协作者 Profile 和自定义覆盖；
- Partner 自己权限的只读视图；
- “我的账号与安全”；
- invitation activation 页面；
- 首次 Setup/Onboarding Checklist；
- 设备等待连接状态；
- suspend 影响预览与 partial-revocation 状态；
- Omnigent 自动 handoff/deep-link restore。

删除/退役：

- 用户名/密码作为长期主登录；
- 手工切换“我有一个邀请码”并粘贴 code；
- onboarding 中向 Founder 要 token；
- Omnigent “先独立打开完成登录”提示；
- Partner 项目为空时的“待分配”语义；
- UI 用 role 隐藏业务数据的分支；
- Assistant/Schedule/Team Ops 等页面里硬编码的 founder-only 分支和错误文案。

### 9.4 Omnigent

- 共享 OIDC；
- `identity_sub` 显式映射；
- Founder admin entitlement、Partner normal user；
- OC-bound Session 创建时赋团队 ACL；
- ad-hoc Session owner-only；
- suspend/logout back-channel 或 epoch；
- 活动 WebSocket/control connection 在 60 秒内断开；
- Host/Runner device grant 与 Human Session 保持分离。

### 9.5 Storage

本期没有业务数据搬迁。只增加小型平台状态：

- Account identity mapping；
- access model version；
- invitation/OIDC transaction；
- lifecycle receipt / revocation status。

继续使用 global Object DB、共享 Kanboard、共享 Project tree 和 Notebook Vault。未来隔离迁移不得改变现有 semantic ref。

---

## 10. 两个月实施顺序

### Phase 0：共享模式正确化（第 1–2 周）

目标：先让三人模型在所有入口上安全、诚实。

- 固定 `shared-team-v1`；
- Account Session/Hand 为 active member 提供全部团队 Project scope；
- 落 permission catalog、`full-collaborator` 和 live effective permissions；
- 把 Assistant、Schedule、Automation、Runtime、Team Ops、Architecture 的 founder gate 替换为 permission；
- Project/Goal/ProjectIntent/Notebook 补最终执行点 policy；
- Global Memory 改团队共享；
- 建立 role × permission × route × resource 回归矩阵；
- 生产关闭 login bypass；
- 修正 onboarding 静态文案。

Gate：Partner A/B 可从 Cockpit、REST、MCP 访问同一业务数据，并可正常使用 Assistant 等全部默认能力；suspended/anonymous/client 均失败。

### Phase 1：Founder 成员与权限管理（第 2–3 周）

- members Human HTTP；
- permission catalog/profile/override Human HTTP；
- Cockpit“成员与权限”矩阵；
- 完整协作者默认、按人覆盖、revision CAS 和审计；
- invite/resend/expire；
- suspend/resume/logout-all/revoke devices；
- 状态和 lifecycle receipt；
- 无 hard delete。

Gate：Founder 无需 CLI 完成第二位 Partner 的完整生命周期，并能关闭/恢复某项能力；变更同时作用于 Cockpit、REST 和 MCP。

### Phase 2：Partner Onboarding 与设备（第 3–5 周）

- invitation link；
- 激活 Checklist；
- 自助设备接入与 heartbeat 成功态；
- “我的账号与安全”；
- 全数据默认可见的首页；
- 删除 gateway/tailnet/token 内部术语。

Gate：一个不了解仓库和网络拓扑的人能在 10 分钟内完成首次有效工作。

### Phase 3：统一 OIDC 与 Omnigent（第 4–7 周）

- Founder identity migration；
- Partner invitation 与 IdP claim；
- Cockpit/Omnigent 两个 OIDC Client；
- 自动顶层 handoff；
- single logout；
- suspend/back-channel/WS disconnect；
- 三人迁移后关闭本地密码主登录。

Gate：登录一次进入 Workbench；停用后 60 秒内两边全部失效。

### Phase 4：演练与收口（第 8 周）

- Founder/Partner A/Partner B 的真实 E2E；
- 邀请过期、重发、重复 callback、IdP/Omnigent 不可达；
- suspend partial failure 与重试；
- token/URL/browser storage 泄漏检查；
- 手机和桌面 deep link；
- break-glass 恢复演练；
- 归档旧账号/隔离 draft，更新 live docs。

---

## 11. 改动量判断

在明确延期数据隔离后，整体属于**中到偏大，但边界清晰**的产品工程：

| 工作包 | 量级 | 主要风险 |
|---|---|---|
| shared-team policy + Domain 补闸门 | M | 入口多，必须矩阵测试 |
| Founder 成员与权限 UI/API | M | catalog 映射、revision、lifecycle partial failure |
| founder gate -> permission | M | 当前多个 Domain 和 Panel 分支必须同时迁移 |
| Partner activation/onboarding | M | 邀请与 IdP 原子性 |
| 设备接入体验 | S–M | heartbeat 与一次性 token |
| Cockpit OIDC | M | migration、callback、安全配置 |
| Omnigent SSO/revocation | M | upstream human Session/WS 撤销能力 |
| 数据隔离 | 本期 0，记录 TODO | 未来单独立项 |

没有 Project ACL UI、每用户 DB 和复杂角色后，八周内可以完成一个正确且体验完整的三人系统。最大不确定性不是 OC 数据，而是 Omnigent human Session 的即时撤销 seam；必须在 Phase 3 前半段尽早验证，不能留到最后。

---

## 12. 未来数据隔离 TODO seam

本期只记录，不实施：

```text
TODO access model: project-scoped-v2
TODO resource ownership: task/run/memory/notebook ownership semantics
TODO repository filters: principal/project predicates
TODO physical isolation: notebook/kanboard/object-db custody decision
TODO migration: shared-team data -> explicit owner/share without changing refs
TODO founder visibility: normal admin vs audited break-glass
```

为防止未来重构困难，本期必须保证：

- actor attribution 不缺失；
- semantic ref 稳定；
- AccessDecision 集中；
- repository 接口能接受未来 filter；
- shared-team 是版本化策略，不是散落的 `if True`；
- 所有共享数据都有来源、创建者和 revision/audit。

---

## 13. 终态验收

### Founder

1. 只通过 Cockpit 邀请两位 Partner，不使用 SSH/CLI。
2. 在“成员与权限”一眼看清两人邀请、登录、MFA、设备、账号状态和八项生效能力。
3. 新 Partner 默认是完整协作者，除账号管理外所有 checkbox 与 Founder 相同。
4. 能取消某人的 `schedule.manage` 并看到变更摘要；保存后 Cockpit、REST、MCP 都拒绝 Schedule，但业务数据仍全部可见。
5. 能停用一人，并看到 OC/Hand/Omnigent 回收全部完成或明确失败项。
6. 恢复账号不会复活旧设备 token。
7. `account.manage` 不能勾给 Partner，最后一个 Founder 不能被误停用。

### Partner

1. 点击邀请链接，完成一次统一身份注册/MFA，直接进入 Cockpit。
2. 不选择 Project 权限，立即看到团队全部业务数据。
3. 10 分钟内自助接入一台 Hand 并完成一次真实工作。
4. 点击 Workbench 不再登录第二次。
5. 可以撤销自己的设备和退出全部浏览器。
6. 默认可以使用 Assistant、Schedule、Team Ops、Automation、Runtime 和 Architecture，不出现“需要 founder 身份”。
7. 能在自己的账号页看清有效权限；某项被关闭时得到“该能力未授权”，而不是错误的身份提示。

### 权限与安全

1. Founder/Partner 业务数据读写一致；默认能力一致；账号与权限管理只有 Founder 成功。
2. 每个能力的 Cockpit、REST、MCP 允许/拒绝矩阵完全一致。
3. anonymous、suspended、bootstrap/client credential 不能访问 Human business route。
4. 密码、token、Provider credential 不出现在 URL、日志、浏览器可读存储和 prompt。
5. suspend/logout-all 在 60 秒内终止 Cockpit、Hand 和 Omnigent 活动权限。
6. 每个业务写入和高风险动作都有真实 principal attribution。
7. OC-bound Session 团队可用，个人 ad-hoc Omnigent Session 默认不泄露。

### 体验

1. 系统只出现一个登录品牌和一条 onboarding 路径。
2. 页面不出现 gateway、tailnet、admission、session_epoch、OIDC Client 等内部术语。
3. 正常流程不要求 Founder 传 token、Partner 粘贴 token 或用户先独立打开 Omnigent。
4. 邀请过期、设备未连接、Omnigent 不可达和停用 partial failure 都有明确下一步。

---

## 14. 最终产品形态

用户最终看到的不是“账号系统”，而是四个简单入口：

```text
第一次来：邀请链接 -> 统一登录 -> 接设备 -> 开始工作

日常使用：统一登录 -> 全部团队工作 -> 执行台

管理成员：成员与权限 -> 邀请 / 勾选能力 / 停用 / 恢复

管理自己：我的账号与安全 -> 设备 / Session / 登出
```

底层仍有 Account、OIDC、Hand、Omnigent ACL、Session epoch 和多个 Provider，但这些复杂性不应成为三名用户的操作步骤。
