# 外部桌面 Agent 接入 OC：MCP OAuth 第一阶段实施说明

日期：2026-11-07  
状态：已在 master 实施（Muse 与第二阶段 Agent 控制面不在本阶段范围）

## 1. 结论

本阶段只解决一件事：让 WorkBuddy、千问办公、Grok/Grok Bot、百度搭子等外部 Agent，能够以标准 MCP 客户端身份安全调用 OC。OC 仍只拥有自己的业务事实、消息、状态和外环控制能力；模型、推理循环、桌面进程、外部 MCP、文件与应用凭据仍归 Agent 自己。

因此本阶段建设的是 OC 边界上的通用 OAuth 2.1 能力，不建设常驻 Agent 控制面。`AgentInstance`、能力上报、心跳、运行租约、调度、desired/observed state、远程进程维护均留到后续第二阶段评估。

## 2. 官方产品约束摸排

| 产品 | 当前公开能力 | 对 OC 的约束 | 本阶段交付 |
|---|---|---|---|
| 腾讯 WorkBuddy | Connector 支持 MCP 的 Streamable HTTP、SSE、stdio；支持 OAuth 动态注册、预注册和令牌模式 | 一个 Connector 对应一个 MCP Server；企业/市场分发还受平台审核与网络可达性约束 | 标准 Streamable HTTP `/mcp` + OAuth 发现/DCR；不嵌入 WorkBuddy SDK |
| 千问办公 | 自定义 MCP 支持 Streamable HTTP、SSE、stdio；企业连接器支持 OAuth 2.1 DCR、API Key 和管理员策略 | 企业策略可能限制用户自行添加连接器；公网部署必须有稳定 HTTPS | 同一标准端点；提供可复制配置模板，不进入 Core |
| Grok / Grok Bot | grok.com 自定义 MCP 需要公网可达；Grok Bot 可按 URL 或命令添加 MCP | 云端 Grok 无法访问用户局域网；Bot 的云电脑、文件和 CLI 凭据属于 xAI 运行域 | 公网稳定 HTTPS URL + OAuth；不让 OC 持有 Grok 凭据或运行 Bot |
| 百度搭子 | 自定义 MCP 支持 Streamable HTTP/SSE 和请求头 | 桌面定时任务目前依赖桌面在线；不能把它误当成 OC 常驻执行保证 | 标准 URL 与 OAuth 优先配置；Bearer 仅保留为既有兼容方式 |

官方资料：

