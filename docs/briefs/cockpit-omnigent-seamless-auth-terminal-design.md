# Cockpit × Omnigent 无感登录终态设计

> 状态：首期 Gate A/B 已完成 repo 实现；生产切换、Gate C 撤销闭环待执行
>
> 日期：2026-09-01
>
> 基线：`master@3d1dac89`
>
> 产品裁决：**操作极简，确保权限安全。** Omnigent 被包含在 Cockpit 内，用户只登录一次，不再经历一个可见的 Omnigent 登录流程；但 Omnigent 仍保留独立 Session/terminal/files ACL，不因“无感”而取消授权。

---

## 0. 结论

终态不是“删除 Omnigent 登录”，而是把两套可见登录合并为一次统一身份登录：

- 一个统一身份提供方（IdP），Cockpit 和 Omnigent 是两个独立 OIDC Client；
- 用户只在进入 OC 时完成一次身份验证；
- Cockpit 和 Omnigent 各自持有 host-only、HttpOnly Session Cookie，不共享 Cookie，不互传密码；
- Cockpit 负责 OC 账号状态、Founder/Partner 角色和 Project membership；
- Omnigent 负责其原生 Session、terminal、files、approval、sharing ACL；
- 两边用 IdP 的不可变 `sub` 建立显式映射，禁止用 email、display name 或用户名做长期身份主键；
- 第一次进入 Workbench 时允许一次自动的顶层 OIDC handoff，但不要求用户输入第二次密码、点击“独立打开”或理解 iframe/cookie；
- 停用账号、踢下线和登出必须同时作用于 Cockpit 与 Omnigent，并能终止已有 WebSocket/Session 控制连接；
- Host、Runner、自动 Flow 继续使用独立的 device/workload credential，绝不借用人的浏览器 Session。

一句话：**用户感知一个账号、一次登录；系统内部保留两个独立的安全执行点。**

### 0.1 本期落地形态

两个月、三人协作阶段不额外部署通用 IdP。Cockpit Panel 先作为**只服务一个预登记 Omnigent Client 的最小 OIDC issuer**，把现有 OC Account Session 转换为 Omnigent 可验证的 OIDC 身份：

- OC 现有 onboarding、用户名/密码和 Account Session 保持不变；用户只在 OC 登录；
- Omnigent 使用其原生 OIDC `/auth/login`、callback、JWKS 校验和 HttpOnly Session；
- issuer 只接受一个精确 `client_id`、一个精确 HTTPS callback，并强制 Authorization Code + PKCE S256、`state`、60 秒单次 code；
- OIDC `sub` 从稳定 OC Account ID 派生，email 仅作为 Omnigent 当前 claim adapter 所需的内部别名，不作为 OC 授权主键；
- 浏览器通过固定、无参数的 `/auth/oc-complete` 回到 Cockpit；原执行台 deep-link 仅保存在当前标签页 `sessionStorage`，并在恢复前校验为同源 execution 路由；
- logout 先撤销 OC Session，再顶层访问 Omnigent `/auth/logout` 清除其 host-only cookie；
- terminal/files/WS/SSE 继续由浏览器直连 Omnigent，Cockpit 不代理数据面。

这是兼容现状的首期实现，不是永久取代企业 IdP。未来接入通用 IdP 时，Cockpit 和 Omnigent 可改为同一外部 IdP 的两个 Client；稳定 OC Account ID 与权限 authority 不变。

本期明确未宣称完成：

- 尚未在生产执行 Omnigent identity migration、切换 provider 或重启服务；
- Omnigent 当前 human cookie 是有期限的签名 Session，不能在 OC suspend 后 60 秒内主动断开既有 HTTP/WS；本期把 TTL 收紧为 1 小时，Gate C 仍需上游增加 epoch/back-channel/disconnect；
- OC 业务数据继续采用已确定的 `shared-team-v1`；Omnigent 历史 Session 的全员共享/细粒度数据 ACL 不在本期登录改动中，不能用 OIDC 登录成功冒充数据授权已经完成。

---

