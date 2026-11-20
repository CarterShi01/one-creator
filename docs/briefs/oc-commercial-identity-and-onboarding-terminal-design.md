# OC 商业化身份、中心认领与全链路 Onboarding 终局设计

Status: reviewed and implemented in source (2026-11-20); real-machine acceptance and deployment pending — see §21 and
[the handoff](oc-commercial-identity-onboarding-handoff.md). Decision record:
[ADR 0162](../adr/0162-one-account-four-authorizations-and-no-declared-sign-in.md).

Date: 2026-11-20

Owners: product / Official Home / private OC Account / native Client

Related:

- [OC 可商业化终态：两种部署，官方只管账户](oc-commercial-end-state-design.md)
- [本机产品、账户与私有实例](../design/50-delivery/local-first-personal-product.md)
- [OC desktop-first entry](oc-desktop-first-entry-product-design.md)
- [WorkOS AuthKit cutover](../runbooks/workos-authkit-cutover.md)

## 0. 本文裁决

OC 对用户只有一个账号，但“证明人是谁”“证明一个中心 OC 属于谁”“允许一台电脑访问某个
OC”“允许一个 Agent 做什么”是四种不同授权，不能合并成一个万能 token。

终局产品必须做到：

1. 用户只感知一个 **OC 账号**；官方身份、私有实例成员和内部凭据不被包装成多个账号。
2. 新安装的 Client 不再以“先打开官网、再由用户点击我已登录”为入口。登录必须由一个真实动作触发，
   并以服务端验证成功为完成依据。
3. 创建中心 OC 时执行一次 **Owner 认领**；绑定 Account、Instance ID 和实例公钥。
4. 一台 Windows/Mac 第一次连接某个 OC 时执行一次 **设备授权**；使用系统浏览器、PKCE 和
   `127.0.0.1` 回环回调，正常路径不手工粘贴 code。
5. Claude、Copilot 等 Agent 继续使用 **浏览器审批 + 一次性验证码粘贴**。这不是人的登录，不能删除。
6. 内测码只保护官网/下载入口；安装包机器码只属于发行与许可；二者都不得进入人、设备或 Agent 登录。
7. 已认领、已授权的私有 OC 在 Official Home 暂时不可用时继续工作；只有新登录、新认领、
   新设备授权、套餐变化等控制面动作暂时不可用。

一句话产品合同：

> 账号登录证明“你是谁”；Owner 认领证明“这个 OC 是你的”；设备授权证明“允许这台电脑访问”；
> Agent 授权证明“允许这个 Agent 做什么”。

## 1. 为什么现在必须统一设计

当前代码已经有正确的底层原语，但入口编排产生了断层：

- Official Home 已有 WorkOS 登录、官方 Account、实例 claim、签名 handoff 和 activation。
- 私有 OC 已有浏览器会话、Owner 身份映射和 Client device authorization。
- Native Client 已有 `state + PKCE + 127.0.0.1 callback`，设备凭据由 OS 安全存储保管。
- Agent 已有人工审批和一次性验证码交换。
- 但 Client 第一屏的“我已登录，继续”只写本地标记，不验证官网登录结果；登录失败仍能显示完成。
- 创建本机 OC 后，Client 仍依赖用户点击“我已确认”推动 Owner claim，虽然底层已经能够轮询。
- Official Home 的 `/api/auth/callback` 把大多数错误压成 `sign_in_failed`，缺少安全的阶段日志。

2026-11-20 的真实失败进一步证明了问题：WorkOS 记录
`authentication.oauth_succeeded`，但 Official Home 的 Node `fetch` 在向 WorkOS 换码时因网络地址族
自动选择超时，没有生成 `session.created`；Client 的假确认又把失败掩盖成第一步已完成。

因此本轮不是修一个按钮，而是把现有原语收敛成一个可恢复、可诊断、可长期维护的商业 onboarding。

## 2. 产品对象和 authority

```text
                         OC 官方 Account / Home
                 身份、实例目录、Plan、activation authority
                                      |
                   +------------------+------------------+
                   |                  |                  |
             Owner claim       Plan activation      Account recovery
                   |
                   v
             私有中心 OC Instance
       私有 Account、成员、Project、业务数据与授权
                   |
        +----------+-----------+
        |                      |
  Windows/Mac Client      Claude/Copilot Agent
  per-device app_session  per-Agent credential
  browser auto callback   approval + pasted code
```

| 对象 | Authority | 持有 | 明确不持有 |
| --- | --- | --- | --- |
| WorkOS | 外部人类身份 | Google/邮箱认证、上游会话 | 私有 OC 数据和权限 |
| Official Home | 官方账号与商业关系 | Account、Instance registry、claim、Plan、activation signing | Project、消息、文件、Agent token |
| Private Instance Account | 一个私有 OC 的访问决定 | Owner/成员映射、浏览器和设备会话、Agent credential | WorkOS secret、其他实例权限 |
| Native Client | 当前设备 | 选择的实例地址、设备凭据、UI/runtime 状态 | Google/WorkOS token、Agent token |
| Agent | 当前 Agent principal | 自己的最小权限凭据 | 人类会话、Owner claim、其他 Agent 权限 |

用户界面可以统一称为“OC 账号”，但实现不得复用不同 authority 的 bearer credential。

## 3. 不变量

