## 6. 连接、身份与系统（Account / Authorization / System）

> 口径说明
> - 全部内容取自代码（`oc_app/`、`deployment/`、`distribution/`、`autopilot/`、`frontend/`），未参考设计文档。未逐行核实之处写「未核实」。
> - **「预计频次」一律是按操作性质做的估计**（前提：一个 OC 只有一个人、几台设备、几个 Agent），不是实测数据。
> - 行号为当前 master（37e73a45e）的文件行号。
> - 「活跃」= 有运行时代码读写且有调用方；「残留」= 表/代码还在，但没有运行时读者或调用方。

---

### T1 数据对象表

#### T1-A 数据库表（`oc.db`，SQLite）

| # | 对象 | 存放位置 | 关键字段与状态取值 | 含义 | 产生途径 | 更新与删除途径 | 谁读它 | 是否仍在用 | 预计频次 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `oc_account_authority` | `account/adapters/sql_store.py:18` | `id`=1（单行）；`state` ∈ `verified` / `active`；`source_digest`、`format_version`、`activated_at` | 「账号库已启用」的开关，不是 active 时所有账号读写都拒绝 | 安装时 `deployment.personal_owner_bootstrap`（`deployment/native/control.py:100`）对 account/team/usage 三个库调 `initialize_empty`（具体写行语句未核实） | 无更新、无删除 | `AccountStore.require_active`（`sql_store.py:193`），每次账号读写前 | 活跃 | 写：每个实例 1 次；读：每个请求 |
| 2 | `oc_account_user` | `sql_store.py:22` | `id`（小写字母/数字/连字符，2–32 位，保留字见 `domain/policies.py:10`）；`display_name`；`role` ∈ `owner` / `member`；`status` ∈ `invited` / `active` / `suspended`；`session_epoch`≥1；`permission_profile`（唯一取值 `full-collaborator`）；`permission_overrides`（JSON，键为 8 个权限 id）；`permission_revision`；`created_at`/`activated_at`/`last_login_at`；`preferences`；`extra`。7 个 `password_*` 列已被 account.v4 删除（`sql_store.py:93-99`） | 这个 OC 里的一个人 | ① Owner：Account 命令行 `bootstrap-identity`（`users.py:585`），由 `deployment/native/control.py:635` 在认领完成后调用；② 成员：`invite_identity`（`users.py:181`）← MCP `account/invite-identity-account`、`POST /v1/account/accounts/identity-invite`、命令行 `identity-invite`；③ `ensure_owner`（`users.py:556`，仅测试/私有） | `status`：`set_status`（`users.py:511`）；`session_epoch`+1：`revoke_sessions`（`users.py:533`）、停用时、account.v4 迁移；`permission_*`：`set_permissions`（`users.py:461`，仅在授权未强制时可达）；`last_login_at`/`invited→active`：`authenticate_identity`（`users.py:329`）。**没有删除用户的代码** | 所有令牌校验（`session_tokens.py:124`、`credentials.py:84,220`）、`/v1/account/self`、成员页、Authorization 的 `AccountPrincipalDirectory` | 活跃（实际只有 1 行 owner） | 写：登录时 1 次/次登录；读：每个请求 |
| 3 | `oc_account_identity` | `sql_store.py:73` | 主键 `(issuer, subject)`；`user_id`；`email`；`display_name`；`linked_at`；`last_login_at`；唯一约束：每个 issuer 一个 user、一个 email | 「官方账号（WorkOS 身份）↔ 本地用户」的绑定 | 首次登录时 `authenticate_identity` 用邮箱预授权换成绑定（`users.py:354-361`）← `GET /v1/auth/callback` 或 `POST /v1/account/identity-session` | 每次登录更新 email/display_name/last_login_at（`users.py:373`）；删除：`unlink_identity`（`users.py:404`，**没有路由/Tool 能调到**，见 T5） | `get_my_identity`（`/v1/account/self` 里的 e-mail）、`bootstrap_identity_owner` | 活跃 | 写：每次浏览器登录 1 次 |
| 4 | `oc_account_identity_claim` | `sql_store.py:80` | 主键 `email`；`user_id`（唯一）；`issued_at`；`expires_at`（1–30 天，默认 7 天）；`used_at` | 「这个邮箱可以认领这个本地用户」的一次性预授权 | `bootstrap_identity_owner`（Owner，`users.py:635-671`）、`invite_identity`（成员，`users.py:237-246`）、`authorize_identity`（`users.py:275`，仅命令行 `identity-authorize`） | 首次登录置 `used_at`（`users.py:364`）；重发时先 DELETE 再 INSERT | `authenticate_identity` | 活跃（Owner 首登用 1 次后即无用） | 每个实例 1–2 次 |
| 5 | `oc_account_credential` | `sql_store.py:38` | 主键 `hash`（令牌 SHA-256）；`label`；`owner`；`engine` ∈ `cc` / `codex` / `mcp` / `client`（`credentials.py:28`）；`kind` ∈ `hand` / `architecture` / `bootstrap` / `client` / `oauth_mcp` / `app_session`（`credentials.py:29`）；`issued_at`；`expires_at`；`revoked` 0/1；`projects`（恒为 `[]`，已废弃，`credentials.py:124`）；`last_seen`（**从未写入**）；`migrated`；`extra` JSON 里按种类放 `machine_ref`、`app_session_account_epoch`、`oauth_client_id`、`oauth_resource`、`oauth_scopes`、`oauth_account_epoch`。唯一索引：同一 `(owner,kind,label)` 只能有一行未撤销 | 一把钥匙：设备、Agent 或程序拿它代表这个人访问 OC（只存哈希，明文只在签发时返回一次） | `credentials.issue`（`credentials.py:90`），调用点见 T1-B | 撤销置 `revoked=1`：`credentials.revoke`（`credentials.py:192`）；同名重发会先撤销旧行。**行从不删除**（撤销/过期行永久保留） | 每个带 Bearer 的请求（`credentials.verify`，`credentials.py:213`，**每次读全表**）；`/v1/account/hands`；Agent 名册 `_authorized_agents`（`bootstrap/services.py:715`）；`machine_enrolled`（`service.py:297`） | 活跃 | 写：每个 OAuth Agent 每小时 1 行（刷新轮换）；读：每个请求 |
| 6 | `oc_account_device` | `sql_store.py:45` | 主键 `user_code`（`XXXX-XXXX`）；`code_challenge`；`authorization_code_hash`；`agent` ∈ `pi` / `codex` / `claude` / `mcp` / `autopilot`（`device_authorizations.py:28`）；`machine_ref`（`machine://…`）；`machine_label`；`project_hint`；`created_at`；`expires_at`（10 分钟）；`approved_by`；`approved_at`；`consumed_at`。对外状态只有 `pending` / `approved`（`device_authorizations.py:93`） | 「一台机器申请接入，等人到浏览器里批准」的一次性申请单（贴回验证码式） | `POST /v1/account/device-authorizations` → `device_authorizations.start`（`:97`），调用方是自动驾驶 `autopilot/oc_autopilot/pairing.py:71` 与可选命令行 `distribution/cli/oc:668` | 批准：`approve`（`:161`）；兑换：`exchange`（`:192`）置 `consumed_at`；过期/已用行在下一次 `start` 时被整表同步删掉（`:119` + `sql_store.sync_rows`） | `/link` 页面（`frontend/web/src/app/setup/DeviceSetupApplication.tsx:135`） | 活跃，但只服务「不走 MCP OAuth 的备用路径」 | 极低：每台自动驾驶机器/每次 CLI 接入 1 行 |
| 7 | `oc_account_oauth_client` | `sql_store.py:103` | 主键 `client_id`（`oc_…`）；`client_name`；`redirect_uris`（≤10 个，https 或本机 http）；`grant_types` ⊆ `authorization_code` / `refresh_token`；`token_endpoint_auth_method` 恒为 `none`；`created_at`；`revoked`（**从未被置 1**）；上限 2000 行 | 一个 Agent 的 MCP 客户端在这个 OC 的登记（公开客户端，无密钥） | `POST /oauth/register` → `oauth.register_client`（`adapters/oauth.py:88`），匿名，由 Agent 自己调 | 无更新、无删除 | `/oauth/authorize`、`/oauth/token`、Agent 名册取 `client_name`（`services.py:749`） | 活跃 | 每个 Agent 每次「添加 MCP」1 行（重装/重连会再登记） |
| 8 | `oc_account_oauth_code` | `sql_store.py:111` | 主键 `hash`；`client_id`；`owner`；`redirect_uri`；`scopes`（恒 `["oc:mcp"]`）；`resource`；`code_challenge`；`created_at`；`expires_at`（5 分钟）；`consumed_at`；`extra.account_epoch` | 人点了「允许」之后给 Agent 的一次性授权码 | `POST /oauth/authorize`（decision=approve）→ `oauth.authorize`（`adapters/oauth.py:136`） | `exchange_code` 置 `consumed_at`（`:235`）；过期/已用行在下一次 `authorize` 时被删（`:154`） | `/oauth/token` | 活跃 | 每次 Agent 授权 1 行 |
| 9 | `oc_account_oauth_refresh` | `sql_store.py:121` | 主键 `hash`；`client_id`；`owner`；`scopes`；`resource`；`access_label`（指向 #5 的 `oauth-<hex>`）；`created_at`；`expires_at`（30 天）；`revoked`；`rotated_at`；`extra.account_epoch` | Agent 用来换新访问令牌的长期票据（每用一次换一张） | `exchange_code`（`adapters/oauth.py:228-234`）与 `exchange_refresh`（`:269-276`） | 轮换：旧行 `revoked=1`+`rotated_at`；`revoke_token`（`:280`）。**行从不删除** | `/oauth/token`（refresh） | 活跃 | 每个 Agent 每小时 1 行 |
| 10 | `oc_account_invite` | `sql_store.py:34`（account.v1 建） | `user_id`、`code_hash`、`issued_at`、`expires_at`、`used_at` | 旧的邀请码 | — | **account.v4 已 `DROP TABLE`**（`sql_store.py:92`） | 无 | 残留（真实库里已不存在；骨架里出现是因为建表语句还在文件里） | 0 |
| 11 | `oc_account_password_reset_request` | `sql_store.py:55`（account.v2） | `id`、`user_id`、`requested_at`、`expires_at`、`resolved_at` | 旧的找回密码申请 | — | account.v4 已 DROP（`:89`） | 无 | 残留（同上） | 0 |
| 12 | `oc_account_password_reset_grant` | `sql_store.py:60` | `hash`、`user_id`、`issued_by`、`issued_at`、`expires_at`、`used_at` | 旧的重置密码票据 | — | account.v4 已 DROP（`:90`） | 无 | 残留（同上） | 0 |
| 13 | `oc_account_bootstrap_grant` | `sql_store.py:66` | `id`=1、`hash`、`issued_at`、`expires_at`、`used_at` | 旧的首个账号开通票据 | — | account.v4 已 DROP（`:91`） | 无 | 残留（同上） | 0 |
| 14 | `oc_authorization_authority` | `authorization/adapters/sql_repository.py:16` | `id`=1；`state` ∈ `verified` / `active`；`source_digest`；`format_version`=1；`activated_at` | 「权限库已启用」的开关 | Owner 首次登录时 `bootstrap_owner_tenant` → `activate_empty`（`application/service.py:78-84`）；或离线迁移 `import_snapshot` | 无 | `access_context`（`service.py:200`），每个请求 | 活跃 | 写 1 次；读每个请求 |
| 15 | `oc_tenant` | `sql_repository.py:23` | `tenant_id`（原生运行时设为实例 id，`deployment/native/services.py:105`；否则 `oc`）；`status` ∈ `active` / `suspended`；`revision`；时间戳 | 「这个 OC」作为一个租户（恒为 1 行） | `create_tenant`（`service.py:42`）← Owner 首登 | 无更新代码路径被调用（未见把 tenant 置 suspended 的调用方） | `access_context` | 活跃，但对单人产品是恒定值 | 写 1 次 |
| 16 | `oc_resource_scope` | `sql_repository.py:30` | `scope_kind` ∈ `tenant` / `principal` / `project`；`scope_ref`（`tenant://…`、`principal://…`、`project://…`）；`status` ∈ `active` / `archived`；`revision` | 「可以被授权的范围」：整个 OC、某个人、某个项目 | 建租户/建用户/建项目时（`provision_tenant`、`provision_principal`、`create_project_scope` `service.py:363`） | `save_scope`（`sql_repository.py:495`） | 权限判定 | 活跃 | 每个项目 1 行 |
| 17 | `oc_scope_membership` | `sql_repository.py:47` | `membership_id`（`mbr_`+哈希）；`scope_kind`；`scope_ref`；`principal_id`；`role`：租户级 ∈ `owner` / `admin` / `member` / `auditor`，个人级 = `owner`，项目级 ∈ `owner` / `editor` / `contributor` / `viewer`；`status` ∈ `pending` / `active` / `suspended` / `removed`；`revision` | 「谁在哪个范围里是什么角色」 | 同上；`assign_scope_role`（`service.py:261`）← `POST /v1/account/accounts/role`、`POST /v1/account/project-access/{p}/members` | `set_membership_status`（`service.py:294`）；`provision_account_principal` 同步账号状态；不物理删除（置 `removed`） | 每个请求的 `access_context`；`/v1/account/access`；成员页 | 活跃，但单人时每个范围只有 owner 一行 | 每个项目 1 行 |
| 18 | `oc_capability_assignment` | `sql_repository.py:69` | 主键 `(tenant_id, principal_id)`；`profile_id`（唯一取值 `full-collaborator`）；`overrides` JSON；`revision` | 「这个人开了哪些产品能力」 | 建用户时 | `set_capabilities`（`service.py:334`）← `POST /v1/account/accounts/permissions`、MCP `account/set-account-permissions` | 每个请求 | 活跃，Owner 恒为全开 | 写 1 次 |
| 19 | `oc_access_revision` | `sql_repository.py:80` | `tenant_id`；`revision`；`updated_at` | 权限总版本号（任何成员关系变更 +1，前端据此失效缓存） | 建租户时 | `_bump`（`sql_repository.py:275`） | `access_context`、`/v1/me` 的 `access_revision` | 活跃 | 每建一个项目 +1 |
| 20 | `oc_authorization_import` | `sql_repository.py:86` | `import_id`；`source_digest`；`counts`；`applied_at` | 旧数据导入权限库的回执 | 离线迁移 `import_snapshot`/`import_project_memberships`（由 `oc_app/bootstrap/authorization_cutover.py` 调，产品运行时不调） | 无 | `cutover_status`（运维预检） | 残留（新装实例永远为空） | 0 |
| 21 | `record` | `platform/persistence/object_db.py:137` | `seq` 自增；`id`（回执 id，唯一）；`owner_ref`；`at`；`kind` ∈ `answer` / `change` / `distribution`；`target_ref`（第一个 target）；`outcome`：answer→`answered`/`degraded`/`failed`，change→`applied`/`failed`，distribution→`prepared`/`applied`/`verified`/`rolled_back`/`failed`（`audit/domain/receipts.py:12-16`）；`doc` JSON（不含业务正文） | 「谁在什么时候改了什么」的一行流水 | `AuditApplication.append`/`append_owned`（`audit/application/service.py:16-22`）← MCP `audit/append`、`POST /v1/receipts`、`POST /v1/distribution/receipts`、账号生命周期（`services.py:866`）、任务租约（`:842`）、消息（`:855`）、工作区等内部回调 | 只追加，同 id 同内容幂等；无更新、无删除 | `GET /v1/receipts`（排除 `cockpit://account/%`）；账号类回执的读取方法 `list_security_receipts` **没有路由** | 活跃 | 每次写操作 1 行，每天几十到几百 |
| 22 | `area` | `object_db.py:17` | `slug`、`owner_ref`、`status`、`revision`、`doc` | 旧模型的「领域」 | 无写入代码 | 无 | 只有一次性迁移 `bootstrap/project_tree_cutover.py:189` | 残留 | 0 |
| 23 | `goal` | `object_db.py:27` | `slug`、`owner_ref`、`area`、`status`、`revision`、`doc` | 旧模型的「目标」 | 无 | 无 | 同上（`:193`） | 残留 | 0 |
| 24 | `focus` | `object_db.py:42` | `id`='current'（单行）、`owner_ref`、`revision`、`doc` | 旧模型的「当前焦点」 | 无 | 无 | 同上（`:199`） | 残留 | 0 |
| 25 | `oc_assistant_session_binding` | `bootstrap/retired_schemas.py:7` | `provider_id`、`session_id`、`tenant_id`、`principal_ref`、`created_at` | 旧的助手会话归属 | 无 | 无 | 无（注释：no runtime API consumes it） | 残留 | 0 |
| 26 | `hand_host_link` | `retired_schemas.py:24` | `owner_ref`、`provider`、`provider_host_ref`、`machine_ref`、`paired_by`、`revision`、`doc` | 旧的 Omnigent 主机配对 | 无 | 无 | 无 | 残留 | 0 |
| 27 | `oc_schedule_authority` | `retired_schemas.py:37` | `id`=1、`state` ∈ `verified`/`active`、`source_digest` | 旧的定时任务库开关 | 无 | 无 | 无 | 残留 | 0 |
| 28 | `oc_schedule_ownership` | `retired_schemas.py:41` | `resource_id`、`owner` | 旧的定时任务归属 | 无 | 无 | 无 | 残留 | 0 |

