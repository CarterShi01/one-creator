# External desktop Agent → One Creator

这些文件是 OC Core 之外的接入样例。外部客户端共享同一个 MCP 端点：

```text
https://<your-oc-origin>/mcp
```

客户端应优先使用 MCP OAuth 自动发现，不要把长期 Hand token 写进桌面配置。连接流程是：访问 `/mcp`，读取 401 中的 `resource_metadata`，发现当前 OC 实例的 OAuth issuer，浏览器登录并同意 `oc:mcp`，然后由客户端保管短期 access token 和轮换后的 refresh token。

前置条件：

- OC 必须有客户端可达的稳定 HTTPS 域名；Grok 云端尤其不能访问局域网地址。
- `/mcp`、`/.well-known/*` 与 `/oauth/*` 必须由同一个公开边界转发到 OC App。
- `OC_APP_AUTH_ISSUER` 应是该 OC 实例的公开 origin，`OC_APP_AUTH_RESOURCE` 应是完整 `/mcp` URL。
- 平台企业策略可能禁止终端用户自行添加 MCP；这属于平台管理员控制，不应通过 OC 绕过。

目录中的 JSON 是带占位符的录入样例，不会进入 OC 安装包或 Core 运行时。各产品 UI/版本的字段名变化时，只更新这里的边界适配，不修改 OC 业务工具。

## 平台提示

- WorkBuddy：创建自定义 Connector，传输选择 Streamable HTTP，URL 填 OC `/mcp`，认证选择 OAuth/DCR。一个 Connector 只连接一个 OC MCP Server。
- 千问办公：在自定义 MCP/企业连接器中导入 `qwen-work.mcp.json.example` 的内容；企业版由管理员允许 OAuth 2.1 DCR。
- Grok/Grok Bot：在 Add custom MCP 中直接填公网 `/mcp` URL。若 OC 仅在内网，不要用临时 tunnel 作为生产地址。
- 百度搭子：自定义 MCP 选择 Streamable HTTP 并填 `/mcp`；OAuth 可用时不要额外填写静态 Authorization header。桌面定时任务是否执行取决于搭子在线，不构成 OC 的常驻执行保证。

Muse 暂不在此目录和本阶段支持范围内。

## 领任务与唤醒

连上 MCP 之后，Agent 通过 `work/claim` 角色向 OC 领任务：`next-task` 领取，`report-progress` 汇报并续租，
`ask-human` 提问，`submit-task` 提交。`GET /api/setup` 的 `dispatch` 段给出完整步骤，每个目标的 `wake`
列出它能用的唤醒方式：

| 方式 | 含义 | 需要什么 |
|---|---|---|
| `provider` | OC 经通知适配器调用厂商接口叫醒 Agent | 下面的 notified 档授权 |
| `heartbeat` | Agent 用自己的定时任务定期来问 | 用户同意创建定时任务；每次都消耗该产品的额度 |
| `human` | OC 提醒用户，用户让 Agent 来领 | 无 |

目录里的唤醒声明目前都标为 `verified: false`：依据是厂商文档，未在真机上验证。
要让厂商通知路由也收到「有任务可领」的提醒，把该路由的最低优先级配置为 `normal`。
OC 侧发放自动任务由 `OC_WORK_PULL_DISPATCH` 控制，默认关闭。

## 三档能力与安装决策

`hands/adapters/entrypoints.json` 是机器可读目录，`GET /api/setup` 会把它投影为
`capability_tiers` 与 `entry_targets`。安装器和 Agent 必须按目标选择，不得用 MCP
连接推断通知或会话控制：

- `connected`：只安装/授权 MCP。Grok 和千问办公默认停在这一档。
- `notified`：在 MCP 之外再授权一个 OC → Provider 的通知 Adapter。WorkBuddy、
  Grok Bot、百度搭子可选这一档；通知只提示 Agent 回到 OC MCP 读取 durable
  Message，不携带业务详情，也不等于任务完成。
- `managed`：只有声明的 Session Provider Adapter 才可进入。当前桌面办公产品均不
  属于这一档；Omnigent 的可执行 Agent Adapter 是另一份独立目录。

千问办公的 Hook 只能在 `SessionStart` 或 `UserPromptSubmit` 时返回
`additionalContext`，所以目录把通知标成 `conditional`，默认安装仍是
`connected`。没有单独授权并部署 Hook bridge 时，不得显示为 notified。

## 可选通知 Adapter

供应商 HTTP 代码位于 `integrations/agent_adapters/`，不进入默认 OC 产品镜像。
Core 只包含 provider-neutral event、route 与 plugin port；没有下面两个环境变量时
不会导入任何供应商模块：

```text
OC_AGENT_NOTIFICATION_PLUGIN=integrations.agent_adapters:routes_from_file
OC_AGENT_NOTIFICATION_ROUTES=/absolute/path/to/notification-routes.json
```

先复制 `notification-routes.json.example` 到部署私有目录，再替换 principal、endpoint
与 Session id。文件只能写 `credential_env`，不得写 token/key/secret；真实凭据由部署
密钥环境提供。默认 Personal 镜像没有该可选包，启用时应使用单独审核的扩展镜像或挂载
包，删除扩展后 Core 仍可独立运行。

已实现的 Adapter：

- `workbuddy`：调用本地助理消息 API，成功只记 `provider-accepted`；
- `grok-bot`：按 Standard Webhooks 对原始 JSON 签名并触发 Routine；HTTP 200 只表示启动；
- `du-mate`：向事先声明的专用 Session 发送 `user.message` event；不接管该 Session；
- `qwen-work`：只提供 Hook 响应渲染器，不作为主动外发 route。

Agent 收到提醒后必须通过既有 `get-message`、`mark-message-read`、`snooze-message`、
`acknowledge-message` MCP 工具读取并处置；Provider 回执不改变 Message 生命周期。
