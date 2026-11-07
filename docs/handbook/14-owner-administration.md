# Owner：成员、权限与凭据

本章只面向拥有 `account.manage` 的 Owner。日常 Project 工作不需要这些操作。

## 建立第一个 Owner

部署首次启动时，如果 Account authority 中没有用户，安装者在私有主机预授权首个 Owner 的已验证邮箱：

1. 创建第一个 Owner 的账号 ID、显示名、邮箱预授权，并原子建立默认 Tenant、Owner 成员关系与个人 ResourceScope；
2. 安装者打开实例的统一登录入口，用该邮箱的 Google 账号或邮箱验证码验证；
3. 首次验证把 WorkOS subject 绑定到本地 Owner；建成首个账号后 bootstrap 永久关闭；
4. 全程不创建本地密码，也不生成可复制的登录 secret。

使用统一部署工具时，先 dry-run，再显式应用：

```bash
python -m deployment.contextoctopus owner-identity \
  --instance-root /absolute/path/to/instance \
  --endpoint http://127.0.0.1:8787 \
  --owner-id founder --owner-email founder@example.com --owner-name Founder

python -m deployment.contextoctopus owner-identity \
  --instance-root /absolute/path/to/instance \
  --endpoint http://127.0.0.1:8787 \
  --owner-id founder --owner-email founder@example.com --owner-name Founder --apply
```

应用结果给出 `/api/auth/start` 登录地址。远程部署只能使用已审核的 HTTPS Cockpit origin。首个账号建立后，再次 bootstrap 会明确返回 `bootstrap_closed`。

## 邀请成员

1. 打开“系统 → 接入与权限 → 成员与权限”。
2. 输入稳定账号 ID、显示名称和该成员用于 WorkOS 的登录邮箱。
3. 选择“授权邮箱”。
4. 选择 Tenant 角色与能力 profile；只有职责明确不需要某项高风险能力时，才在同一屏关闭对应权限。
5. 通知成员从官网或实例的统一登录入口继续；不需要发送邀请码或密码。
6. 未登录或预授权已过期时，重新授权同一邮箱会替换旧 claim。

新成员激活后只有自己的个人数据和 Tenant 角色允许的组织能力，不会自动看到任何 Project。拥有目标 Project `owner` 角色的成员必须在同一页面显式授予 Project 角色；Tenant Owner 也不会仅凭组织角色越过 Project 边界。未授权 Project 不会出现在列表、搜索、深链或执行上下文中。

## 权限

权限矩阵展示 profile 默认值、显式 override 和当前有效结果。更改使用 revision CAS；冲突时刷新后重新判断。

- Owner 固有的账号管理权限不能被普通勾选误删。
- 普通成员默认继承“完整协作者”；需要收权时只关闭职责不需要的稳定能力项。
- Tenant 角色回答组织治理职责，能力 profile 回答能做什么，Project 角色回答能操作哪些 Project 数据；三者不能互相冒充。
- 机器、Agent 和程序凭据继承账号权限，不能单独扩大。
- 权限变更对活跃调用生效，并保留变更 receipt。

## Project 访问

在“系统 → 接入与权限 → 成员与权限”的 Project 访问区选择 Project、成员和 Project 角色。Project Owner 可以维护自己 Project 的成员；普通 viewer/editor 不能借由直接 API 修改成员关系。移除成员后，其已有浏览器会话、Hand、异步执行和流式响应在下一次授权检查时一并失去该 Project，而不会扩大到其他 Project 或个人数据。

## 停用、恢复与撤销会话

- **停用**：阻止账号登录和调用，并使现有 session epoch 失效；不删除成果与审计。
- **恢复**：重新允许登录，不自动恢复已经撤销的机器/程序凭据。
- **撤销全部会话**：用于身份泄露或设备丢失，不影响其他用户。旧 token 对 Account authority 的下一次校验会立即失败；WorkOS 侧的账号恢复和 MFA 仍由身份提供商负责。

离职标准顺序：停用账号 → 撤销全部会话 → 撤销该账号机器/程序凭据 → 检查并移交其 Project owner 职责与未完成 Task → 保留审计。停用会立即使所有 ResourceScope 访问失效；Project 成员记录可在交接确认后移除，不作为停用生效的前提。

## 凭据台账

### 机器凭据

由设备授权流程创建，与 owner、machine 和 agent 信息关联。丢失设备时单独撤销。

### 程序访问

仅给 MCP 客户端、机器人或服务。创建时选择明确 label 和客户端类型，一次性配置只显示一次；撤销最多在声明的缓存窗口内完全生效。台账保留 issued、last seen、revoked，不保留明文 secret。

### 架构只读访问

需要独立的 `architecture.use` 权限，不因为拥有普通程序访问就自动开放。

## 外部 Agent 通知授权

Agent → OC 的 MCP OAuth 与 OC → Provider 的通知授权必须分开管理。只有目标明确支持 `notified`、成员同意并且供应商侧权限已建立时，才为该 principal 配置通知；不要把 WorkBuddy access token、Grok webhook secret 或百度搭子 API key 写入 Git、聊天或 MCP 配置。

默认 OC 产品不加载供应商通知 Adapter。部署者必须先安装经过审核的可选扩展，再从私有密钥环境建立通知 route；仅在页面或供应商后台点过授权不能让通知自动生效。

每条通知 route 应绑定一个 principal、一个 Provider 和最低优先级。撤销通知不能顺带删除 Agent 的 MCP 权限；撤销 MCP 后也要按风险决定是否同时撤销供应商授权。千问办公没有实时唤醒合同，未部署并验证企业 Hook bridge 时必须保持 `connected`。

## 定期检查

每月至少检查：待激活账号、Tenant 角色、Project 成员关系、长期未使用凭据、Agent 通知授权、异常 last seen、已离职成员、权限 override、未归属 Project 工作和不可解释的活动 Session。审计用于追责和恢复，不作为第二业务状态源。

## 完成标准

- 邮箱邀请、首次身份绑定、停用、恢复、改权和撤销形成闭环并有 receipt。
- Account 存储 WorkOS issuer/subject 映射，不存储本地密码。
- 一个成员的撤销不会使其他成员退出。
- 账号认证、Tenant/能力授权、Project 数据范围和个人数据边界清楚。

## 下一步

- **推荐**：新成员收到通知后从[首次登录](01-account.md)开始，再[接入自己的 Agent；需要代码现场时再接入机器](02-connect-machine.md)。Owner 不代替成员完成授权。
- 完成管理动作后回到[“今天”](06-daily-loop.md)，账号台账不应成为日常工作首页。
- 若本次动作源于泄露或离职，按[诊断、恢复与安全退出](13-recovery.md)复核机器、程序凭据和未完成交接。