#### T1-B 凭据与一次性票据（「每一种凭据」）

| # | 种类 | 形态/存放 | 有效期 | 含义 | 谁签发（路由/过程） | 怎么失效 | 能做什么（代码里的范围） | 是否仍在用 | 预计频次 |
|---|---|---|---|---|---|---|---|---|---|
| C1 | `account_session`（浏览器会话） | 无状态签名令牌 `oc1.<payload>.<sig>`，放 `oc_session` Cookie（HttpOnly）；**不落库**；签名密钥 `OC_ACCOUNT_SESSION_SECRET` | 默认 12 小时，上限 7 天（`session_tokens.py:23-24`） | 「浏览器里这个人已登录」 | `GET /v1/auth/callback`（`session/application.py:412`）、`POST /v1/account/identity-session` | 过期；`session_epoch` 变化即全部失效（`session_tokens.py:131`）；`/v1/auth/logout` 只清 Cookie | 人的全部 `/v1` 路由；`/oauth/authorize` 同意页 | 活跃 | 每次浏览器登录 |
| C2 | `app_session`（桌面客户端设备会话） | #5 表，令牌 `oc_app_session_…`，客户端密封存储 | 默认 90 天，上限 180 天（`credentials.py:34-35`） | 「这台电脑上的 OC 应用以你的身份工作」 | `POST /v1/auth/client/exchange`（`session/application.py:613`） | `POST /v1/auth/client/revoke`；`DELETE /v1/account/credentials/app_session/{label}`；epoch 变化；过期 | 与 C1 相同的人身份（`HUMAN_SESSION_KINDS`，`platform/http/authentication.py:18`）；不进 `/admission` 列表 | 活跃 | 每台设备 1 次/90 天 |
| C3 | `oauth_mcp`（Agent 访问令牌） | #5 表，令牌 `oc_oauth_mcp_…`，label=`oauth-<hex>` | 1 小时（`adapters/oauth.py:23`） | 「这个 Agent 经你同意可以用 MCP」 | `POST /oauth/token` | 过期；刷新时旧的被撤销；`/oauth/revoke`；epoch 变化 | 只能 `/mcp`（scope `oc:mcp`，且 resource 必须匹配）；`/v1/account/*` 一律 403 `mcp_only_credential`；`/v1` 人路由一律拒绝 | 活跃（主路径） | 每个 Agent 每小时 1 个 |
| C4 | OAuth 刷新令牌 | #9 表，`oc_refresh_…` | 30 天，每次使用轮换 | 换新 C3 | `POST /oauth/token` | 轮换、`/oauth/revoke`、epoch 变化、过期 | 只能换 C3 | 活跃 | 每个 Agent 每小时 |
| C5 | OAuth 授权码 | #8 表，`oc_code_…` | 5 分钟，一次性 | 同意后的中间票据 | `POST /oauth/authorize` | 用过/过期 | 换 C3+C4 | 活跃 | 每次授权 |
| C6 | `hand`（程序凭据） | #5 表，`oc_hand_…`，engine 多为 `cc`/`codex`/`mcp` | **永不过期** | 「一个程序/一台自动驾驶机器长期代表你」 | `POST /v1/account/hands`（人或 client 凭据）；`POST /v1/account/autopilot/register` | `DELETE /v1/account/hands/{label}`、`DELETE /v1/account/credentials/hand/{label}`、成员凭据撤销；**不受 epoch 影响** | `/mcp`（`oc:mcp`）+ 下载发行包（`distribution:read`）+ 一般 `/v1` 人路由（未被 `human` 认证器排除，`http_api/application.py:146`） | 活跃（自动驾驶/本机托管用；也是「程序访问」页的东西） | 每台托管机器 1 个 |
| C7 | `client`（机器客户端凭据） | #5 表，`oc_client_…`，engine=`client`，可带 `machine_ref` | 永不过期 | 「这台机器被你批准过」，只用来给自己签发/撤销 hand | 设备授权兑换（`service.py:274`）；`POST /v1/account/client-credentials` | `DELETE /v1/account/credentials/client/{label}` | `distribution:read` + `client:manage`：只能 hands 的列/发/撤与下载；其余账号路由 403 | 活跃度低：仅可选命令行与自动驾驶的备用接入 | 极低 |
| C8 | `bootstrap`（一次性安装码） | #5 表，`oc_bootstrap_…` | 默认 15 分钟，上限 1 小时；自动驾驶码 1 小时（`account.py:23`） | 「装自动驾驶时填的一次性码」 | `POST /v1/account/autopilot/registrations`；`POST /v1/bootstrap/sessions`（无调用方） | 用一次即撤销（`account.py:342`）；过期 | 只有 `distribution:read` 与 `/v1/account/autopilot/register` | `autopilot-reg-*` 活跃；通用 bootstrap 会话残留 | 每加一台机器 1 次 |
| C9 | `architecture`（架构凭据） | #5 表，`oc_architecture_…` | 永不过期 | 用 OC「架构能力」MCP 面的专用钥匙 | `POST /v1/account/architecture-credentials`（需 `architecture.use`） | `DELETE /v1/account/credentials/architecture/{label}` | scope `oc:architecture` | 签发路由无任何前端/CLI 调用方 → 残留（消费端是否仍在未核实） | 0 |
| C10 | 设备授权码（贴回式） | #6 表：`user_code` 8 位 + `authorization_code` 12 位（只存哈希） | 10 分钟 | 备用接入时人贴回给 Agent 的码 | `POST /v1/account/device-authorizations` 与批准 | 用过/过期 | 换 C7 | 备用路径 | 极低 |
| C11 | 桌面登录流程态 | **内存**：`_flows`（浏览器登录）、`_client_flows`（设备登录）、`_client_codes`（一次性码，60 秒）（`session/application.py:152-154`） | 10 分钟 / 60 秒；上限 1024 条；进程重启即丢 | 登录过程的中间态 | `/v1/auth/start`、`/v1/auth/client/start`、`/v1/auth/client/approve` | 取用即删 | — | 活跃 | 每次登录 |
| C12 | 官方身份交接令牌 `ih1.` | 官方站用 Ed25519 签发，经浏览器 URL 传来，不落库 | 90 秒（`session/handoff.py:26`） | 「官方证明这个人是谁」 | 官方站 `/api/home/identity-handoff`（不在本仓范围内核实） | 一次性（绑定 nonce/实例/回调源） | 换 C1 | 活跃（唯一登录来源） | 每次浏览器登录 |
| C13 | 身份断言（HMAC） | 请求体，`OC_IDENTITY_ASSERTION_SECRET` 签名，nonce 存内存 | ±90 秒 | 旧 Panel→Account 的私网登录交接 | 旧 Panel（已移除） | — | 换 C1 | 残留：路由在、密钥还在生成（`deployment/native/services.py:107`），无调用方 | 0 |
| C14 | 环境变量迁移令牌 | `OC_APP_TOKENS_JSON` / `OC_APP_TOKEN_VERIFIER`（`bootstrap/authentication.py:25-43,101-112`） | 无 | 旧部署的手配令牌 | 运维手配 | 改环境变量 | 由配置决定 | 残留（原生运行时不设置） | 0 |
| C15 | 登录旁路令牌 | `OC_LOGIN_BYPASS=1` + `OC_LOGIN_BYPASS_PRINCIPAL_TOKEN`，仅回环地址（`session/config.py:77-80`） | 无 | 本机开发免登录 | 开发者 | — | `/v1/me` 直接返回已登录 | 仅开发 | 0 |
| C16 | 实例认领票据 | 文件 `config/official-claim.json`（`claim_secret`、`human_code` `XXXX-XXXX`） | 由官方站定（未核实） | 「这个新装的 OC 等人来认领」 | `deployment/pairing.py:380 pair_instance` | 认领成功后删除，换成 C17 | 向官方站轮询认领结果 | 活跃 | 每个实例 1 次 |
| C17 | 实例密钥与绑定 | 文件 `config/official-instance-key.pem`（Ed25519 私钥）、`config/official-binding.json`（官方地址、实例 id、公钥指纹、`plan_id`、Owner 账号） | 永久 | 「这个 OC 是谁的」 | `ensure_instance_identity`、`claim_status`（`pairing.py:108,570`） | 无 | 向官方站证明自己、刷新套餐 | 活跃 | 1 次 |
| C18 | 套餐租约 `act1.` | 文件 `config/activation-cache.json` | 由官方站定，含离线宽限期 | 「这个 OC 是什么套餐」 | `refresh_activation`（`pairing.py:639`），后台每 60 秒（免费）/5 分钟（付费）刷新（`plan/application/refresh.py:39-40`） | 过期后降为 free | 见 T1-C #P1 | 活跃（但结果无人消费，见 T5） | 每分钟 1 次 |