## 1. 衡量标准

### 1.1 操作极简

终态必须满足：

1. 用户打开 Cockpit，未登录时只看到一个登录入口。
2. 登录成功后进入 OC；点击“执行台”直接看到 Omnigent Workbench。
3. 首次使用、Session 过期和从业务对象打开 Session deep link 时，都不要求再次输入凭据。
4. 用户不需要知道 Cockpit 与 Omnigent 是两个 origin，也不需要先“独立打开”。
5. 登出只执行一次；重新进入也只有一次登录。
6. 手机和桌面采用同一身份流程，不维护另一套移动端账号。

### 1.2 权限安全

终态必须满足：

1. 身份验证统一不等于权限合并。每个系统只裁决自己拥有的资源。
2. Partner 不得因为能打开 iframe 就获得 Founder 或 Omnigent admin 权限。
3. 未授权 Session/terminal/file 返回 404 或等价的不可枚举结果。
4. URL、query、fragment、`localStorage`、前端构建变量、prompt 和普通 Session env 中不得出现 bearer/token。
5. 账号停用或撤销后，所有浏览器与活动连接在明确 SLA 内失效，目标为不超过 60 秒。
6. 服务账号、Host、Runner 与人的身份分离，并可分别撤销、轮换和审计。
7. 紧急管理员是 break-glass 能力，默认不用于日常登录，使用必须有强认证和审计记录。

---

## 2. 当前状态与根因

实施前 Cockpit 与 Omnigent 是两个独立账号域：

| 项目 | Cockpit / OC Account | Omnigent |
|---|---|---|
| 登录方式 | 用户名 + 密码 | Omnigent 自身 accounts/OIDC 配置 |
| 浏览器 Session | `oc_session`，`SameSite=Strict`、HttpOnly | Omnigent 自身 host-only cookie |
| 用户与角色 | `owner/member`，映射 Founder/Partner | Omnigent user/admin 与资源 ACL |
| 资源授权 | OC Project membership 与各 Domain policy | Session/terminal/files/sharing ACL |
| 登出/撤销 | OC `session_epoch` | Omnigent 自身 Session 生命周期 |

Cockpit 当前通过跨 origin iframe 直连 Omnigent。`RuntimeWorkbench.tsx` 明确提示用户第一次需“独立打开”完成登录；`cockpit/DEPLOY.md` 也依赖 same-site 兄弟域和 Omnigent `SameSite=Lax` cookie。这是 Pilot 可用方案，但不符合终态：

- 用户感知两套登录；
- iframe 内 OIDC 可能被 IdP 的 `frame-ancestors`、第三方 Cookie 和浏览器隐私策略阻断；
- Cockpit 登出不会天然清除 Omnigent Session；
- OC 账号停用不一定终止 Omnigent 已建立的浏览器和 WebSocket Session；
- 两套用户名若靠人工维护，会发生错绑、重名和权限漂移。

问题不在 iframe 本身，而在**没有统一身份协议和联动的 Session 生命周期**。

---

## 3. 目标身份与权限模型

### 3.1 四种身份必须分开

| 身份 | 用途 | 凭据 | Authority |
|---|---|---|---|
| Human identity | Founder/Partner 登录 | IdP 登录 + 两个 RP Session | IdP 认证；OC/Omnigent 各自授权 |
| OC Hand | Claude Code/Codex/Hermes 代表某人调用 OC | OC 可撤销 bearer | OC Account |
| Omnigent Host/device | Host daemon 配对和续期 | Omnigent device grant | Omnigent |
| Workload/Runner | 自动 Flow 创建或控制 Session | scoped workload credential | Omnigent + OC Runtime Role |

不得把 Human Session 复制给 Host/Runner，也不得把 OC Hand token 当作 Omnigent 登录凭据。

### 3.2 统一身份主键

IdP 为每个人产生不可变 `sub`。OC 保存：

```text
oc_account.id              # OC 内部稳定账号 id
oc_account.identity_sub    # IdP immutable subject，唯一
oc_account.role            # owner/member
oc_account.status          # invited/active/suspended
```

