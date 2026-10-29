# Owner：成员、权限与凭据

本章只面向拥有 `account.manage` 的 Owner。日常 Project 工作不需要这些操作。

## 建立第一个 Owner

理想部署首次启动时，如果 Account authority 中没有用户，安装者得到一个短期、单次使用的本机 bootstrap URL：

1. URL 只绑定 loopback 或明确的安装会话，并在短时间后失效；
2. 创建第一个 Owner 的账号 ID、显示名和密码，并原子建立默认 Tenant、Owner 成员关系与个人 ResourceScope；
3. 成功后 bootstrap 面永久关闭；
4. 生成 audit receipt，不记录密码或明文 bootstrap secret。

完成显式 SQL 初始化/升级与 Account authority 激活后，只在私有主机签发安装链接：

```bash
uv run python -m oc_app.modules.account.adapters.users \
  --database /absolute/path/to/object.db \
  bootstrap-link --cockpit-url http://127.0.0.1:4173/app
```

打开链接后，地址栏中的 bootstrap fragment 会立即被清除；在 Cockpit 输入首个 Owner 的账号 ID、显示名和密码。命令输出和浏览器中的链接都视为一次性 secret，不截图、不写 `.env`。远程部署只能改用已审核的 HTTPS Cockpit URL。首个账号建立后，再签发会明确返回 `bootstrap_closed`。

## 邀请成员

1. 打开“系统 → 接入与权限 → 成员与权限”。
2. 输入稳定账号 ID 和显示名称。
3. 选择“生成一次性邀请码”。
4. 选择 Tenant 角色与能力 profile；只有职责明确不需要某项高风险能力时，才在同一屏关闭对应权限。
5. 通过独立安全渠道发送邀请链接；不要放入群聊、Issue、仓库或日志。
6. 关闭邀请码后无法再次读取。未激活或已过期时重新签发会使旧码失效。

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
- **撤销全部会话**：用于密码泄露或设备丢失，不影响其他用户。
- **密码重置**：签发一次性重置链接；设置新密码时同时撤销旧会话。当前 Panel 会立即清除本实例中该账号的身份缓存；其他 Panel 实例最多在既有 60 秒撤销窗口后退出，但旧 token 对 Account authority 的下一次校验会立即失败。

离职标准顺序：停用账号 → 撤销全部会话 → 撤销该账号机器/程序凭据 → 检查并移交其 Project owner 职责与未完成 Task → 保留审计。停用会立即使所有 ResourceScope 访问失效；Project 成员记录可在交接确认后移除，不作为停用生效的前提。

## 凭据台账

### 机器凭据

由设备授权流程创建，与 owner、machine 和 agent 信息关联。丢失设备时单独撤销。

### 程序访问

仅给 MCP 客户端、机器人或服务。创建时选择明确 label 和客户端类型，一次性配置只显示一次；撤销最多在声明的缓存窗口内完全生效。台账保留 issued、last seen、revoked，不保留明文 secret。

### 架构只读访问

需要独立的 `architecture.use` 权限，不因为拥有普通程序访问就自动开放。

## 定期检查

每月至少检查：待激活账号、Tenant 角色、Project 成员关系、长期未使用凭据、异常 last seen、已离职成员、权限 override、未归属 Project 工作和不可解释的活动 Session。审计用于追责和恢复，不作为第二业务状态源。

## 完成标准

- 邀请、激活、停用、恢复、改权和撤销都可从 Cockpit 完成并有 receipt。
- 一次性秘密关闭后无法回读，存储中只保留 hash/ledger。
- 一个成员的撤销不会使其他成员退出。
- 账号认证、Tenant/能力授权、Project 数据范围和个人数据边界清楚。

## 下一步

- **推荐**：新成员收到邀请后从[账号激活](01-account.md)开始，再[接入自己的机器](02-connect-machine.md)；Owner 不代替成员完成这两步。
- 完成管理动作后回到[“今天”](06-daily-loop.md)，账号台账不应成为日常工作首页。
- 若本次动作源于泄露或离职，按[诊断、恢复与安全退出](13-recovery.md)复核机器、程序凭据和未完成交接。