#### T1-C 文件与代码内对象（不在数据库里）

| # | 对象 | 存放位置 | 关键字段与状态取值 | 含义 | 产生途径 | 更新与删除 | 谁读它 | 是否仍在用 | 预计频次 |
|---|---|---|---|---|---|---|---|---|---|
| P1 | 套餐状态投影 | 读 `activation-cache.json` + `official-binding.json`（`plan/application/access.py`） | `plan_id` ∈ `free` / `personal_pro` / `enterprise` / `unmanaged`；`state` ∈ `free` / `active` / `offline_grace` / `needs_attention` / `unmanaged`；`reason` ∈ `free-plan` / `lease-valid` / `activation-expired` / `activation-evidence-invalid` / `plan-enforcement-disabled` / `capability-granted` / `invalid-capability`；`expires_at`、`offline_grace_until` | 「现在是什么会员状态」 | 每次读现算 | — | `GET /v1/plan`；`decision()` 无调用方 | 路由在，**无前端调用方** | 0 |
| P2 | 首次启动完成回执 | `state/receipts/first-boot.json`（`deployment/first_boot.py:21`） | `instance_id`、`plan_id`、`activation_state` ∈ `active`/`free`、`owner_id`、`owner_email`、`login_url`、`authentication_authority`=`workos`、`local_password_created`=false | 「Owner 已开通」的标记 | `complete_first_boot` | 无 | `status().ownerReady`、`owner_continue` | 活跃 | 1 次 |
| P3 | 访问地址 | 部署侧 placement + 状态目录里的地址请求/结果文件（`deployment/native/control.py:466-533`） | `placement` ∈ `local` / `private-cloud`；`public_host`；`address_kind` ∈ `ip` / `domain`；`origin`；`pending_host`；`certificate`；`last_change` | 「别人/Agent 用什么地址到这个 OC」 | 安装时；`POST /v1/system/address` 只写请求文件，监督进程稍后重启切换 | 同左 | `GET /v1/system/address` | 活跃（仅私有云形态可改） | 一年几次 |
| P4 | 更新状态 | `OC_SERVER_UPDATE_ROOT/status.json` 与 `requests/check` 标记文件（`operations/application/instance_update.py`） | `phase` ∈ `idle` / `requested` / `checking` / `downloading` / `preparing` / `restarting` / `rolling_back` / `rolled_back` / `ready` / `failed`；`percent`；`candidate_release`；`rollback_release`；`error` | 「OC 正在/是否需要升级」 | `POST /v1/system/update` 写标记；root 的 systemd 单元执行并写 status | 同左 | `GET /v1/system/update` | 活跃，仅 Linux 云端安装形态 | 每月几次 |
| P5 | 存储健康回执 | `storage-health.json`（`storage/health.py`） | 8 个固定项：`object_database`、`runtime_databases`、`activation`、`git_backup`、`desk_snapshot`、`provider_snapshot`、`recovery_restore_drill`、`derived_index`；每项 `available`/`ok`/`metrics`；整体 `stale`（>6 小时） | 「数据与备份是否健康」 | 宿主上的存储巡检脚本（不在范围内，未核实） | 覆盖写 | `GET /v1/storage/health` | 活跃（读侧） | 读：打开系统页时 |
| P6 | 运维声明与健康 | YAML：`oc_app/modules/operations/adapters/declaration_data/core/{deployed_units,expectations,known_gaps}.yaml`、`substrate/machines/.../machines.yaml`；健康回执 `ops/.state/health.json`（**当前检出里不存在**） | 单元 `health` ∈ `ok` / `red` / `skip` / `unknown`；期望 `severity` ∈ `critical` / `warn` | 开发团队自己那套机器/服务的清单与体检 | 改 YAML 提 PR；`ops/observe/doctor.py` 写健康回执 | 同左 | `GET /v1/operations/*` | 读路由在；内容是研发侧基础设施而非用户的 OC | 低 |
| P7 | MCP 角色地图 | `oc_app/architecture/mcp-role-map.v2.json` + 运行时图 | `schema`=`oc.mcp-role-map/2`、`surfaces`（runtime/architecture）、`content_digest` | 「MCP 上有哪些 Role/Tool」 | 生成脚本 | — | `GET /v1/system/role-map` | 活跃 | 打开架构页时 |
| P8 | 发行目录 | `distribution/.gen/releases`（`PrebuiltReleaseCatalog`） | 目标 `claude-code` / `codex` / `client`；`manifest`、`artifact` | 可选命令行与适配包 | 外部构建 | — | `/bundle/*`、`/v1/distribution/*`、`/api/setup.software` | 可选路径 | 极低 |
| P9 | 权限目录（代码常量，两份） | `account/domain/permissions.py:42-73` 与 `authorization/domain/capabilities.py:40-49` | 8 项：`schedule.manage`、`automation.manage`、`runtime.workbench`、`runtime.infrastructure`、`team.govern`、`team.optimize`、`information.manage`、`architecture.use`；固定项 `account.manage`（owner/admin 才有）；已退役 `assistant.use`；档位只有 `full-collaborator` | 「能开关的产品能力清单」 | 写死 | 改代码 | `GET /v1/account/permission-catalog`、MCP `account/permission-catalog` | 活跃但对单人恒为全开 | — |
| P10 | 限流计数 | 内存 `LoginThrottle`（`http_api/account.py:121`）：同一来源 5 分钟 8 次 | — | 防刷 | 设备授权申请、OAuth 客户端登记 | 窗口到期清 | 同左 | 活跃 | — |

---

### T2 MCP 节点表