### 3.1 一个可见账号，不是一个万能凭据

- 用户不创建“官网账号”和“中心 OC 账号”两套密码。
- 私有实例仍保存自己的成员、角色、撤销和会话记录。
- 私有实例把官方 `issuer + subject` 映射到本地 Account；不能只凭未验证邮箱自动成为 Owner。
- Official Home session 不能直接读取任意私有实例。
- 一个实例的设备凭据不能访问另一个实例。
- Agent credential 不能升级为人的 session 或设备 credential。

### 3.2 外部浏览器是人类认证面

Windows/Mac 原生登录必须使用系统浏览器，不使用嵌入式账号密码表单。原生应用采用授权码、PKCE、
精确 loopback callback、短期单次 code；端口只在等待回调时监听，回调后立即关闭。

### 3.3 私有数据路径不经过官方

Official Home 只参与身份 handoff、实例登记、Plan 和 activation。Client 与中心 OC 的日常业务请求直接
到该中心 OC；Project、消息、文件、Agent 调用和备份都不经过 Official Home。

### 3.4 控制面不可用不等于私有 OC 停机

- 已签发且未撤销的浏览器、Client 和 Agent credential 继续按自身有效期工作。
- Free 基础能力不是远程 kill switch。
- 新 Owner claim、新人登录、新设备授权、成员邀请接受和套餐变化可以明确显示“官方服务暂时不可用”。
- 不能在 Official Home 故障时退回本地共享密码或跳过身份验证。

## 4. 统一的用户旅程

### 4.1 官网获取

```text
官网 -> 选择 Windows/Mac/Linux -> 下载并校验 -> 安装/启动
```

- 内测期间，预览码只作用于官网与受保护下载入口。
- 安装后的 OC Client 和私有 Instance 不读取、复制或刷新预览 Cookie。
- 正式发布移除预览 gate，不改变产品认证协议。
- 下载许可/机器码属于 Distribution，不证明用户身份，也不授予实例访问。

### 4.2 Native Client 第一个页面

删除当前强制的独立“先登录你的 OC 账户”阶段。新入口只呈现真实意图：

```text
欢迎使用 OC

[在这台电脑创建 OC]
[连接我的 OC]

高级：输入一个 OC 地址
```

- “在这台电脑创建 OC”先建立本地 runtime，然后在 Owner claim 这一真实动作中登录。
- “连接我的 OC”打开 Official Home 的实例选择；选择后通过安全 app link 返回 Client，再启动目标实例的
  设备授权。
- “输入一个 OC 地址”先进行无凭据的产品/兼容性探测，再启动该实例的设备授权。
- 官网、账户页或邀请入口可以通过已支持的 `contextoctopus://connect?origin=<https-origin>` 预填地址；
  Client 仍需显示目标并让用户提交，链接本身不授予权限。

Client 不得用 localStorage、按钮点击、浏览器窗口是否打开或用户口头声明作为登录成功证据。

### 4.3 创建本地中心 OC

目标体验：

```text
选择“在这台电脑创建 OC”
 -> runtime 预检与建立
 -> 系统浏览器登录（已有会话则复用）
 -> “认领这个 OC，并允许当前电脑连接”
 -> Client 自动完成 Owner、activation 和设备授权
 -> Workspace
```

后端仍保留 Owner claim 与 device grant 两个 authority 记录。终局 UX 可以把同机创建者的一次确认编排成
一个连续页面；实现阶段如果先复用两个审批页，也必须自动衔接、不得再次要求 Google 登录、不得要求用户回到
Client 点击“我已确认”。

### 4.4 创建 Linux 私有云中心 OC

目标体验：

```text
服务器执行官方安装命令
 -> runtime 启动并完成 HTTPS/health
 -> 终端显示一次性认领 URL（可附二维码和短码）
 -> 用户在自己的日常电脑浏览器打开
 -> 登录 OC 账号并确认 Owner claim
 -> Linux 安装器自动轮询并完成本地 Owner/activation
 -> 显示 Ready、访问地址和“在 OC Client 中打开”
```

要求：

- 服务器终端不接收 Google 密码、官方 session、Client token 或预览码。
- 用户离开终端后，安装器可安全超时退出；`contextoctopus finish-setup` 必须幂等恢复。
- claim 接受后服务端自动推进，不要求用户在服务器上再次执行确认命令。
- Claim 页面显示实例名称、部署位置、访问地址、版本和公钥指纹前缀。
- Claim 超时后自动作废并生成新 claim；旧 claim 不能恢复权威。

### 4.5 Windows/Mac 首次连接已有中心 OC

```text
选择 Carter OC / 输入 HTTPS 地址
 -> GET /v1/server-info：确认 OC 产品和 API contract
 -> Client 打开 127.0.0.1 随机端口，生成 state + PKCE
 -> 系统浏览器打开 <OC>/v1/auth/client/start
 -> 复用官方/Google 浏览器登录态
 -> 浏览器显示“允许这台电脑连接 Carter OC”
 -> code + state 自动回到 loopback
 -> Client 交换 per-device app_session
 -> OS keychain/safeStorage 保存
 -> Workspace
```

这一步必须验证，但用户不应感知为“重新创建账号”：

