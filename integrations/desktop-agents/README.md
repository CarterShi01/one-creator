# External desktop Agent → One Creator

这些文件是 OC Core 之外的接入样例。四类客户端共享同一个端点：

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