| ref | 类型 | 读写 | 实际做什么 | 读写哪些数据对象 | 副作用 | 触发时机 | 预计频次 | 是否有等价 HTTP 路由 |
|---|---|---|---|---|---|---|---|---|
| `account` | role | — | 容器：10 个 Tool（`capabilities/account/role.py:114`）。说明文字称「Account 管身份与凭据生命周期，Authorization 逐请求解析角色/能力/项目成员」 | — | — | Agent 打开该 Role | 极低；骨架显示无 Skill 引用 | — |
| `account/get-my-account` | tool | 读 | 返回调用者自己的用户行（含有效权限投影）；找不到则 `ok:false`（`service.py:64`） | 读 `oc_account_user` | 无 | Agent 想知道「我代表谁」 | 极低 | `GET /v1/account/self`（内容更全，含 identity/projects） |
| `account/account-session-epoch` | tool | 读 | 返回任意 `user_id` 的 `session_epoch`；不存在或非 active 返回 0。**无权限检查**（`service.py:123`） | 读 `oc_account_user` | 无 | 旧网关用来判断会话是否被踢 | 0（无调用方） | `GET /v1/account/session-epoch`（查别人需 `account.manage`） |
| `account/my-projects` | tool | 读 | 返回 `project_api.list_projects()` 里所有未归档项目的 slug（**不是按成员关系过滤**，`service.py:132`；project_api 内部是否按调用者过滤未核实） | 读 `project` | 无 | — | 极低 | `GET /v1/account/projects`（按权限库的项目授权返回，口径不同） |
| `account/list-accounts` | tool | 读 | 需 `account.manage`；列出全部用户 | 读 `oc_account_user` | 无 | 成员管理 | 0–极低 | `GET /v1/account/accounts`（强制授权时改走 `list_members`，多带权限库投影） |
| `account/invite-identity-account` | tool | 写 | 需 `account.manage`；建 `invited` 的 member 用户并预授权其邮箱（1–30 天）；role 只能是 `member` | 写 `oc_account_user`、`oc_account_identity_claim`；经回调写 `oc_resource_scope`/`oc_scope_membership`/`oc_capability_assignment`；写 `record` | 发 `account` 变更事件；写审计回执 `identity-member-invited` | 邀请成员 | 0（单人产品） | `POST /v1/account/accounts/identity-invite` |
| `account/set-account-status` | tool | 写 | 需 `account.manage`；`status` ∈ invited/active/suspended；停用时先撤权限库访问再改账号，并 `session_epoch`+1；最后一个 owner 不能停用（`last_owner`） | 写 `oc_account_user`、`oc_scope_membership`、`record` | 变更事件；回执 `member-<status>` | 停用/恢复成员 | 0 | `POST /v1/account/accounts/status` |
| `account/revoke-account-sessions` | tool | 写 | 需 `account.manage`；`session_epoch`+1，使该用户的浏览器会话、设备会话、全部 OAuth Agent 令牌和刷新令牌同时失效（hand/client 不受影响） | 写 `oc_account_user`、`record` | 变更事件；回执 `sessions-revoked`；**所有 Agent 需重新授权** | 丢设备/怀疑泄露 | 一年几次 | `POST /v1/account/accounts/revoke-sessions` |
| `account/permission-catalog` | tool | 读 | 返回写死的权限目录（Account 版，`permissions.py:81`） | 读代码常量 P9 | 无 | 渲染权限开关 | 0–极低 | `GET /v1/account/permission-catalog`（强制授权时返回 Authorization 版，字段名不同：`capabilities`/`role_derived_capabilities`） |
| `account/get-account-permissions` | tool | 读 | 强制授权时转给 `TenantAccessAdministration.get_member`（账号+权限库投影）；否则返回用户行 | 读 `oc_account_user`、`oc_scope_membership`、`oc_capability_assignment` | 无 | 成员权限页 | 0 | `GET /v1/account/accounts/permissions?user_id=` |
| `account/set-account-permissions` | tool | 写 | 乐观锁（`expected_revision`）；强制授权时写权限库的能力开关，否则写用户行的 `permission_*` | 写 `oc_capability_assignment` 并使 `oc_access_revision`+1（`sql_repository.py:656-678`）；非强制模式下改写 `oc_account_user` | 变更事件；（非强制模式才写回执 `permissions-updated`） | 调成员能力 | 0 | `POST /v1/account/accounts/permissions` |
| `audit` | role | — | 容器：1 个 Tool（`capabilities/audit/role.py:19`） | — | — | — | — | — |
| `audit/append` | tool | 写 | 追加一行回执：校验 id、`type`∈answer/change/distribution 与对应 outcome、时间带时区、`target_refs`/`evidence_refs` 为 1–20 个受限 scheme 的引用；owner 取调用者；同 id 同内容幂等，不同内容拒绝 | 写 `record` | 无事件 | Agent 或前端在完成一次改动后自报 | 每天几十（若 Agent 遵守） | `POST /v1/receipts` |

---

### T3 HTTP 路由表

认证缩写：**匿名**＝不需要凭据；**浏览器**＝`oc_session` Cookie（C1）；**人**＝C1 或 C2；**人路由**＝`http_api/application.py:146` 的 `human` 认证器：拒绝 `bootstrap`/`client`/`oauth_mcp` 与被限定到路由器席位的凭据，接受 C1、C2、`hand`（`architecture` 凭据未被该认证器排除，但是否通过还取决于宿主配置的 `required_scopes`，未核实）。

#### 会话与探测（`http_api/session/application.py`、`server_info.py`）

| # | 方法 路径 | 做什么 | 读写哪些对象 | 调用方 | 认证要求 |
|---|---|---|---|---|---|
| 1 | GET `/v1/me` | 会话探针：内部转调 `/v1/account/self`，返回 `login_required`、`authed`、`user`、`principal{kind: founder/partner, id, identity, permissions, permission_revision, access_revision, projects}`、`bypass`、`login_url`；顺带写缓存域 Cookie | 读 #2 #3 #17 #18 #19 | `frontend/workspace/src/query/api-client.ts:176`；`frontend/client/host/main.cjs:347`（401 后确认是否掉登录） | 匿名可调（无凭据时返回未登录） |
| 2 | GET `/v1/auth/start` | 生成 state/nonce/binder，存内存流程，种 `oc_login` 绑定 Cookie，302 到官方站 `/api/home/identity-handoff` | 写 C11 | `frontend/workspace/src/platform/auth.ts:14`；`/oauth/authorize` 与 `/v1/auth/client/*` 的重定向；首启后的 `loginUrl` | 匿名；未配置官方交接时 503 |
| 3 | GET `/v1/auth/callback` | 校验绑定 Cookie 与官方 `ih1.` 令牌 → `authenticate_identity` → 签发 C1，种 `oc_session` Cookie，303 回 `return_to`；失败回 `?auth_error=identity_not_linked|sign_in_failed` | 写 #3 #4 #2；首登时写 #14–#19 | 官方站重定向（浏览器） | 匿名（靠流程态+签名） |
| 4 | GET、POST `/v1/auth/logout` | 清 `oc_session` 与缓存域 Cookie，303 到官方站 `/api/auth/logout`；**不改 epoch，不撤任何凭据** | 无 | `frontend/workspace/src/platform/auth.ts:17` | 匿名 |
| 5 | GET `/v1/auth/client/start` | 校验回环回调地址（`http://127.0.0.1:<1024–65535>/oc-client/callback`）、state、S256 challenge、设备名；存流程；已登录则跳同意页，否则先去登录 | 写 C11 | `frontend/client/host/lib/device-auth.cjs:197`（用系统浏览器打开） | 匿名 |
| 6 | GET `/v1/auth/client/approve` | 同意页 HTML「允许这台电脑连接…？」（连接到/这台电脑/登录账号/允许的范围；允许/不允许） | 读 C11、#3 | 浏览器（重定向而来） | 浏览器；未登录则转去登录，登录失败则带 error 回客户端 |
| 7 | POST `/v1/auth/client/approve` | 允许：生成一次性码（60 秒，内存）并 303 回客户端回环地址；不允许：回 `error=access_denied` | 写 C11 | 同意页表单 | 浏览器 |
| 8 | POST `/v1/auth/client/exchange` | 校验码+PKCE → 签发 C2（`app_session`，90 天），返回 `token`、`label`、`expires_in`、`account_id` | 写 #5 | `device-auth.cjs:98` | 匿名（靠一次性码+verifier） |
| 9 | POST `/v1/auth/client/revoke` | 撤销当前这把 `app_session` | 写 #5 | `device-auth.cjs:110,123,232`（登出、取消、存储失败时） | 必须是 C2 自己 |
| 10 | GET、HEAD `/v1/server-info` | 公开事实：`product_version`、`api_contract`=1、`official_origin`、`public_origin`、`sign_in`（`official_account` 或 null）、`device_authorization`=`/v1/auth/client/start` | 读环境变量 | `frontend/workspace/src/query/server-info.api.ts:15`；`frontend/client/host/main.cjs:395`（兼容性检查）；`frontend/web/src/app/App.tsx:35` | 匿名 |
| 11 | GET、HEAD `/v1/system/role-map` | 返回 MCP 角色地图（静态文件，若运行时图在服务则合并其 Runtime 面），带 ETag | 读 P7 | `frontend/workspace/src/query/operations.api.ts:104`（架构页） | 人路由 |

#### Agent 的 MCP OAuth（`http_api/oauth.py`）

| # | 方法 路径 | 做什么 | 读写哪些对象 | 调用方 | 认证要求 |
|---|---|---|---|---|---|
| 12 | OPTIONS（`/oauth/register`、`/oauth/token`、`/oauth/revoke`、三个 `/.well-known/*`） | CORS 预检，204 | 无 | 浏览器内的 MCP 客户端 | 匿名 |
| 13 | GET `/.well-known/oauth-authorization-server` | 授权服务器元数据：四个端点、只支持 `code`、`S256`、`none`、scope `oc:mcp` | 无 | Agent 的 MCP 客户端 | 匿名 |
| 14 | GET `/.well-known/oauth-protected-resource` | 资源元数据：`resource`、`authorization_servers`、`resource_name`=`One Creator MCP` | 无 | Agent 的 MCP 客户端 | 匿名 |
| 15 | GET `/.well-known/oauth-protected-resource/mcp` | 同上（MCP 路径变体） | 无 | Agent 的 MCP 客户端 | 匿名 |
| 16 | POST `/oauth/register` | 动态客户端登记：`client_name`（默认 `External MCP Client`）、`redirect_uris`、`grant_types`；返回 `client_id`；同一来源 5 分钟 8 次 | 写 #7 | Agent 的 MCP 客户端 | 匿名 |
| 17 | GET `/oauth/authorize` | 校验参数（client、redirect、`response_type=code`、`scope=oc:mcp`、`resource`、S256、state）；未登录 303 到 `/v1/auth/start`；已登录出同意页「授权访问 One Creator」（允许/拒绝） | 读 #7 | Agent 打开的浏览器 | 浏览器（只认 C1） |
| 18 | POST `/oauth/authorize` | 校验同源；拒绝→回 `error=access_denied`；允许→写授权码并 303 回 Agent 的 `redirect_uri?code&state` | 写 #8 | 同意页表单 | 浏览器（只认 C1） |
| 19 | POST `/oauth/token`（`grant_type=authorization_code`） | 校验码/PKCE/client/redirect/resource/账号 epoch → 签发 C3（1 小时）+ C4（30 天） | 写 #8 #5 #9 | Agent 的 MCP 客户端 | 匿名（靠码+verifier） |
| 20 | POST `/oauth/token`（`grant_type=refresh_token`） | 校验刷新令牌 → 撤销旧 C3，签发新 C3 + 新 C4，旧 C4 作废 | 写 #5 #9 | Agent 的 MCP 客户端（每小时） | 匿名（靠刷新令牌） |
| 21 | POST `/oauth/revoke` | 撤销访问或刷新令牌及其配对；不透露是否存在 | 写 #5 #9 | Agent 的 MCP 客户端（登出时） | 匿名（靠令牌本身） |
| 22 | `/mcp`（MCP 端点本身） | 不在本范围的控制器里；由 Contexture 宿主处理，无凭据时回 401 + `WWW-Authenticate` 引导到 #14（依据 `distribution/bundle/setup.py:82-84` 的说明，宿主实现未核实） | 读 #5（每次调用校验） | 所有 Agent | C3 或 C6 |

#### 账号（`http_api/account.py`）