1. HTTPS origin 和服务器产品/API contract 正确。
2. 官方 handoff 精确绑定 Instance ID、公钥指纹、callback origin 和 nonce。
3. 当前官方身份已映射为该私有实例的 Owner/成员。
4. 用户明确批准当前设备标签。
5. 设备 code 单次、短期、PKCE 绑定；设备凭据可独立撤销。

已有有效设备凭据时 Client 直接进入，不打开浏览器。设备凭据失效、撤销或实例 origin 改变时重新授权。

### 4.6 Agent 接入

Agent 验证码机制保留为产品正式合同：

```text
Workspace 生成一段接入指引
 -> 用户粘贴给同一段 Claude/Copilot 对话
 -> Agent 发起 OAuth/设备授权
 -> 浏览器显示 Agent、机器、目标 OC 和 scope
 -> 用户允许
 -> 页面仅此一次显示短期验证码
 -> 用户把验证码粘贴回发起请求的同一段对话
 -> Agent 交换自己的 credential
```

要求：

- 只保存验证码摘要；明文只显示一次。
- 验证码短期、单次使用、有限失败次数，重放必须失败。
- 最终 credential 绑定 Agent identity、机器标签、实例和 scope。
- Agent 不能得到 WorkOS、Official Home、浏览器或 Client device credential。
- Direct MCP OAuth 可在 Agent 支持时自动完成；验证码仍作为 CLI、SSH、跨机器和不支持自动回调的正式路径。
- 文案必须明确“把验证码交回同一段对话”，不能要求用户发送密码或 token。

### 4.7 日常启动

```text
打开 Client -> 读取所选实例和密封设备凭据 -> /v1/me + compatibility -> Workspace
```

- 不显示官网登录。
- 不要求预览码、机器码或 Owner claim。
- Official Home 暂时不可用不阻断已有私有设备会话。
- 账号、权限、实例或 credential epoch 改变时，丢弃旧缓存并重新读取，不跨身份复用数据。

## 5. 首次中心 OC 认领协议

当前 challenge/claim/exchange 的安全结构正确，必须保留并以产品状态机编排。

### 5.1 Instance identity

1. Instance 在自己的私有 config 中生成 Ed25519 key pair。
2. 私钥必须为 owner-only 文件，永不上传 Official Home、官网、Client 或备份服务。
3. Official Home 只接收公钥和 thumbprint。
4. Instance ID 与 key identity 是中心 OC 的稳定身份；域名/IP 是可变化的访问地址。
5. 迁移或恢复同一个中心 OC 时恢复相同 Instance ID、私钥和 binding；换硬件不自动产生新 Owner。

### 5.2 Challenge and proof of possession

1. Instance 请求短期 registration challenge。
2. Home 返回 challenge ID、nonce、过期时间和预期 thumbprint。
3. Instance 用私钥签名 challenge、实例元数据和 cockpit location。
4. Home 验证 proof 后创建 pending claim。
5. Home 返回：
   - 随机 `claim_id`；
   - 仅 Instance 保存的高熵 `claim_secret`；
   - 给人看的短 `human_code`；
   - 使用 URL fragment 的 claim path；
   - 有界过期时间。

### 5.3 Human review

- Claim preview 只有登录 Official Home 的 Account 才能接受。
- 接受动作必须有 CSRF/同源保护，不能由 GET 或图片请求触发。
- Home 原子写入 `ownerAccountId + instanceId + publicKeyThumbprint + primary + plan`。
- 同一 claim 只能归属一个 Account；一个已登记 Instance 不能再次 claim。
- Claim 页面不展示 `claim_secret`、Instance private key 或 activation token。

### 5.4 Instance exchange and private Owner

1. Instance 使用 `claim_secret + fresh nonce + requested_at + Ed25519 proof` 轮询 exchange。
2. pending 只返回有界 retry interval。
3. accepted 返回规范化 Owner identity 和 Plan；响应与 Instance ID 绑定。
4. Instance 原子保存 official binding，随后删除一次性 claim secret。
5. Instance 预授权精确的 verified identity 成为本地 Owner；不创建密码。
6. 首次官方 handoff 消费本地 identity claim，持久绑定 `issuer + subject`。
7. Instance 刷新并本地验证 activation；Free 无远程 kill switch，付费 lease 绑定 instance key。
8. 任一步中断后从已持久化状态幂等恢复，不重新绑定另一个 Account。

### 5.5 认领与机器码分离

安装包机器码/硬件许可不能充当 Instance identity：

- 账号归属绑定 Instance key，允许正式备份迁移。
- 硬件变更可以触发商业许可重新激活，但不改变 Owner。
- 拷贝 activation 文件到另一个 Instance 不能生效。
- 相同邮箱不能绕过 Instance key 和旧 Owner 重新认领。

## 6. 设备授权协议

Native Client 继续复用当前实例级 `/v1/auth/client/*`，不恢复一个可绕过私有实例的万能官方 token。

### 6.1 Start

- Client 监听 `127.0.0.1` 的 OS-assigned high port。
- 生成随机 state、PKCE verifier/challenge 和安全设备标签。
- 只接受精确 `http://127.0.0.1:<port>/oc-client/callback`。
- Browser 打开目标实例，不把 token、verifier 或 claim secret 放入 URL。

### 6.2 Human identity and approval