- [WorkBuddy Connector](https://open.workbuddy.cn/docs/connector)
- [千问办公连接器](https://help.aliyun.com/zh/qwenwork/qw-connectors)
- [千问办公企业连接器](https://help.aliyun.com/zh/qwenwork/enterprise-ultimate-ai-assets-connectors)
- [Grok Custom MCP](https://docs.x.ai/grok/connectors)
- [Grok Custom MCP tunneling](https://docs.x.ai/grok/connectors/custom-mcp-tunneling)
- [Grok Bot computer and apps](https://docs.x.ai/grok-bot/computer-and-apps)
- [百度搭子自定义 MCP](https://aca.bce.baidu.com/doc/Dumate/s/9mrdg87nq)
- [百度搭子定时任务](https://aca.bce.baidu.com/doc/Dumate/s/Tmmydfqsp)

协议基线采用 [MCP 2025-11-25 Authorization](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization) 与 [MCP Transports](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)。

## 3. 代码现状与缺口

### 已有能力

- `/mcp` 已是 Streamable HTTP，并由 Contexture/MCP SDK 发布 RFC 9728 Protected Resource Metadata。
- Account 已拥有用户、浏览器会话、凭据摘要、冻结/撤销和实时 Authorization 解析。
- Cockpit 已有 WorkOS/官方 Home 登录回跳，可签发 Account 浏览器会话。
- 现有 Hand Bearer 凭据仍可调用 MCP，便于兼容 Claude Code、Codex 和已有安装。

### 缺口

- 没有 OAuth Authorization Server Metadata、授权码端点、Token 端点和动态客户端注册。
- 桌面产品不能通过标准发现完成“浏览器登录—同意—PKCE—拿到短期访问令牌—刷新”的闭环。
- 公开 Gateway 在无有效 Bearer 时提前返回普通 401，客户端拿不到 MCP 的 `resource_metadata` 发现指针。
- Personal 部署把 MCP issuer 指向官方 Home；但真正拥有用户会话与访问令牌账本的是该 OC 实例的 Account，authority 不一致。

## 4. 本阶段设计

```text
外部桌面 Agent
    │  MCP Streamable HTTP + OAuth access token
    ▼
OC 同一公开 HTTPS 边界
    ├── /.well-known/oauth-protected-resource[/mcp]
    ├── /.well-known/oauth-authorization-server
    ├── /oauth/register       (DCR，public client)
    ├── /oauth/authorize      (复用 Cockpit 的 Account 登录)
    ├── /oauth/token          (authorization_code + PKCE / refresh_token)
    ├── /oauth/revoke
    └── /mcp                  (现有 OC 工具与业务策略)
            │
            ▼
       Account + Authorization
```

关键约束：

1. OAuth authority 与 MCP resource 在同一 OC 实例边界；Account 是唯一令牌账本。
2. 只接受 Authorization Code + PKCE `S256` 的 public client；不发 client secret。
3. access token 短期有效，refresh token 轮换；授权码、refresh token 和 access token均只持久化 SHA-256 摘要。
4. access token 强绑定唯一 MCP resource，不能拿到 OC 的普通人类 HTTP 接口使用。
5. Scope 第一阶段只有 `oc:mcp`；具体业务权限仍由现有 live Authorization 按 Account/租户/项目实时裁决，不能信任客户端声明。
6. 注册回调只允许 HTTPS，或 loopback 的 HTTP；精确匹配，拒绝 fragment、userinfo 与开放重定向。
7. WorkBuddy/千问/Grok/百度的配置只作为 OC 边界外的集成模板；Core 不依赖任何供应商 SDK。

## 5. 明确不做

- 不创建或维护常驻 Agent 进程。
- 不保存桌面 Agent 的模型密钥、外部 MCP 凭据、云电脑文件或登录态。
- 不实现 Agent 心跳、在线状态、运行租约、任务抢占、远程升级。
- 不为四个平台分别复制业务工具；它们共享同一个 OC MCP surface。
- 不在本阶段接入 Muse；其审核、固定工具投影等要求单独决策。

## 6. 数据与生命周期

Account 新增三类记录：OAuth client、一次性 authorization code、可轮换 refresh token。它们是身份边界数据，不是 Agent 状态。

- authorization code：5 分钟、单次消费、PKCE 绑定。
- access token：1 小时、resource 与 `oc:mcp` scope 绑定。
- refresh token：30 天；每次使用后旧 token 与旧 access token 一并撤销。
- Account suspend/session epoch 变化仍由现有实时认证和 Authorization 阻断。
- OAuth 撤销端点可撤销 access 或 refresh token。

## 7. 上线与验收

实施顺序：

1. 追加 `account.v5`，不得修改历史 migration checksum。
2. 增加 Account OAuth adapter 和摘要令牌生命周期。
3. 暴露标准元数据、DCR、authorize/token/revoke；复用 `oc_session` 登录。
4. 允许 `oauth_mcp` 进入 `/mcp`，但拒绝进入人类 REST surface。
5. 修正 Personal issuer，并让公开 Gateway 的未授权 MCP 请求到达 OC App 生成标准 challenge。
6. 提供四个平台的外部配置模板和约束说明。
7. 自动验证 DCR、错误 redirect、PKCE、授权码防重放、resource 绑定、refresh 轮换、revoke、MCP 调用与 migration 升级。

完成定义：四个平台只需知道一个 OC HTTPS `/mcp` URL，即可通过标准发现和浏览器登录获得受限访问；删除任一平台模板不会影响 Core，关闭/撤销 Account 权限能立即阻止其继续访问。

## 8. 已落地证据

- `account.v5` 已作为历史 migration 前缀之后的纯追加 migration，旧 checksum 未改写。
- Account 已实现 DCR、一次性 PKCE code、resource-bound access token、refresh rotation、revoke 与 Account epoch 撤权。
- OC App 已实现授权服务器/受保护资源发现、浏览器 consent、token/revoke，并复用现有 `oc_session` 与 Cockpit 登录回跳。
- `oauth_mcp` 在 Host 与 HTTP 路由两层均为 MCP-only；不能读取 Account、Distribution 或普通人类 REST。
- Personal edge 与 Gateway 已公开标准发现/授权路径；Gateway 无效 Bearer 会由 OC App 返回带 `resource_metadata` 的标准 401。
- `integrations/desktop-agents/` 已提供 WorkBuddy、千问办公、Grok/Grok Bot 与百度搭子的 Core 外配置样例。
- 自动检查覆盖跨 client/resource 拒绝、错误 PKCE、code replay、摘要持久化、refresh replay、Account epoch、MCP 真调用、Gateway cookie 收窄、migration upgrade、Storage custody、产品分离与 Personal Nginx/restore。
