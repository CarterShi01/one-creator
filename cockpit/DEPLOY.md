# Cockpit 部署

## 拓扑

```text
Agent   ─ HTTPS → Gateway :8790 ─┐
Browser ─ HTTPS → Panel   :8787 ─┴→ OC App :8932 (MCP + REST)
                                      ├─ Account / WorkItem / Runner
                                      ├─ Hermes Agent Run
                                      └─ Distribution bootstrap/release
```

Gateway 和 Panel 可使用彼此独立的最小权限 tailnet 身份，但它们只连接同一个 `OC_APP_BASE_URL`。
Gateway 不签发身份；Panel cookie 是 OC App Account 签发的 opaque session。

核心机 `.env` 至少设置 `OC_STORAGE_ROOT`、`OC_ACCOUNT_SESSION_SECRET`、
`OC_KANBOARD_API_TOKEN`、`OC_APP_PUBLIC_URL` 与必要的 Account/Hand token，然后：

```bash
docker compose config
docker compose up -d oc-app oc-runner-hermes hermes-cockpit
curl -fsS http://127.0.0.1:8932/health/live
curl -fsS http://127.0.0.1:8932/oc | head
```

公网机 `cockpit/.env` 只需要 OC App 根地址、两个 Tailscale auth key 与公开 Panel 地址：

```dotenv
OC_APP_BASE_URL=http://<core-tailnet-ip>:8932
OC_PANEL_PUBLIC_URL=https://oc.example.com
OC_COOKIE_SECURE=1
```

发布前门禁：

```bash
uv run python tools/verification/agent_interface_gate.py offline
npm --prefix cockpit/gateway run build
npm --prefix cockpit/gateway run smoke
npm --prefix cockpit/panel run build
docker compose config
docker compose -f cockpit/docker-compose.yml config
```