- 实例没有 browser session 时，走官方 signed identity handoff。
- Official Home 已登录时直接复用；只有会话缺失才进入 Google/邮箱。
- handoff 必须绑定 instance、instance key、origin、nonce、Account identity 和短 TTL。
- 实例解析本地成员关系后显示设备 label 与目标实例，用户确认。

### 6.3 Callback and exchange

- Browser 只把短期 single-use code 和原始 state 回给 loopback。
- Client 校验 state 后用 verifier 向原 origin 交换。
- Server 签发只属于该实例、该 Account、该设备 label 的 `app_session` credential。
- 凭据只进入 Electron main process 与 OS secure storage；renderer/localStorage 不可见。
- 日常 API 由 main process 附加 credential；页面不能任意代理到其他 origin。

### 6.4 Manual fallback

Windows/Mac GUI 的默认路径不显示 code。仅在以下场景提供标准的手工/device flow：

- loopback 被企业安全软件阻断；
- SSH、无桌面 Linux 或浏览器在另一台机器；
- 辅助技术明确选择跨设备完成。

Fallback 必须是单独、明确的入口，不能静默从安全回调降级为把长期 token 粘贴到输入框。

## 7. 状态机和用户可见状态

### 7.1 Account

```text
unknown -> browser_auth_pending -> authenticated
                     |-> cancelled
                     |-> expired
                     |-> failed(stage)
```

### 7.2 Instance

```text
not_created
 -> preparing
 -> ready_unclaimed
 -> claim_pending
 -> claimed_finishing
 -> ready

claim_pending -> claim_expired -> claim_pending(new)
claimed_finishing -> needs_attention -> claimed_finishing(retry)
```

接受 claim 后不得回到 `ready_unclaimed`。后续失败是“已归属但待完成”，不能允许另一个 Account 抢占。

### 7.3 Client device

```text
unconfigured
 -> target_selected
 -> server_verified
 -> browser_authorization_pending
 -> code_received
 -> credential_stored
 -> connected

connected -> credential_revoked -> browser_authorization_pending
connected -> origin_changed -> target_selected
```

### 7.4 Agent

```text
request_created -> human_approval_pending -> code_visible
 -> code_exchanged -> connected

request_created/code_visible -> expired
code_exchanged -> replay_rejected
connected -> revoked
```

UI 不得用一个模糊的 `unconfigured` 同时表示登录、实例、设备和 Agent 状态。诊断信息至少分别输出
`accountPhase`、`instancePhase`、`devicePhase`、`agentPhase`，并省略 secret/PII。

## 8. UI 合同

### 8.1 Client first run

- 删除 `oc.client.first-run.signed-in` 作为 authority。
- 旧版本留下的该 localStorage key 必须被忽略并可清理；它不能跳过任何服务端验证。
- “登录成功”只在真实 Account/Instance device exchange 成功后出现。
- 打开浏览器后显示等待、取消和重试，不显示“我已登录，继续”。
- 如果用户关闭浏览器或取消，旧连接/实例状态不改变。

### 8.2 Claim review

必须显示：

- Instance 名称；
- 本机/私有云 placement；
- 当前访问地址（如已知）；
- 版本；
- 公钥指纹前缀；
- claim 过期时间；
- “这只关联身份与套餐，不上传工作内容”。

按钮使用“认领这个 OC”或同机组合动作“认领并连接这台电脑”，不使用含糊的“继续”。

### 8.3 Device approval

必须显示：

- 目标 OC 名称与 HTTPS origin；
- 当前设备 label；
- 当前 Account；
- 将授予的范围（作为人的 Client，不是 Agent 和 Host）。

### 8.4 Account and security

官方 Account 展示名下 Instance、Plan 和安装状态；私有 OC 的“账号与安全”展示本实例的成员、Client
设备和 Agent。撤销动作按对象分开，不出现一个模糊的“退出所有东西”。

## 9. 恢复、迁移、撤销与 Owner 转移

### 9.1 Backup/restore

- 私有 Instance backup 必须包含 Instance ID、Instance private key、official binding 和本地 Owner mapping。
- Restore 验证 key thumbprint 与 binding 一致，不重新 claim。
- Home backup 不恢复 browser/device sessions。
- 恢复到新机器后商业 activation 可以重新刷新；Owner 不改变。

### 9.2 丢失 Instance key

丢失 key 不能仅凭相同域名或邮箱恢复原 Instance authority。恢复路径必须是：

- 从受保护备份恢复原 key；或
- Owner 在 Official Home 重新认证并进入独立 recovery/replace-instance 流程，明确废止旧 key；
- 高风险恢复记录审计事件，并使旧 activation 与 handoff 失效。

普通 onboarding 不实现静默 key replacement。

### 9.3 Owner transfer

Owner transfer 是独立高风险流程：旧 Owner 重新认证、选择目标已验证 Account、确认 Instance 和影响，
Official Home 更新 registry，Instance 通过签名 exchange 获取变化并更新本地 Owner。不能通过重新安装、改邮箱、
删除 Client 或购买套餐完成转移。

### 9.4 Revocation

- Client device：实例内独立 revoke；只影响该设备。
- Agent：实例内独立 revoke；只影响该 Agent。
- Official browser session：Home logout/revoke，不自动删除实例数据。
- Instance unlink/delete：要求 Owner 重新认证和实例 proof；不能由匿名 Client 发起。
- Account deletion：先展示名下 Instance 和恢复影响；私有数据不由官方远程删除。