Omnigent 保存或 JIT 创建：

```text
omnigent_user.identity_sub # 同一个 IdP subject，唯一
omnigent_user.local_id     # Omnigent 内部 id
omnigent_user.role/ACL     # Omnigent 自己的权限
```

映射规则：

- `identity_sub` 唯一且激活后不可被普通管理操作替换；
- email 和用户名只用于展示/通知；修改它们不改变资源所有权；
- 未找到映射时 fail closed；只有经过邀请并处于 active 的 OC Account 才可首次 JIT provision；
- Founder 可映射为 Omnigent admin，但这是显式 entitlement，不从名称 `founder` 猜测；
- Partner 默认是 Omnigent 普通用户，只能访问自己拥有或被分享的 Session。

### 3.3 Authority 不合并

| 决策 | 最终裁决方 |
|---|---|
| 能否登录、MFA、IdP Session | IdP |
| OC 账号是否 active、是否 Founder | OC Account |
| 可见哪些 OC Project/Goal/Work/Memory | 对应 OC Domain policy |
| 可见/控制哪些 Omnigent Session/terminal/files | Omnigent ACL |
| OC 是否可自动创建/绑定一个 Session | OC Runtime Role + Omnigent API |
| Host 是否可信、device grant 是否有效 | Omnigent |

Cockpit 可以向用户呈现统一体验，但不能成为 Omnigent terminal/file 流量代理，也不能以 UI 过滤代替 Omnigent ACL。

---

## 4. 浏览器 E2E 流程

### 4.1 首次登录 Cockpit

```text
Browser -> Cockpit
        -> 302 IdP /authorize (OIDC Authorization Code + PKCE)
        -> 用户完成一次登录/MFA
        -> Cockpit callback 校验 state/nonce/code_verifier
        -> 查询 OC Account(identity_sub)
        -> active: 建立 Cockpit host-only Session
        -> invited/unmapped/suspended: fail closed，显示单一可行动错误
```

密码只交给 IdP。Cockpit 不把 IdP access token交给浏览器应用代码，也不把它转发给 Omnigent。

### 4.2 第一次进入 Workbench

不能依赖 iframe 自己完成 IdP 登录。可靠流程采用**自动顶层 handoff**：

```text
Cockpit /workbench?session=<opaque-id>
  -> 后端发现本浏览器尚未建立 Omnigent RP Session
  -> 保存 server-side return state（目标 Cockpit deep link、一次性 nonce、短 TTL）
  -> Browser 顶层跳转 Omnigent /auth/login
  -> Omnigent 顶层发起 OIDC Authorization Code + PKCE
  -> IdP 已有登录 Session，因此通常无界面立即返回
  -> Omnigent 建立自己的 host-only Session Cookie
  -> 跳回 Cockpit 的一次性 return endpoint
  -> 恢复原 Workbench deep link
  -> iframe 直接加载目标 Omnigent Session
```

这是一次自动页面往返，不是第二次登录。选择顶层跳转而非 popup，是因为 popup 易被拦截，iframe OIDC 又受 Cookie 和防嵌入策略影响。

return state 必须：

- 保存在服务端或采用加密且一次性的 state；
- 只允许预登记的 Cockpit origin 和内部相对路径；
- 5 分钟内过期，使用一次即销毁；
- Session id 只作为不透明资源 id，不能携带任何凭据；
- 防止 open redirect、login CSRF 和 deep-link substitution。

### 4.3 日常进入与过期恢复

- 两边 Session 均有效：iframe 直接加载，零跳转。
- Cockpit Session 失效：回统一 IdP；完成后恢复当前 OC URL。
- 只有 Omnigent Session 失效：自动执行顶层 handoff，再恢复同一个 Workbench Session。
- 用户无权限：Omnigent 返回不可枚举结果；Cockpit 显示“现场不可用”，不能擅自扩大共享权限。
- IdP Session 也失效：显示同一个统一登录页，不出现“Omnigent 登录”品牌分叉。

### 4.4 登出

