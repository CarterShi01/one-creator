# panel — Cockpit 人用服务

Panel 服务浏览器，负责登录会话、Partner scope、人的 read-model 投影和 UI action 校验。它不持有领域
真相，也不代理 MCP 业务调用。所有业务读写都发往私有 Cockpit Backend：

```text
Browser → Panel `/api/*` → Cockpit Backend `/v1/*`
                              ↓
                    Contexture ApplicationRuntime
                              ↓
                    OC App Domain Role/Tool
```

这条路线与 Agent 的 `Gateway → /mcp → OC App` 暴露方式不同，底层 Role、Tool、授权与业务实现完全一致。

## 主要接口

| Panel 接口 | 行为 |
|---|---|
| `GET /api/cockpit` | 获取原生 metadata-only snapshot 并投影成人的注意力模型 |
| `POST /api/work-items`、`/api/projects` | typed form，经 Backend 调用 OC App Command |
| `POST /api/intent` | 受控声明写入；私域仍做最终校验和授权 |
| `POST /api/agent/*` | 仅转 Runner relay，不穿透业务 MCP |
| `GET /api/health`、`GET /api/me` | 探活与登录状态 |

## 配置

| 变量 | 默认 | 说明 |
|---|---|---|
| `OC_COCKPIT_BACKEND_URL` | 空 | 私有 Backend 根，生产必填，例如 `http://oc-cockpit-backend:8948` |
| `OC_COCKPIT_BACKEND_TOKEN` | 空 | Panel→Backend bearer token |
| `OC_TUNNEL_TIMEOUT_MS` | `15000` | Backend 请求超时 |
| `OC_PANEL_HOST` / `OC_PANEL_PORT` | `127.0.0.1` / `8787` | Panel 监听地址 |
| `OC_LOGIN_USER` / `OC_LOGIN_PASSWORD` | 空 | Founder 登录；同时配置才启用 |
| `OC_PARTNER_USERS` | 空 | Partner 账号及 project scope JSON |
| `OC_ACCESS_TOKENS` | 空 | 可选机器准入 token |
| `OC_RUNNER_RELAY_URL` / `OC_RUNNER_RELAY_TOKEN` | 空 | Agent run relay |

## 验证

先从真实 OC App authority 生成 snapshot，再跑投影 smoke：

```bash
uv run python -m cockpit.backend.selftest_snapshot
npm run build
npm run semantic:eval
```

`src/smoke.ts` 可接收 Backend 输出的 JSON。缺席来源必须保持“不可用”，不能伪造成确认空。
