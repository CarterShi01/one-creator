# gateway — 公网 Agent 网关

Gateway 是无业务状态的受控转发层。它校验公网 token、注入 Hand 身份，并把不同协议送到各自的私域
authority；不解析业务 payload、不保存正文，也不重新实现 OC App 的 Role/Tool。

## 路由

| 公网路径 | 私域目标 | 用途 |
|---|---|---|
| `POST /mcp` | `OC_APP_MCP_URL/mcp` | Agent 使用的 Contexture MCP 面，支持流式响应 |
| `/oc`、`/bundle/*` | `OC_DISTRIBUTION_URL` | Profile/安装包分发 |
| `/admission` | `OC_ADMISSION_URL` | hash-only 准入资料 |
| `GET /health` | Gateway 本机 | 免准入探活 |

Cockpit 的人面业务 REST 不经过公网 Gateway。Panel 在受控网络中直接调用私有
Cockpit Backend；Backend 再用 Contexture 的共享 ApplicationRuntime 调用 OC App。

## 配置

| 变量 | 默认 | 说明 |
|---|---|---|
| `OC_APP_MCP_URL` | `http://127.0.0.1:8940` | OC App MCP 根 |
| `OC_DISTRIBUTION_URL` | `http://127.0.0.1:8950` | Distribution 根 |
| `OC_ADMISSION_URL` | Distribution URL | admission 根 |
| `OC_GATEWAY_PORT` / `OC_GATEWAY_HOST` | `8790` / `0.0.0.0` | 监听地址 |
| `OC_ACCESS_TOKENS` | 空 | 公网必须配置；逗号分隔 |
| `OC_HAND_MAP` | 空 | `token:hand-name` 映射 |
| `OC_GATEWAY_DEV_OPEN` | 关 | 仅本地测试可设为 `1` |

验证：

```bash
npm run build
npm run smoke
```