一次 Cockpit“退出”触发：

1. 清除 Cockpit RP Session；
2. 发起 OIDC RP-Initiated Logout 或统一登出协调；
3. 使 Omnigent RP Session 进入撤销状态并清除其 Cookie；
4. 终止该 principal 的活动 Workbench WebSocket/control connection；
5. 返回统一登录入口。

若 Omnigent 暂不支持可靠 back-channel logout，不能把“清 Cookie”当作完成；必须补充可撤销 Session/epoch 检查。

---

## 5. Session、撤销与活动连接

### 5.1 Session 规则

- Cockpit 与 Omnigent Cookie 都必须是 `Secure; HttpOnly`、host-only；
- 不设置共享父域 Cookie；
- OIDC 使用 Authorization Code + PKCE、严格 redirect URI、`state`、`nonce`；
- 访问令牌只留在各自服务端；
- Session rotation 覆盖登录、权限提升和敏感账号变更；
- 两个 RP 的绝对 TTL、idle TTL 和 remember-me 策略由统一安全策略管理。

### 5.2 撤销 SLA

当前 OC Account 已有 `session_epoch`，校验时读取 active 状态、role 和 epoch。终态把同类能力扩展到 Omnigent human Session：

- suspend/kick/password or MFA reset/role downgrade 产生 identity revocation event；
- Cockpit 与 Omnigent 更新本地 epoch 或 revocation record；
- HTTP 请求每次校验，或使用最长 60 秒的安全缓存；
- WebSocket 在建立时校验，并至少每 60 秒重新校验或接收主动 disconnect；
- 撤销后已打开 terminal 不得继续发送控制指令；
- event 传递失败时 fail closed，不允许无限依赖旧 JWT 到自然过期。

仅验证 JWT 签名和 `exp` 不满足账号即时停用要求。

### 5.3 Break-glass

- 单独的 Omnigent emergency admin，不嵌入 Cockpit 日常流程；
- 强制硬件 MFA/等价强认证；
- 凭据不进入共享密码管理脚本、容器环境日志或前端配置；
- 每次使用产生告警和审计；
- 定期验证、轮换，平时无活动 Session。

---

## 6. 授权同步与资源所有权

身份统一后仍可能权限漂移，因此同步只传递最小 entitlement：

| OC 事实 | Omnigent 动作 |
|---|---|
| Account active + identity_sub | 允许 JIT provision / 登录 |
| Account suspended | 禁止新登录，撤销 RP Session，断开活动连接 |
| owner | 可授予显式 Omnigent admin entitlement |
| member | 普通 Omnigent user；不自动拥有全局 Session 读取权 |
| Project membership | 不直接等价于所有 Omnigent Session 共享；仅由受管 binding policy 创建明确 ACL |
| Managed Session binding | Runtime Role 创建时写 owner、必要的协作者 ACL 和业务引用 |

人工 ad-hoc Session 默认 owner-only。自动 Session 的访问者由 Runtime Role 根据 authoritative binding policy 编译，Omnigent 最终执行 ACL。删除 OC binding 不应删除 Omnigent 原始 Session；应按生命周期策略撤销访问或归档，并保留审计。

---

## 7. 前端终态

删除当前这类用户可见补救：

- “首次使用或登录循环时，请先独立打开完成登录”；
- 把“独立打开”作为认证步骤；
- 独立的 Omnigent 用户名/密码表单；
- iframe 登录错误由用户自行判断。

保留“独立打开”作为布局/故障 fallback，但它与认证无关。正常状态只有：

- 正在连接执行现场；
- 执行现场已打开；
- 无权访问/Session 不存在；
- 统一登录已过期，正在恢复；
- 服务暂不可达。

深链必须在所有自动登录和错误恢复后保持 `session/project/task/origin/lane` 上下文。

---

## 8. 改动范围与大小

### 8.1 必需改动