| # | 方法 路径 | 做什么 | 读写哪些对象 | 调用方 | 认证要求 |
|---|---|---|---|---|---|
| 23 | GET `/admission` | 返回所有有效非 `app_session` 凭据的 `{哈希, 用户, engine}` 列表，供「外露网关」缓存 | 读 #5 | 无调用方（仅 e2e 清单提到） | 匿名 |
| 24 | GET `/v1/account/admission` | 同上 | 读 #5 | 无调用方 | 匿名 |
| 25 | POST `/v1/account/identity-session` | 旧 Panel 交接：校验 HMAC 身份断言 → `authenticate_identity` → 返回 `session_token`（C1） | 写 #3 #4 #2 | 无调用方（Panel 已移除） | 匿名（靠 HMAC） |
| 26 | POST `/v1/account/device-authorizations` | 机器发起接入申请（agent、machine_ref、machine_label、code_challenge、project_hint），返回 `user_code` 与 `verification_uri(_complete)`（`<origin>/link?request=<code>`）；同一来源 5 分钟 8 次 | 写 #6 | `autopilot/oc_autopilot/pairing.py:71`；可选命令行 `distribution/cli/oc:668` | 匿名 |
| 27 | POST `/v1/account/device-authorizations/exchange` | 用人贴回的授权码 + verifier 兑换：签发 C7（`client`，label=`<机器>-client`），返回 `client_credential`、`principal_ref`、`machine_ref`、`agent` | 写 #6 #5 | `pairing.py:128`；`distribution/cli/oc:630` | 匿名（靠码+verifier） |
| 28 | GET `/v1/account/device-authorizations/{user_code}` | 读一条待批准申请（agent、机器、过期时间、pending/approved） | 读 #6 | `/link` 页：`frontend/workspace/src/query/api-client.ts:211` ← `frontend/web/src/app/setup/DeviceSetupApplication.tsx:135` | 人 |
| 29 | POST `/v1/account/device-authorizations/{user_code}` | 批准申请，返回 12 位一次性 `authorization_code`（人要把它交回发起的 Agent/终端） | 写 #6 | 同上（`api-client.ts:213` ← `DeviceSetupApplication.tsx:142`） | 人 |
| 30 | POST `/v1/account/autopilot/registrations` | 签发 1 小时的一次性安装码（`bootstrap`，label=`autopilot-reg-<hex>`） | 写 #5 | `frontend/workspace/src/query/views/dispatch.ts:208`（自动化→机器「添加机器」）；`frontend/client/host/main.cjs:377`（本机托管按钮） | 人 |
| 31 | POST `/v1/account/autopilot/register` | 安装命令花掉安装码：先撤销该码，再给这台机器签发 `hand`（label=`<机器>-autopilot`，engine=`mcp`） | 写 #5 | `autopilot/oc_autopilot/pairing.py:106` | 必须是 `autopilot-reg-*` 的 bootstrap 码 |
| 32 | POST `/v1/bootstrap/sessions` | 签发通用 bootstrap 凭据（label、engine、ttl 60–3600 秒） | 写 #5 | 无调用方 | 人 |
| 33 | GET `/v1/account/hands` | 列出**调用者名下全部凭据**（所有 kind、含已撤销）：label、engine、kind、issued_at、expires_at、last_seen、revoked、machine_ref、oauth_client_id | 读 #5 | 「程序访问」页 `frontend/workspace/src/query/views/routes.ts:198`；客户端数已连接 Agent `frontend/client/src/connection/ConnectionApplication.tsx:255` | 人，或带 `client:manage` 的 C7 |
| 34 | POST `/v1/account/hands` | 签发 `hand`（label、engine，默认 `cc`），明文只返回这一次 | 写 #5 | 「程序访问」页 `routes.ts:217`；`distribution/client/mcp_registration.py:50`；`autopilot/oc_autopilot/pairing.py:140` | 同上 |
| 35 | DELETE `/v1/account/hands/{label}` | 撤销同名 `hand` | 写 #5 | 「程序访问」页 `routes.ts:235`；**另有两处调用写成 `/v1/account/hands/hand/{label}`**（`frontend/workspace/src/query/agent.api.ts:25`、`frontend/client/host/main.cjs:381`），按后端解析会把 `hand/<label>` 当 label，恒 404（见 T5） | 同上 |
| 36 | POST `/v1/account/architecture-credentials` | 签发 `architecture` 凭据 | 写 #5 | 无调用方 | 人或 C7，且需 `architecture.use` |
| 37 | POST `/v1/account/client-credentials` | 直接签发 `client` 凭据 | 写 #5 | 可选命令行 `distribution/cli/oc`；`desktop/runtime.py`（是否仍在用未核实） | 人 |
| 38 | DELETE `/v1/account/credentials/{kind}/{label}` | 撤销自己的一把凭据；kind ∈ `hand` / `architecture` / `client`，人身份还可撤 `app_session`；**不含 `oauth_mcp`** | 写 #5 | `distribution/client/credential_lifecycle.py:53`（`oc leave`）；前端无调用方 | 人或 C7 |
| 39 | GET `/v1/account/self` | 自己的账号视图：`account`（含 role、tenant_role、effective_permissions、permission_revision、access_revision）、`identity`（email/display_name，仅人身份）、`projects` | 读 #2 #3 #17 #18 #19 | `/v1/me` 内部转调（`session/application.py:246`）；`distribution/cli/oc` | 任何非 `oauth_mcp`/`client`/`bootstrap` 的有效凭据 |
| 40 | GET `/v1/account/projects` | 自己被授权的项目 slug 列表 | 读 #17 | 无调用方 | 同上 |
| 41 | GET `/v1/account/access` | 自己的权限全貌：tenant_role、capabilities、access_revision、permission_revision、各范围 memberships | 读 #17 #18 #19 | `frontend/workspace/src/query/system.api.ts:56` ← `surfaces/system/system-surface.tsx:59,95` | 同上；未启用权限库 503 |
| 42 | GET `/v1/account/project-access/{project}/members` | 列出项目成员（principal、role、status、revision） | 读 #17 | `routes.ts:280`（封装）；界面调用未核实 | 同上 + 对该项目有 read |
| 43 | POST `/v1/account/project-access/{project}/members` | 设/改项目成员角色（owner/editor/contributor/viewer）；body `status=removed` 时等同移除 | 写 #17 #19 | `system.api.ts:72` ← `system-surface.tsx:149`（成员页「项目授权」） | 同上 + 对该项目有 administer |
| 44 | DELETE `/v1/account/project-access/{project}/members` | 移除项目成员（置 `removed`） | 写 #17 #19 | `system.api.ts:75` | 同上 |
| 45 | GET `/v1/account/permission-catalog` | 权限目录 | 读 P9 | `routes.ts:246`（成员页） | 人 |
| 46 | GET `/v1/account/accounts` | 列出全部成员（账号 + 权限库投影 + 目录） | 读 #2 #17 #18 | `routes.ts:245` ← `system-surface.tsx` MembersSurface | 人 + `account.manage` |
| 47 | POST `/v1/account/accounts/identity-invite` | 邀请成员（同 MCP `invite-identity-account`） | 写 #2 #4 #16 #17 #18 #21 | `system.api.ts:58` ← `system-surface.tsx:103` | 人 + `account.manage` |
| 48 | POST `/v1/account/accounts/status` | 停用/恢复成员 | 写 #2 #17 #21 | `system.api.ts:68` ← `system-surface.tsx:139` | 人 + `account.manage` |
| 49 | POST `/v1/account/accounts/revoke-sessions` | `session_epoch`+1（「撤销会话」） | 写 #2 #21 | `system.api.ts:70` ← `system-surface.tsx`（「撤销会话」按钮，`:182`） | 人 + `account.manage` |
| 50 | GET `/v1/account/accounts/permissions?user_id=` | 读某成员的权限 | 读 #2 #17 #18 | 无调用方（成员页直接用 #46 的结果） | 人 + `account.manage` |
| 51 | POST `/v1/account/accounts/permissions` | 改某成员的能力开关（乐观锁） | 写 #18 | `system.api.ts:62` ← `system-surface.tsx:112` | 人 + `account.manage` |
| 52 | POST `/v1/account/accounts/role` | 改租户角色（owner/admin/member/auditor）；仅租户 owner；最后一个 owner 不能降级 | 写 #17 #19 | `system.api.ts:65` ← `system-surface.tsx:136` | 人 + `account.manage` + 租户 owner |
| 53 | GET `/v1/account/accounts/credentials?user_id=` | 列出某成员名下全部凭据 | 读 #5 | 只有封装 `routes.ts:271`，无界面调用 | 人 + `account.manage` |
| 54 | POST `/v1/account/accounts/credentials/revoke` | 撤销某成员的一把凭据（任意 kind） | 写 #5 #21 | 只有封装 `routes.ts:262`，无界面调用 | 人 + `account.manage` |
| 55 | GET `/v1/account/session-epoch` | 读自己（或带 `account.manage` 读别人）的 epoch | 读 #2 | 无调用方 | 任何非 `oauth_mcp`/`client`/`bootstrap` 凭据 |

#### 分发与接入说明（`http_api/distribution.py`）

| # | 方法 路径 | 做什么 | 读写哪些对象 | 调用方 | 认证要求 |
|---|---|---|---|---|---|
| 56 | GET、HEAD `/oc` | 返回可选命令行的 shell 安装/启动脚本（内嵌本 OC 地址） | 读 P8 | 人在终端粘贴的命令：`curl -fsSL <origin>/oc \| OC_TOKEN=… sh`（`routes.ts:207`）与 `/api/setup.platforms` 的命令 | 匿名 |
| 57 | GET、HEAD `/v1/bootstrap/oc` | 同 #56（脚本自更新时用的规范地址，`distribution/bundle/service.py:165`） | 读 P8 | 安装脚本 | 匿名 |
| 58 | GET、HEAD `/oc.ps1`（`?agent=mcp\|claude\|codex`） | Windows PowerShell 版 | 读 P8 | 安装命令 `irm '<origin>/oc.ps1' \| iex` | 匿名 |
| 59 | GET、HEAD `/v1/bootstrap/oc.ps1` | 同 #58 | 读 P8 | 安装脚本 | 匿名 |
| 60 | GET、HEAD `/oc-codex.ps1` | Windows 版，固定 codex | 读 P8 | 无调用方（仅 `/setup` 文案提到「兼容」） | 匿名 |
| 61 | GET、HEAD `/v1/bootstrap/oc-codex.ps1` | 同 #60 | 读 P8 | 安装脚本（`service.py:189`） | 匿名 |
| 62 | GET、HEAD `/oc-mcp.ps1` | Windows 版，固定 mcp | 读 P8 | 无调用方（同上） | 匿名 |
| 63 | GET、HEAD `/v1/bootstrap/oc-mcp.ps1` | 同 #62 | 读 P8 | 安装脚本 | 匿名 |
| 64 | GET、HEAD `/setup` | 给 Agent/人读的 HTML 接入说明：「一个 MCP 地址，一次浏览器同意」；Claude Code / Codex 的两条命令；连接后调 `work/claim/register-agent`；可选命令行一节（仅当发行目录里有 client 包）；领取任务一节 | 读 P8 | Agent 自己读；人把这个地址贴给 Agent（`dispatch.ts:151`） | 匿名 |
| 65 | GET、HEAD `/api/setup` | 机器可读接入合同 `oc.agent-setup/2`：`connect`（三步+不需要的东西）、`direct_mcp`（endpoint、两种客户端的 add/login 命令、generic、after_connect）、`software`（可选命令行：not_offered/available/unavailable）、`platforms`、`dispatch`、`autopilot`（安装命令模板含 `{token}`、`registration_path`、支持的 11 种 Agent）、`agents`、`consent`、`authorization`（设备授权路径）、`limitations` | 读 P8、环境变量 | `frontend/workspace/src/query/views/dispatch.ts:193`（只取 `autopilot` 段）；`frontend/web/src/app/setup/DeviceSetupApplication.tsx:36`；Agent；校验器 `frontend/contract/agent-setup.ts` | 匿名 |
| 66 | GET、HEAD `/setup-redirect.js` | 一段把浏览器跳到 `<验证地址>/setup` 的脚本 | 读环境变量 | `official/site/operations/oc-device-setup.conf` 引用 | 匿名 |
| 67 | GET、HEAD `/v1/distribution/targets/{target}/manifest?channel=` | 某目标发行包的清单 | 读 P8 | 无直接调用方（`oc_app/capabilities/team/hands.py` 引用该路径，未核实是否仍调用） | 任何非 `oauth_mcp` 凭据（强制授权时任何有效账号） |
| 68 | GET、HEAD `/v1/distribution/artifacts/{digest}` | 按摘要取发行包 | 读 P8 | `oc_app/bootstrap/graph_http.py` 引用（未核实） | 同上 |
| 69 | GET、HEAD `/bundle/{target}` | 取适配包/客户端包 | 读 P8 | 可选命令行 `distribution/cli/oc:501,556` | 同上 |
| 70 | GET、HEAD `/bundle/{target}/manifest` | 取包清单 | 读 P8 | `distribution/cli/oc:519,558` | 同上 |
| 71 | POST `/v1/distribution/receipts` | 安装结果回执（target 仅 `claude-code`/`codex`；outcome 5 种）写入审计 | 写 #21 | 无调用方 | 同上 |