## 10. 安全与可观测性

### 10.1 结构化阶段日志

Official Home、Instance 和 Native main process 必须记录不含 secret 的安全事件：

```text
event
flow_id / request_id
stage
result
public_error_code
upstream_status_class
duration_ms
timestamp
```

不得记录：authorization code、PKCE verifier、claim secret、session/device/Agent token、完整邮箱、预览码、
Cookie 或 WorkOS API key。

Official callback 至少区分：

- provider_authorization
- state_validation
- code_exchange_network
- code_exchange_response
- identity_validation
- home_account_persist
- cookie_issue
- redirect_complete

浏览器继续只接收 `cancelled / sign_in_expired / sign_in_failed` 等公开错误；内部日志保留安全阶段。

### 10.2 Dependency health

- Local liveness 不能把“无法访问 WorkOS”误报为完整可登录。
- 增加低频、无凭据泄漏的 upstream reachability/latency 监测或独立 synthetic login monitor。
- 当前生产 Node 网络地址族问题必须先修复；临时运行参数只能在真实换码与回归证据通过后发布。
- 上游不可用时 UI 明确区分“已有 OC 仍可使用”和“暂时不能新增登录”。

### 10.3 Standard protections

- 外部系统浏览器；禁止 embedded credential collector。
- Authorization Code + PKCE；禁止 implicit flow。
- 精确 state、nonce、issuer、audience、origin、instance/key binding。
- 单次 code、短 TTL、重放拒绝、有限流量和失败次数。
- Refresh credential 如存在，必须 rotation/reuse detection 或 sender-constrained。
- 所有敏感 mutation 均要求 POST、同源/CSRF 或机器签名 proof。

## 11. 与现有实现的关系

### 11.1 保留

- `official/identity/src/home/claim.ts` 的 challenge、proof、claim、accept、exchange。
- `deployment/pairing.py` 的 Instance key、私有 claim secret、binding 和 activation verify。
- `deployment/native/control.py::owner_continue` 的幂等推进语义。
- `oc_app/http_api/session/` 的 official handoff 与实例本地 Account mapping。
- `frontend/client/host/lib/device-auth.cjs` 的 loopback + PKCE + per-device credential。
- Agent 现有审批与一次性验证码交换。
- Official Home 与私有 Instance 的数据库和 authority 隔离。

### 11.2 删除/替换

- Client 的 `SIGNED_IN_KEY` authority 和“我已登录，继续”。
- 仅凭打开 `/account` 就把 onboarding 标为完成的逻辑。
- Owner claim 后由用户手工点击“我已确认”才能继续的主路径。
- 把所有 callback exception 压平且完全不记录阶段的实现。
- 任何让预览 Cookie、机器码或下载凭据进入产品登录的逻辑。

### 11.3 不恢复

- 不恢复嵌入式 Account WebContents。
- 不恢复一个可绕过私有 Instance membership 的万能官方 Client token。
- 不恢复本地共享密码、Client 输入 API token 或把 WorkOS token 存到 Client。
- 不删除 Agent 验证码流程。

## 12. API 与数据合同建议

实现者可以在不破坏上述 authority 的前提下调整具体 route 名称，但必须提供以下能力：

### 12.1 Official Home

- Account login start/callback/logout，带安全的阶段日志。
- Claim challenge/register/exchange（机器签名）。
- Claim preview/accept（Account session + CSRF）。
- 名下 Instance 列表和安全的“在 OC Client 中打开”入口。
- Instance activation refresh（Instance signature）。
- 后续 recovery/Owner transfer 可独立迭代，不阻塞本轮正常 claim。

### 12.2 Private Instance

- Public bounded `server-info`：产品标识、API contract、实例显示名、是否 ready、官方身份能力；不泄露成员和数据。
- Browser human session via official signed handoff。
- Client device start/approve/exchange/revoke。
- Account/credential projection：设备 label、created/last-used、revoked 状态。
- Agent authorization 与 code exchange。

### 12.3 Native Client

- First-run intent state，不持有伪账号状态。
- Safe app link validation and target confirmation。
- Owner claim progress observation；自动继续。
- Instance device auth progress/cancel/retry。
- OS credential storage and origin/account epoch isolation。
- 可复制但不含 secret 的诊断摘要。

## 13. 迁移与兼容

- 已 claim 的 Instance、official binding、activation cache、本地 Owner identity 均原样保留。
- 已签发的 Client device credentials 和 Agent credentials 不因 UI 改造被批量撤销。
- 新 Client 忽略并清理旧 `oc.client.first-run.signed-in`；不把它迁移成有效登录。
- 旧 Client 在过渡期仍可调用兼容的实例 device-auth route；服务端先发布向后兼容能力。
- `nativeGrants` 历史状态字段按现有 backup/schema 兼容策略保留，但不得因此恢复废弃的 embedded account flow。
- Account `/account`、Instance `/cockpit` 和已有安全 deep link 保持兼容。
- Mac 功能不在 Windows 验收前扩展；共享协议和代码不得制造 Windows-only 数据格式。

## 14. 实施顺序

### Phase 0：恢复真实身份链路和可观测性