| 区域 | 改动 | 量级 |
|---|---|---|
| 统一 IdP | 建立 OIDC Client、MFA、invite/identity lifecycle | M |
| OC Account | 增加 immutable `identity_sub` 映射、OIDC callback/JIT gate、迁移现有 Founder | M |
| Cockpit Panel | 用 OIDC 替换本地密码登录、统一 logout、return state/deep-link 恢复 | M |
| Cockpit Web | 删除二次登录提示，增加自动 handoff 状态 | S |
| Omnigent | 配置共享 OIDC、claim mapping、普通用户/admin entitlement | S–M |
| Omnigent Session 撤销 | 若上游 human cookie 仍仅校验签名/到期，补 epoch/back-channel/WS disconnect | M，可能需 upstream 贡献 |
| ACL/binding | 显式 OC principal ↔ Omnigent user 映射；受管 Session 写 owner/share ACL | M |
| 运维与审计 | key rotation、break-glass、撤销监控、E2E 安全测试 | M |

### 8.2 不需要改动

- 不重写 Omnigent Workbench；
- 不让 OC App 代理 terminal/files/transcript/WS；
- 不共享数据库、Cookie、密码 hash 或 bearer；
- 不迁移 Omnigent Session 数据模型；
- 不改变 Host/Runner 的 device credential 模型；
- 不为移动端另造账号体系。

单看“去掉第二次登录”是中等改动；若连同整个 OC Account authority 一次重构，则会升级为大改动。正确拆法是先建立统一协议与撤销闭环，再决定 OC 账号域的内部重构。

---

## 9. 分阶段落地

### Gate A：身份映射成立（repo complete，production cutover pending）

- 选定/部署 IdP；
- Cockpit 与 Omnigent 注册独立 OIDC Client；
- 现有 Founder 绑定 immutable `sub`；
- Partner invitation 能产生唯一映射；
- 未映射用户 fail closed。

### Gate B：零操作进入 Workbench（repo complete，production cutover pending）

- Cockpit OIDC 登录；
- Omnigent OIDC；
- 自动顶层 handoff；
- deep-link 恢复；
- 删除首次“独立打开登录”提示。

### Gate C：撤销闭环（pending upstream/integration）

- 单次 logout 清理两个 RP；
- suspend/kick 在 60 秒内使两边 HTTP 与 WebSocket 失效；
- role downgrade 与 ACL 回收可验证；
- event 失败有监控且 fail closed。

### Gate D：生产安全（部分自动化门禁已完成，生产演练 pending）

- Founder/Partner/未授权 Session E2E；
- CSRF、open redirect、token leakage、Cookie scope、CSP/frame-src 检查；
- Host/Runner 凭据与 human Session 分离验证；
- break-glass 演练和审计验证。

---

## 10. 验收标准

1. 新 Partner 从邀请到进入 Cockpit 只设置/使用一套身份凭据。
2. 登录后第一次点击执行台，不需输入第二次密码或点击独立窗口，最终打开正确 Session。
3. Founder 与 Partner 使用同一登录流程，但 Partner 无法访问 Founder-only OC 能力或未分享的 Omnigent Session。
4. 刷新、手机访问、Cookie 到期后自动恢复原 deep link。
5. 一次退出后，Cockpit 与 Omnigent 页面都不能继续操作。
6. suspend/kick 后 60 秒内，旧 Cockpit 请求、旧 Omnigent HTTP 和已有 WebSocket 控制全部失败。
7. 网络 trace、浏览器存储和 URL 中没有 OC/Omnigent bearer。
8. Omnigent 不可达不影响 OC 业务权限；OC 不可达时 Omnigent 只允许其 ACL 已授权的 runtime-local 操作。
9. Host/Runner 不因用户浏览器登出而失去其独立 workload identity，但账号撤销策略可单独回收相关自动权限。

---

## 11. 关联现有设计

本设计细化并取代 `omnigent-runtime-plane-detailed-design.md` §9.3 中“生产优先共享 OIDC”的一句原则，但不改变其中两条既有边界：

1. Workbench 浏览器流量仍直达 Omnigent origin，不经 OC App；
2. Omnigent ACL 管运行资源，OC Domain policy 管业务资源。