#### 通用路由（`http_api/routes.py`，来自骨架）

| # | 方法 路径 | 做什么 | 读写哪些对象 | 调用方 | 认证要求 |
|---|---|---|---|---|---|
| 72 | GET `/v1/plan` | 套餐状态（P1，不含能力清单） | 读 C18、C17 文件 | 无调用方 | 人路由 |
| 73 | GET `/v1/system/external-tools` | 外部工具（经 agentgateway 声明的绑定）的运行状态列表 | 读内存状态登记 | `frontend/workspace/src/query/system.api.ts:46` ← `system-surface.tsx` ExternalToolsSurface | 人路由 |
| 74 | GET `/v1/system/address` | 访问地址现状（P3）与 `can_change` | 读 P3 | `system.api.ts:47` ← `surfaces/system/instance-address.tsx` | 人路由 |
| 75 | POST `/v1/system/address` | 申请换地址（`public_host`、`acknowledge_mismatch`）：校验域名解析；只记录请求，监督进程随后重启；之后所有登录与 Agent 连接都要在新地址重做 | 写 P3 | `system.api.ts:48` ← `instance-address.tsx:36` | 人路由 + founder 或 `account.manage` |
| 76 | GET `/v1/system/update` | 更新状态（P4）与 `can_update` | 读 P4 | `system.api.ts:51` ← `surfaces/system/instance-update.tsx` | 人路由 |
| 77 | POST `/v1/system/update` | 写入「检查官方版本」标记文件 | 写 P4 | `system.api.ts:52` ← `instance-update.tsx:32` | 人路由 + founder 或 `account.manage` |
| 78 | POST `/v1/receipts` | 追加回执（同 MCP `audit/append`） | 写 #21 | `frontend/workspace/src/query/views/records.ts:86` | 人路由 |
| 79 | GET `/v1/receipts?limit=` | 最近的业务回执（≤500，排除账号安全类） | 读 #21 | `frontend/workspace/src/query/views/assemble.ts:103` | 人路由 + 租户级 read |
| 80 | GET `/v1/storage/health` | 存储健康回执（P5） | 读 P5 | `assemble.ts:104` | 人路由 |
| 81 | GET `/v1/operations/catalog` | 运维单元清单 + 健康（P6） | 读 P6 | `assemble.ts:105` | 人路由 + 租户级 read |
| 82 | GET `/v1/operations/status?owner_ref=` | 某 Role 名下的运维单元 | 读 P6 | 无调用方 | 同上 |
| 83 | GET `/v1/operations/resident-status?resident_id=` | 某常驻服务的自有单元与依赖 | 读 P6 | 无调用方（仅旧 `hermes/ui/legacy` 文本） | 同上 |
| 84 | GET `/v1/operations/validate` | 校验运维声明 | 读 P6 | 无调用方 | 同上 |

---

### T4 连接路径表

#### (a) 人登录桌面客户端，设备拿到凭据

| 步骤 | 谁做 | 调用的路由或页面 | 写入的数据对象 | 用户看到什么 |
|---|---|---|---|---|
| 1 | 人 | 在客户端点登录 | — | 客户端显示「等待浏览器」 |
| 2 | 客户端（主进程 `device-auth.cjs:136-205`） | 生成 verifier/challenge/state；在 `127.0.0.1:<随机端口>/oc-client/callback` 起临时监听（10 分钟超时）；用系统浏览器打开 `GET /v1/auth/client/start?redirect_uri&state&code_challenge&code_challenge_method=S256&device_label` | 客户端内存 | 浏览器被打开 |
| 3 | 服务端 | 校验参数，存设备登录流程；浏览器已有 `oc_session` → 跳步骤 7；否则 303 `/v1/auth/start?return_to=/v1/auth/client/approve?flow=…` | C11（内存） | 一闪而过 |
| 4 | 服务端 | `GET /v1/auth/start`：存浏览器登录流程，种绑定 Cookie，302 到官方站 `/api/home/identity-handoff?instance_id&state&nonce` | C11 | 官方站登录页 |
| 5 | 人 | 在官方站登录（官方站实现未核实） | — | 官方登录 |
| 6 | 服务端 | `GET /v1/auth/callback?state&handoff=ih1…`：校验绑定 Cookie、Ed25519 签名、实例/回调源/nonce → `authenticate_identity` → 种 `oc_session`（12 小时）→ 303 回同意页 | #3（首登 INSERT，否则 UPDATE）、#4（首登置 used）、#2（`last_login_at`）；Owner 首登另写 #14–#19 | 失败时回到同意页地址带 `auth_error`，服务端再把错误带回客户端 |
| 7 | 浏览器 | `GET /v1/auth/client/approve?flow=…` | — | 页面「允许这台电脑连接这台电脑上的 OC / 你的 OC？」，列出：连接到、这台电脑、登录账号、允许的范围；两个按钮「允许这台电脑」「不允许」 |
| 8 | 人 | 点「允许这台电脑」→ `POST /v1/auth/client/approve` | C11（一次性码，60 秒） | 浏览器被 303 到 `http://127.0.0.1:<端口>/oc-client/callback?code&state` |
| 9 | 客户端 | 回环监听收到 code，核对 state → `POST /v1/auth/client/exchange {code, code_verifier}` | — | — |
| 10 | 服务端 | 校验一次性码与 PKCE → `issue_credential(label=设备名, engine=client, kind=app_session)`：同名旧行先撤销，新行 90 天 | #5（1 行 `app_session`） | — |
| 11 | 客户端 | 把 token 存入系统密封存储；失败则立刻 `POST /v1/auth/client/revoke` | 客户端本地 | 浏览器页「这台电脑已连接 OC，可以关闭此页面」；客户端进入已登录 |
| 12 | 客户端 | 之后每个请求带 `Authorization: Bearer oc_app_session_…`；遇 401 先 `GET /v1/me` 确认再清本地登录（`main.cjs:343-351`） | — | — |
| 13 | 人（登出） | 客户端登出 → `POST /v1/auth/client/revoke` | #5 置 revoked | 回到未登录 |

合计：人要做 2–3 个动作（点登录 →（官方登录）→ 点允许）；涉及 6 个路由、3 段内存态、1 行凭据。

#### (b) Owner 认领一个全新的本地实例

| 步骤 | 谁做 | 调用的路由或页面 | 写入的数据对象 | 用户看到什么 |
|---|---|---|---|---|
| 1 | 客户端/安装器 | 原生命令 `create`（`deployment/native/control.py:160`），其中运行 `deployment.personal_owner_bootstrap`（`:100`） | #1 置 active（另激活 team、usage 两个库） | 安装进度 |
| 2 | 客户端/安装器 | 启动运行时；`status` 返回 `ready` 与 `ownerReady=false` | — | 「OC 已启动」 |
| 3 | 客户端（`policy.cjs:7`）或 Linux 安装器（`deployment/native/server.py:545`） | 原生命令 `owner-continue` → `owner_continue`（`control.py:693`）→ `pair_instance`（`pairing.py:380`）：生成实例密钥；向官方站 `POST /api/instances/registration-challenges`，再带签名 `POST /api/instances/claims` | C17 密钥文件；C16 `official-claim.json` | 返回 `waiting_for_owner`：`verificationUrl`（官方站 `/account#claim=XXXX-XXXX` 或 `/console#claim=…`）、`expiresAt`、`securityCode`（实例公钥指纹前 16 位，供人核对） |
| 4 | 人 | 在浏览器打开认领地址，在官方站登录并接受（官方站实现未核实） | 官方站侧 | 官方站认领页 |
| 5 | 客户端/安装器 | 反复调 `owner-continue` → `claim_status`（`pairing.py:570`）：带签名 `POST /api/instances/claims/{id}/exchange`；`pending`（2 秒后重试）或 `claimed`（返回 `plan_id=free` 与 Owner 的 `owner_id/email/display_name/issuer/subject`） | `official-binding.json`；删除 `official-claim.json` | 仍是等待，直到认领成功 |
| 6 | 服务端侧部署代码 | `complete_first_boot`（`first_boot.py:138`）：`refresh_activation` → 官方站 `POST /api/instances/{id}/activation` | C18 `activation-cache.json` | — |
| 7 | 部署代码 | `native_owner_identity`（`control.py:635`）起子进程跑 Account 命令行 `bootstrap-identity <owner_id> --email … --name … --ttl-days 7` → `bootstrap_identity_owner`（`users.py:585`） | #2 INSERT（role=owner、status=active、epoch=1、`full-collaborator`）；#4 INSERT（邮箱预授权，7 天） | — |
| 8 | 部署代码 | 写完成回执 | P2 `first-boot.json` | 返回 `ready_for_login` 与 `loginUrl`=`<origin>/v1/auth/start?return_to=/cockpit` |
| 9 | 人 | 首次登录（浏览器走 `/v1/auth/start`→官方→`/v1/auth/callback`；或客户端走 (a)） | #3 INSERT（把官方身份绑到本地 owner）；#4 置 used；经 `authorization_reconcile` → `bootstrap_owner_tenant`（`authorization/application/service.py:69`）：#14 置 active、#15、#19、#16（tenant + principal 两行）、#17（owner）、#18 | 进入工作台 |

注意：认领时官方站已返回 Owner 的 `issuer/subject`，但本地只按**邮箱**做 7 天预授权，真正的身份绑定推迟到步骤 9。`owner_continue` 在 `first-boot.json` 存在后直接返回（`control.py:709-713`），不会再补发预授权。