1. 修复 Official Home 到 WorkOS 的生产网络问题。
2. 为 callback 增加无 secret 的结构化阶段日志和 request/flow correlation。
3. 增加 upstream reachability 监测与失败告警。
4. 用真实浏览器验证 `oauth_succeeded -> session.created -> Home session`。

Phase 0 未通过，不得用 Client UI 掩盖服务端失败。

### Phase 1：Client 入口收敛

1. 删除 standalone fake sign-in stage 和 `SIGNED_IN_KEY` authority。
2. 首屏改为创建本地 / 连接我的 OC / 高级地址。
3. Home 实例列表提供安全 Client deep link。
4. 诊断状态拆分 account/instance/device/agent phase。

### Phase 2：中心 OC claim 自动编排

1. 本地 create 后自动打开 claim review。
2. Client 持续观察 `owner-continue`，接受后自动完成 private Owner 与 activation。
3. 删除“我已确认”作为推进条件；保留取消、重新打开和过期重试。
4. Linux `finish-setup` 幂等、可中断、自动轮询。
5. 同机创建者的 claim 与首设备授权形成连续 UX；authority 记录仍分开。

### Phase 3：设备授权与日常恢复

1. 复用现有 instance device-auth；补齐 target/server-info/compatibility 展示。
2. 只有真实 exchange + secure storage 成功才进入 Workspace。
3. 重启、升级、离线 Official Home、撤销和 origin 变化均有明确行为。
4. 评估并实现 loopback 失败的手工 device-flow fallback；不延误正常 Windows 主路径。

### Phase 4：Agent 回归

1. 保留并验证 Agent 一次性验证码。
2. 验证 code 过期、重放、跨对话提示、scope 和 revoke。
3. 确认 Client 改造没有把 Agent credential 当作人类或设备 session。

### Phase 5：发布验收

1. 全新 Linux 私有云中心认领。
2. 全新 Windows 11 Client 下载、安装、连接该中心。
3. 同账号已有浏览器会话和完全退出两种路径。
4. Claude/Copilot Agent 验证码接入。
5. Client 重启、中心重启、Client 升级、credential revoke/re-auth。
6. 失败注入和恢复后再发布 Windows；Mac 继续冻结。

## 15. 验收矩阵

### 15.1 必须通过的真实旅程

| Journey | 起点 | 完成标准 |
| --- | --- | --- |
| Fresh local center | 无 OC 数据的 Windows | create -> claim -> Owner -> device -> Workspace；没有假确认 |
| Fresh cloud center | 干净 Linux 服务器 | install -> browser claim -> Ready；服务器不接收账号 secret |
| Fresh remote Client | 干净 Windows 11 | 选择/输入中心 -> browser approve -> auto callback -> Workspace |
| Returning Client | 已有 sealed credential | 启动直接进入；Official Home 断开仍可用 |
| Revoked Client | server 已 revoke | 旧 credential 拒绝，重新 browser authorize 后恢复 |
| Agent enrollment | 未接入 Claude/Copilot | approve -> paste one-time code -> Agent connected |
| Upgrade | 已连接旧 Client | 更新后 credential、目标和数据保留，不重新 claim |
| Restore/move | 备份迁到新机器 | 相同 instance key/binding，Owner 不变，activation 刷新 |

### 15.2 必须失败关闭

- 缺失、错误、过期、重放的 OAuth state/code/verifier。
- Claim code 猜测、过期、重复接受、第二 Account 接受。
- 有 human code 但没有 Instance key/claim secret 的 exchange。
- 相同邮箱但不同 issuer/subject 的 Owner 劫持。
- handoff 的 instance ID、key thumbprint、origin、nonce 任一不匹配。
- loopback callback 发到错误端口/path/state。
- Client credential 用于另一 origin/Account。
- Agent code 重放、跨实例或 scope 提升。
- 预览 Cookie、机器码或下载 token 被当作登录证据。

### 15.3 真实外部证据

- WorkOS Events 中同一 flow 的成功认证与 session creation。
- Official Home、Instance、Client 的 correlation log 可以定位失败阶段，且不含 secret/PII。
- Windows Credential Manager/Electron safeStorage 实际保存与升级保留证据。
- 真实 Chrome 默认 profile 的已登录复用、退出后登录、取消和超时。
- 真实公网 HTTPS 中心，而非只用 fixture/localhost 证明 remote journey。

## 16. 测试分层

1. **Unit/contract**：claim proof、handoff、PKCE、state、TTL、replay、credential store、state machine。
2. **Process integration**：Official Home + private Instance + Native main process，使用隔离状态根。
3. **Browser UI**：登录、claim、device approval、取消、过期、错误文案和键盘/窄屏。
4. **Packaged Windows**：真实 NSIS 安装、Chrome、loopback、防火墙提示、Credential Manager、升级。
5. **Public canary**：官网/Official Home + Carter 中心 OC + 干净 Windows VPS/工作站。
6. **Operational failure**：WorkOS 不可达、Home 重启、Instance 重启、DNS/IP 变化、旧 Client。

测试不得把 mock WorkOS、fixture claim 或 source Electron 当成生产部署通过。

## 17. 发布与回滚顺序

发布必须向后兼容并按 authority 从外向内：

1. Official Home：网络修复、日志、兼容 API。
2. 私有 OC：claim/device auth 的兼容增强。
3. 官网 Account：Instance 选择与 Client deep link。
4. Windows Client：新 first-run 与自动编排。
5. Carter 中心 canary。
6. 官网 Windows 版本与更新元数据。