#### (c) Agent 用 MCP OAuth 接入并出现在名册

| 步骤 | 谁做 | 调用的路由或页面 | 写入的数据对象 | 用户看到什么 |
|---|---|---|---|---|
| 1 | 人 | 在工作台「Agent 与连接」页复制接入说明（前端自己拼：`setupUrl`、`mcpUrl`、命令、一句话，`dispatch.ts:142-156`），交给 Agent | — | 一句话 + 两条命令 |
| 2 | Agent（或人在终端） | `claude mcp add --transport http oc <origin>/mcp`，然后 `/mcp` 选 oc；或 `codex mcp add oc --url <origin>/mcp`，然后 `codex mcp login oc`（命令来自 `distribution/bundle/setup.py:64-79`）；Agent 也可先读 `GET /setup` 或 `GET /api/setup` | Agent 本地配置 | 终端输出 |
| 3 | Agent 的 MCP 客户端 | 访问 `/mcp` 得 401 → `GET /.well-known/oauth-protected-resource(/mcp)` → `GET /.well-known/oauth-authorization-server` | — | — |
| 4 | Agent 的 MCP 客户端 | `POST /oauth/register {client_name, redirect_uris, grant_types}` | #7（1 行，`client_id`=`oc_…`） | — |
| 5 | Agent 的 MCP 客户端 | 打开浏览器 `GET /oauth/authorize?client_id&redirect_uri&response_type=code&scope=oc:mcp&resource&code_challenge&code_challenge_method=S256&state` | — | 浏览器被打开 |
| 6 | 服务端 | 浏览器无 `oc_session` → 303 `/v1/auth/start?return_to=/oauth/authorize?…` → 官方登录 → `/v1/auth/callback` → 回到授权地址（即 (a) 的步骤 4–6） | #3 #2（登录）；C1 Cookie | 官方登录（已登录则跳过） |
| 7 | 浏览器 | 同意页 | — | 「授权访问 One Creator：**<client_name>** 请求通过 MCP 访问你的 OC。它只能使用 `oc:mcp`…」按钮「允许」「拒绝」 |
| 8 | 人 | 点「允许」→ `POST /oauth/authorize`（decision=approve） | #8（授权码，5 分钟） | 浏览器 303 到 Agent 的 `redirect_uri?code&state`（Agent 自己的完成页） |
| 9 | Agent 的 MCP 客户端 | `POST /oauth/token`（authorization_code + code_verifier + resource） | #8 置 consumed；#5 INSERT（`oauth_mcp`，label=`oauth-<hex>`，1 小时）；#9 INSERT（30 天） | — |
| 10 | 服务端（读时派生，不落库） | 名册：`_authorized_agents`（`bootstrap/services.py:715`）从 #5 取未撤销、30 天内签发的 `oauth_mcp` 行，按 `oauth_client_id` 归并，名字取 #7 的 `client_name` → 任务调度名册 `_connected_only`（`work/application/leases.py:1087`）显示为「未登记」的连接；客户端另用 `GET /v1/account/hands` 数 `oauth_mcp`/`hand` 行（`ConnectionApplication.tsx:255`） | 无 | 「Agent 与连接」里出现这个 Agent（种类、项目显示为未知） |
| 11 | Agent | 调 MCP Tool `work/claim/register-agent`（agent 种类、服务的项目） | `work_agent_presence`（Work 模块的表，不在本范围） | 名册显示种类与项目 |
| 12 | Agent 的 MCP 客户端（每小时） | `POST /oauth/token`（refresh_token） | #5 旧行 revoked + 新行；#9 旧行 revoked/rotated + 新行 | 无感 |
| 13 | 断开 | Agent 侧登出 → `POST /oauth/revoke`；人侧只有「撤销会话」（`POST /v1/account/accounts/revoke-sessions`，会同时断开所有设备和所有 Agent） | #5 #9；或 #2 的 epoch | 「Agent 与连接」页提示「请到『成员与凭证』撤销它的连接」（`surfaces/agent/agent-connections.tsx:80`），但没有对应的单个撤销界面（见 T5） |

合计：人要做 2 个动作（把说明交给 Agent → 浏览器点允许）；首次接入写 4 张表各 1 行；之后每小时 2 行。

#### (d) 程序凭据（hand）的签发与撤销

| 步骤 | 谁做 | 调用的路由或页面 | 写入的数据对象 | 用户看到什么 |
|---|---|---|---|---|
| **路径一：系统页「程序访问」** | | | | |
| 1 | 人 | 系统 → 连接 → 程序访问（`system-surface.tsx:193`），填连接名称，选客户端（Claude Code=`cc` / Codex=`codex` / 其他程序=`other`） | — | 表单 |
| 2 | 前端 | `POST /v1/account/hands {label, engine}`（`routes.ts:217`） | #5：同名旧 hand 先撤销，INSERT 新行（无过期） | 「<label> 的一次性配置，只显示这一次」：`curl -fsSL <origin>/oc \| OC_TOKEN=<token> sh`（选「其他程序」时后端因 engine 不在 `cc/codex/mcp/client` 内返回 422 `invalid_engine`） |
| 3 | 人 | 到目标机器执行该命令 → `GET /oc` 取脚本 → 脚本用 `OC_TOKEN` 取 `/bundle/*`（脚本细节未逐行核实） | 目标机器本地 | 终端输出 |
| 4 | 程序 | 之后带 `Bearer oc_hand_…` 调 `/mcp` | 读 #5 | 列表里一行：名称、客户端、最近使用（恒为空，`last_seen` 从不写）、状态 |
| 5 | 人 | 点撤销 → 确认 → `DELETE /v1/account/hands/{label}` | #5 置 revoked | 提示「已撤销；公网网关最多 60 秒后完全失效」（现架构下是立即失效，该网关已不存在） |
| **路径二：自动驾驶 / 本机托管（主路径）** | | | | |
| 1 | 人 | 自动化 → 机器「添加机器」，或客户端的托管按钮 | — | — |
| 2 | 前端/客户端主进程 | `POST /v1/account/autopilot/registrations` | #5 INSERT（`bootstrap`，`autopilot-reg-<hex>`，1 小时） | 安装命令：`curl -fsSL <官方>/autopilot/install.sh \| sh -s -- --oc <origin> --token <码>`（客户端托管时码不出进程） |
| 3 | 自动驾驶安装命令 | `POST /v1/account/autopilot/register`（Bearer=安装码，body `machine_ref`） | #5：安装码置 revoked；INSERT `hand`（`<机器>-autopilot`，engine=`mcp`） | 机器出现在列表 |
| 4 | 人 | 移除机器 → `POST /v1/work/machines/remove` → 再对返回的 label 逐个 `DELETE /v1/account/hands/hand/{label}` | Work 侧删除；**#5 不变（该 DELETE 恒 404）** | 工作台报「机器已移除，但部分访问授权未能撤销…」；客户端静默忽略 |
| **路径三：可选命令行（备用）** | | | | |
| 1 | 命令行/自动驾驶 `connect` | `POST /v1/account/device-authorizations` | #6 | 终端打印 `/link?request=XXXX-XXXX` |
| 2 | 人 | 打开 `/link`（`DeviceSetupApplication.tsx`）→ `GET` 再 `POST /v1/account/device-authorizations/{code}` | #6 置 approved | 页面显示 12 位一次性验证码，人把它贴回终端 |
| 3 | 命令行 | `POST /v1/account/device-authorizations/exchange` | #6 置 consumed；#5 INSERT `client` | — |
| 4 | 命令行 | 用 client 凭据 `POST /v1/account/hands {label: mcp-<hex>, engine: mcp}`（`mcp_registration.py:50`） | #5 INSERT `hand` | 接入完成 |
| 5 | 人 | `oc leave` → `DELETE /v1/account/credentials/{kind}/{label}`（`credential_lifecycle.py:53`） | #5 置 revoked | — |

---

### T5 发现

#### 一、连接不止「一个清楚的步骤」

| # | 发现 | 证据 |
|---|---|---|
| F1 | **同一件事（让设备/Agent/程序代表这个人）有 4 套互不相同的授权流程、7 种凭据。** ① 桌面设备：回环+PKCE，状态在内存；② Agent：标准 OAuth，状态在 3 张表；③ 备用：贴回验证码，状态在 `oc_account_device`；④ 自动驾驶：一次性安装码。各自实现了一遍 PKCE/一次性码/同意页 | `http_api/session/application.py:429-628`；`http_api/oauth.py:213-408`；`modules/account/adapters/device_authorizations.py:97-217`；`http_api/account.py:316-358`；`credentials.py:29` |
| F2 | **Agent 的凭据有两种且并存**：`oauth_mcp`（经同意、1 小时、随 epoch 失效）与 `hand`（永不过期、不受 epoch 影响、还能调一般 `/v1` 路由）。名册、路由器席位、自动化都要同时处理两种 | `credentials.py:224-246`；`bootstrap/authentication.py:48`；`bootstrap/services.py:785-798` |
| F3 | **人无法单独断开一个经 OAuth 接入的 Agent。** 自助撤销路由的可撤种类不含 `oauth_mcp`；成员凭据撤销路由只撤访问令牌、不动刷新令牌（Agent 一小时内自动拿到新令牌），且前端没有界面调用它；`oc_account_oauth_client.revoked` 没有任何代码置 1。唯一有效手段是「撤销会话」——同时踢掉所有设备与所有 Agent。界面文案却指向一个不存在的入口 | `http_api/account.py:446-448`；`modules/account/application/service.py:222-232`；`adapters/oauth.py:240-278`（刷新不看访问令牌状态）；`frontend/workspace/src/surfaces/agent/agent-connections.tsx:80`；`frontend/workspace/src/query/views/routes.ts:262,271`（只有封装） |
| F4 | **撤销自动驾驶机器的凭据走了一个不存在的路径**：前端与客户端调 `DELETE /v1/account/hands/hand/{label}`，后端把 `hand/<label>` 整体当 label，恒 404，hand 永久有效（且永不过期）。正确路径是 `/v1/account/hands/{label}` 或 `/v1/account/credentials/hand/{label}` | `frontend/workspace/src/query/agent.api.ts:25`；`frontend/client/host/main.cjs:381`；`http_api/account.py:428-437` |
| F5 | **设备同意页承诺「可随时在『账号与安全』里单独撤销这台电脑」，但没有任何界面调用对应路由**（`DELETE /v1/account/credentials/app_session/{label}` 无前端调用方） | `http_api/session/application.py:496`；`http_api/account.py:438-458` |
| F6 | **「程序访问」页的「其他程序」选项必然失败**：前端发 `engine: "other"`，后端只接受 `cc/codex/mcp/client` | `frontend/workspace/src/surfaces/system/system-surface.tsx:220`（ProgramAccessSurface 的 select）；`credentials.py:28,98` |
| F7 | **接入说明有两个来源**：服务端 `/api/setup`、`/setup` 生成一套命令；工作台又自己拼一套（只从 `/api/setup` 取 `autopilot` 段）。`/api/setup` 虽在 `connect.not_needed` 里声明不需要命令行/令牌，仍同时输出 `software`、`platforms`、`agents[].enroll_command`、`authorization`（设备授权路径）等备用路径字段 | `distribution/bundle/setup.py:96-114,209-231`；`frontend/workspace/src/query/views/dispatch.ts:142-156,193` |
| F8 | **安装脚本有 8 个地址**（`/oc`、`/oc.ps1`、`/oc-codex.ps1`、`/oc-mcp.ps1` 及各自的 `/v1/bootstrap/*` 别名），其中 `/oc-codex.ps1`、`/oc-mcp.ps1` 无调用方，仅文案称「兼容」 | `http_api/distribution.py:91-96,117-127`；`modules/distribution/application/service.py:61-62` |
| F9 | **Owner 认领后的身份绑定多绕一步**：官方站已给出 `issuer/subject`，本地却只写 7 天有效的邮箱预授权，等首次登录再绑定；而 `owner_continue` 在完成回执存在后不再补发。推断：若 Owner 7 天内未首次登录，会得到 `identity_not_linked`，产品内无补救入口（只能手动跑命令行 `identity-authorize`）。此为读代码推断，未实测 | `deployment/pairing.py:608-626`；`deployment/owner.py:15`；`deployment/native/control.py:709-713`；`modules/account/adapters/users.py:346-352` |
| F10 | 验证页地址的默认值写死为一个具体域名 `https://oc.enjoyapier.cloud/link`（原生运行时会覆盖为本机 `/link`，但非原生启动会落到这个值） | `http_api/account.py:241-244`；`http_api/distribution.py:112-115`；`deployment/native/services.py:129` |

#### 二、产品是单人的，但多成员体系完整存在

| # | 发现 | 证据 |
|---|---|---|
| F11 | 账号层：`role` 有 `member`，`status` 有 `invited`/`suspended`，上限 200 人，邀请、停用、最后一个 owner 保护、成员凭据查看/撤销 | `modules/account/domain/policies.py:16-18,50-62`；`adapters/users.py:181-248,511-530`；文件头仍写「single-tenant, multi-member deployment」`users.py:1-2` |
| F12 | 权限层整个模块（7 张表）：租户角色 4 种、项目角色 4 种、成员状态 4 种、10 种动作的角色矩阵、能力档位与覆盖、总版本号。单人时每个请求都要读这些表算出同一个答案（owner、全开） | `modules/authorization/adapters/sql_repository.py:16-92`；`domain/roles.py:6-33`；`application/service.py:199-230`；`bootstrap/live_access.py:24-45` |
| F13 | 对外入口：MCP 的 `account` Role 里 6 个成员管理 Tool；13 个 `/v1/account/accounts*`、`/v1/account/project-access/*` 路由；工作台的成员页（邀请、改角色、停用、能力开关、项目授权） | `capabilities/account/role.py:37-111`；`http_api/account.py:508-672`；`frontend/workspace/src/surfaces/system/system-surface.tsx:92-192` |
| F14 | 命令行也有成员入口：`identity-invite`、`identity-authorize`、`suspend`、`resume`、`kick`、`permissions-migration` | `adapters/users.py:695-788` |
| F15 | `/v1/me` 仍把人分成 `founder` / `partner` 两种 | `http_api/session/application.py:265` |

#### 三、重复与两份真相

| # | 发现 | 证据 |
|---|---|---|
| F16 | 权限目录有两份内容相同的拷贝（Account 版自称「Legacy… retained for migration compatibility」），MCP Tool 返回 Account 版，HTTP 在强制授权时返回 Authorization 版，字段名不同 | `modules/account/domain/permissions.py:1-6,42-73`；`modules/authorization/domain/capabilities.py:40-49,100-114`；`http_api/account.py:559-561` |
| F17 | 权限存两处：`oc_account_user.permission_profile/overrides/revision`（旧）与 `oc_capability_assignment`（新）。强制授权时 `set_account_permissions` 只写新表，旧列只在建用户时写一次并继续被读出展示 | `modules/account/application/service.py:193-216`；`adapters/users.py:147-156,461-508` |
| F18 | 8 项可开关能力里多数以已退役或更名的功能命名：`schedule.manage`（定时任务已退役，`retired_schemas.py:34-36`）、`automation.manage`（文案仍是 Runner）、`runtime.workbench`、`runtime.infrastructure`（Host）、`architecture.use`；另有已退役项 `assistant.use` | `capabilities.py:19,40-49` |
| F19 | MCP 的 `account` 10 个 Tool 与 `audit/append` 全部有等价 HTTP 路由，骨架显示无任何 Skill 引用；其中 `account-session-epoch` 在 MCP 上不做权限检查（HTTP 版要求 `account.manage` 才能查别人），`my-projects` 与 HTTP `/v1/account/projects` 口径不同 | `capabilities/account/role.py:21-34`；`application/service.py:123-138`；`http_api/account.py:673-682` |
| F20 | 会话 TTL 配置读取函数写了两份 | `http_api/account_session_config.py:1-29` 与 `modules/account/adapters/session_tokens.py:35-49` |

#### 四、已死或已退役但仍在的表与代码

| # | 发现 | 证据 |
|---|---|---|
| F21 | 骨架里的 4 张账号表（`oc_account_invite`、`oc_account_password_reset_request`、`oc_account_password_reset_grant`、`oc_account_bootstrap_grant`）在真实库里已被 account.v4 删除，只是建表语句还留在文件里 | `adapters/sql_store.py:34-37,54-70,87-100` |
| F22 | 4 张退役表无任何运行时读者：`oc_assistant_session_binding`、`hand_host_link`、`oc_schedule_authority`、`oc_schedule_ownership` | `bootstrap/retired_schemas.py:6-45,48-65` |
| F23 | `area`、`goal`、`focus` 三张表只被一次性迁移脚本读 | `platform/persistence/object_db.py:16-50`；`bootstrap/project_tree_cutover.py:189-199` |
| F24 | `oc_authorization_import` 只被离线迁移写，新装实例永远为空；配套的两个导入器同理 | `sql_repository.py:86-91`；`modules/authorization/adapters/legacy_import.py`、`project_import.py` |
| F25 | `oc_app/http_api/oidc/` 目录只剩 `__pycache__`（`provider.cpython-312.pyc`），无源文件、无 git 跟踪文件、无引用 | 目录列表；`git ls-files` 为 0 |
| F26 | 旧 Panel 登录交接仍在：`POST /v1/account/identity-session` + `identity_assertion.py`（文件头写「Panel -> Account」），无调用方；其密钥仍在每个实例生成并注入 | `http_api/account.py:177-206`；`http_api/identity_assertion.py:1-6`；`deployment/native/services.py:107` |
| F27 | 旧外露网关的准入接口仍在：`GET /admission`、`GET /v1/account/admission` 匿名返回全部有效凭据哈希与归属，无调用方 | `http_api/account.py:171-175`；`adapters/credentials.py:205-210` |
| F28 | 无调用方的签发路由：`POST /v1/bootstrap/sessions`、`POST /v1/account/architecture-credentials`；无调用方的读路由：`GET /v1/account/projects`、`GET /v1/account/session-epoch`、`GET /v1/account/accounts/permissions`、`GET /v1/plan`、`GET /v1/operations/status`、`/resident-status`、`/validate`、`POST /v1/distribution/receipts` | T3 #32 #36 #40 #55 #50 #72 #82–84 #71 |
| F29 | 旧令牌/模式兼容仍在：会话令牌 v1 仍被接受；`OC_AUTHORIZATION_ENFORCED=0` 回退模式（从令牌外补 founder/projects/permissions）；环境变量令牌校验器；浏览器会话的 `client_id` 仍叫 `oc-cockpit-panel` | `adapters/session_tokens.py:111,127-130,139-157,160`；`bootstrap/authentication.py:25-43,101-112` |
| F30 | 账号适配层里的迁移残留：`USERS_FILE="users.json"`、`PLATFORM_DIR`、`file_lock`（实为事务）、到处的 `selected`「legacy JSON target」参数、`configure_project_api`（只会抛错）、`reconcile_legacy`、`register_digest`/`register_provisioned`、`migration.py`、`permission_migration_report`、凭据的 `projects`/`migrated` 列 | `adapters/users.py:48-49,96-98,422-458`；`adapters/credentials.py:22-23,56-63,124-125,158-184,267-290`；`adapters/session_tokens.py:18-19`；`adapters/migration.py` |
| F31 | `oc_app/kernel/identity.py` 的 `Identifier`、`Revision` 在 `oc_app` 内无任何使用者 | `kernel/identity.py:8-28`（全仓 grep 为 0） |
| F32 | 身份管理的 3 个应用方法没有任何路由或 Tool：`authorize_account_identity`、`list_account_identities`、`unlink_account_identity`（解绑官方身份在产品里做不了） | `modules/account/application/service.py:103-121` |

#### 五、写了没人读、读了没人写

| # | 发现 | 证据 |
|---|---|---|
| F33 | 凭据的 `last_seen` 从不写入，但被 `/v1/account/hands` 返回、被名册当作「最近活跃」、被「程序访问」页显示为「最近使用」 | `adapters/sql_store.py:42`；`adapters/credentials.py:188`；`bootstrap/services.py:745,796`；`system-surface.tsx` 表头 |
| F34 | 账号安全类回执（邀请、停用、撤销会话、撤销凭据等，target 为 `cockpit://account/…`）会写入 `record`，但读取方法 `list_security_receipts` 没有路由也没有 Tool，`GET /v1/receipts` 又明确排除它们 | `modules/audit/application/service.py:24-37`；`adapters/objectdb_repository.py:42-56`；`bootstrap/services.py:866-885` |
| F35 | 套餐：运行时强制开启（`OC_PLAN_ENFORCED=1`）、后台每 60 秒向官方站刷新一次租约，但 `PlanAccess.decision()` 在 `oc_app` 内无任何调用方，`GET /v1/plan` 无前端调用方——套餐状态目前不限制任何东西，也不展示在任何地方 | `modules/plan/application/access.py:134-156`；`application/refresh.py:39-40,83-87`；`deployment/native/services.py:133`；`http_api/routes.py:32` |
| F36 | 凭据表与刷新令牌表只增不删，而每次带 Bearer 的请求都把凭据表整表读出再逐行比对；每个 OAuth Agent 每小时各新增 1 行（一年约 8700 行/Agent）。行数与每请求开销会随时间线性增长 | `adapters/credentials.py:56-59,213-217,261-264`；`adapters/oauth.py:240-278` |
| F37 | `/v1/auth/logout` 只清 Cookie：被复制走的会话令牌在 12 小时内仍有效（要失效只能 epoch+1） | `http_api/session/application.py:422-425` |
| F38 | Operations 三件套（声明 YAML、`ops/.state/health.json`、4 个路由）描述的是研发团队自己的机器与服务（如按端口识别 socat 桥），不是用户这个 OC 的状态；健康回执文件在检出里不存在，目录恒为 `unknown` | `modules/operations/adapters/declarations.py:36-69`；`adapters/health_projection.py:23-24,40-51` |
| F39 | `DistributionAPI.setup_guide` 的接口声明比实现多一个参数（`runtime_url`）；分发回执只接受 `claude-code`、`codex` 两个目标 | `modules/distribution/api/facade.py:9`；`application/service.py:37`；`domain/policies.py:13` |

---