回滚要求：

- 不回滚或删除 accepted claim、binding、Owner mapping、device/Agent credential 数据。
- 新服务端继续接受上一正式 Client 的 device auth contract。
- Client 回滚不能重新启用 fake sign-in 作为安全绕过；必要时回到明确的连接页。
- 发布前备份 Official Home state 和私有 Instance，记录 source SHA、artifact digest、版本和恢复点。

## 18. Claude review 与实现交接要求

Claude 在实现前应先 review 本文并输出：

1. 与当前 canonical design/ADR 的冲突清单；没有冲突也要明确说明。
2. 当前代码到目标状态的 gap matrix，逐项给出文件和测试。
3. 是否能在不恢复 embedded Account/native universal token 的情况下完成旅程。
4. 同机 local create 的 claim + device UX 如何连续编排，及其安全绑定。
5. 数据/schema 是否需要迁移；默认优先零破坏兼容。
6. 分 commit 的实施计划和失败回滚点。

Claude 的实现范围：源码、测试、文档和本地/隔离验证。除非创始人另行明确授权，Claude 不应：

- 发布官网或安装包；
- 修改生产 Official Home/WorkOS 设置；
- 重启 Carter 中心 OC；
- 变更生产账号、claim、membership、credential 或 activation；
- 把 fixture 结果声明为真实 Windows/Linux 验收。

实现完成后的 handoff 必须包含：

- 完整 commit SHA 和与 master 的关系；
- 变更文件与 authority 影响说明；
- 数据/schema migration 和 rollback；
- 实际运行的测试命令、结果、skip 和未运行项；
- 构建过的 artifact 与 digest（如有），以及是否正式签名；
- 需要 Codex 在 Linux 部署机、北京官网机和 Windows VPS/工作站执行的真实验收清单；
- 所有已知 blocker，不得用“基本完成”隐藏。

## 19. Codex 接棒测试与部署门槛

Codex 在收到 Claude handoff 后按以下顺序接棒：

1. 拉取远端最新 master，确认 source SHA、worktree 和 handoff 一致。
2. 独立 review authority、secret handling、迁移和回滚，不直接信任实现说明。
3. 运行 unit/contract/process/browser/package 分层测试。
4. 先在隔离/候选环境部署 Official Home 与 Instance 兼容变更。
5. 用真实 WorkOS、真实 Chrome、全新 Windows 安装包完成 §15。
6. 只在证据通过后部署 Carter 中心和官网 Windows release/update metadata。
7. 发布后重跑登录、中心 claim、Client connect、Agent code、重启和升级 smoke。
8. 记录 production receipt、版本、digest、健康状态、日志查询方式和 rollback 点。

任何阶段出现以下情况即停止推广并修复：

- 登录只能靠人工“已完成”声明；
- accepted claim 无法幂等收尾；
- secret 进入 URL/log/renderer/localStorage；
- 新 Client 破坏已有设备/Agent；
- Official Home 故障阻断已授权私有工作；
- 未签名/未验证 artifact 被标为正式 stable；
- Windows 真实旅程未通过却准备对齐或发布 Mac。

## 20. Definition of Done

本设计完成不是“页面能走到下一步”，而是同时满足：

- 全新用户可以从官网下载、创建或认领中心 OC，并以唯一 OC 账号成为 Owner。
- 全新 Windows Client 可以安全连接该中心 OC，浏览器自动回调，Client 真实显示登录成功。
- 同一账号可有多个中心 OC；每台设备和每个 Agent 可单独查看、撤销和重新授权。
- Agent 验证码路径仍完整可用。
- 日常使用不重复登录，Official Home 短时故障不阻断已有私有会话。
- claim、device、Agent、activation、机器码和内测码边界清楚且有测试保护。
- 错误可以定位到安全阶段，不再只有无法排查的 `sign_in_failed`。
- Linux 私有云 + Windows Client + Agent 的真实公网端到端证据、发布回执和回滚点齐全。

## 21. Review 结论与实施记录（2026-11-20）

本节是 §18 要求的 review 输出，以及实现时相对正文的调整。正文 §0–§20 保持原样，作为被评审的方案。

### 21.1 与现行设计/ADR 的冲突

没有 authority 层面的冲突：Official Home 不调用实例、不做数据面（两种部署形态的约定）、Client 界面内置而只取数据、
内测码只保护官网（ADR 0160）、Windows 更新只来自官网（ADR 0159）均不受影响。需要改写的只有描述旧首屏的文字
（`design/30-interfaces/cockpit.md`、`design/50-delivery/local-first-personal-product.md`），已同步。

### 21.2 Review 发现并已处理的问题

| # | 问题 | 处理 |
| --- | --- | --- |
| 1 | 正文把“登录账号”仍当成一个可见状态（§7.1），但 Client 从不持有官方会话 | Client 无账号状态；`accountPhase` 只由设备交换结果推导 |
| 2 | 设备授权被拒绝或浏览器登录失败时，Client 只能等 10 分钟超时 | 实例把 `error=access_denied / identity_not_linked / sign_in_failed` 回送回环监听，Client 立即说明原因 |
| 3 | 浏览器登录失败后，实例的设备批准页会重新发起登录，在实例与官方之间无限重定向 | 批准页见到 `auth_error` 即结束该流程并回送原因 |
| 4 | 官方只为 Owner 签发 handoff；非 Owner 到达时浏览器看到的是一段 JSON | 改为可操作的说明页（当前账号、换账号、查看我的 OC）；一个 OC 只属于一个人，见 21.4 |
| 5 | “连接我的 OC”按正文需要 浏览器→Client→再点一次→浏览器 | 用户在 Client 里刚发起选择时，选中的 OC 直接连接；其余链接仍只显示目标（约束见 ADR 0162 决策 5） |
| 6 | 自动打开认领页会弹出“是否打开外部页面” | 认领页地址来自该 OC 自己的运行时，由宿主校验形状后直接打开；界面不能指定地址 |
| 7 | 认领轮询失败时界面会连续重试并反复报错；过期链接被替换时会再开一个标签页 | 失败后只按 3 秒间隔静默复查；链接被替换只提示，由用户点“重新打开浏览器” |
| 8 | 输入任意可达地址都会被保存为“已连接”，再让用户去批准 | 连接后先读 `/v1/server-info`；不是 OC 或合同不兼容即撤销并说明 |
| 9 | 设备批准页显示的是内部账号 id，没有目标与范围，也不能拒绝 | 显示连接目标、设备、邮箱、范围；增加“不允许” |
| 10 | 凭据封存失败时实例侧已签发的会话会遗留 | 封存失败即吊销，状态保持未登录 |
| 11 | 状态刷新存在竞态：较早发出的状态查询会覆盖较新的“等待中” | 以宿主通知计数丢弃过期结果 |
| 12 | Linux `finish-setup` 超时后让用户“确认后再运行命令” | 自动等待；链接替换只播报一次；显示安全码；Ctrl+C 干净退出；可重复运行 |

### 21.3 Gap matrix（现状 → 目标）

| 目标 | 文件 | 测试 |
| --- | --- | --- |
| 回调分阶段日志、换码超时/重试、地址族窗口、上游可达性 | `official/identity/src/{auth-log,upstream-monitor,identity-client,server,config}.ts` | `official/identity/tests/auth-stage.test.mjs` |
| 认领预览带访问地址；非 Owner 说明页 | `official/identity/src/home/{claim,handoff-login}.ts`、`server.ts` | `tests/server.test.mjs` |
| 认领页事实与认领后提示；连接选择页；上游不可达提示 | `official/site/account/HomeApplication.tsx`、`api/home.api.ts` | `official/site/scripts/test-browser.mjs` |
| 设备批准页、拒绝/失败回送、阶段日志、`server-info` 增补 | `oc_app/http_api/session/application.py`、`oc_app/http_api/server_info.py` | `oc_app/tests/check_http_session.py` |
| 认领安全码；Linux 自动等待与可恢复 | `deployment/pairing.py`、`deployment/native/{control,server}.py`、`desktop/runtime.py` | `deployment/tests/test_native_runtime.py`、`desktop/runtime_tests/test_account_service.py` |
| 设备登录失败码、回送错误、重新打开、封存失败吊销、阶段日志 | `frontend/client/host/lib/{device-auth,diagnostics}.cjs` | `frontend/client/host/tests/client-data.test.cjs` |
| 认领页直开、账户选择意图、单次“已选中”记忆 | `frontend/client/host/{main,preload}.cjs` | `frontend/client/host/ui-tests/onboarding.spec.cjs`（未在本机运行） |
| 新首屏、自动衔接、四个 phase | `frontend/client/src/connection/{ConnectionApplication.tsx,phases.ts}`、`src/native.ts` | `frontend/client/ui-contract/first-run.spec.ts` |

### 21.4 未在本轮完成（均不阻塞正常主路径）

- **非 Owner 登录：不做（产品裁决，2026-11-20）**。OC 是每个人专属的工具账号，默认只有本人持有和使用。
  正文里的“成员”“成员邀请接受”不在现阶段范围内；其他账号到达时被明确拒绝并说明。
  将来通过邮件分享项目或技能、以及企业版，都留待将来单独设计。
- **同机“认领并连接这台电脑”合并为一次点击**（§4.3 终局形态）：现为两页自动衔接。
- **回环被阻断时的手工 device-flow**（§6.4）。
- **Owner 转移、丢失实例私钥的恢复、账号删除**（§9.2–§9.4）：正文已标为可独立迭代。
- **官方账户页与实例“账号与安全”里按设备/Agent 展示 created/last-used**（§8.4、§12.2）：撤销能力已存在，展示未扩展。
- **合成登录监测与告警**（§10.2）：已有无凭据可达性探测和日志；告警接入属于部署侧。

### 21.5 数据与兼容

无数据或 schema 迁移。新增字段均为增量：认领预览 `cockpit_location`、`/api/health.identity_upstream`、
`/api/home` 401 的 `identity_upstream`、`server-info` 的 `product / sign_in / device_authorization`、
认领状态的 `security_code / securityCode`。旧 Client 对新实例：批准表单不带 `decision` 时按允许处理；
回环收到 `error` 而无 `code` 时旧 Client 回 400 并继续等到超时（与此前被拒绝时的表现相同）。
新 Client 对旧实例：一切照旧，只是拒绝/失败仍要等超时。
