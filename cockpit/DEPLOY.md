# Cockpit 部署

## 服务拓扑

```text
Agent ── HTTPS ──> Gateway :8790 ──> OC App MCP :8940
                                      Distribution :8950

Browser ── HTTPS ──> Panel :8787 ── private ──> Cockpit Backend :8948
                                                   ↓
                                            OC App Role/Tool
```

OC App 与 Cockpit Backend 位于核心机。Panel 可独立部署，但必须能通过受控网络访问 Backend；浏览器从不
直接获得 Backend token。Gateway 不承载 Cockpit 业务 REST。

## 核心机

`.env` 至少设置绝对 `OC_STORAGE_ROOT`、`OC_COCKPIT_BACKEND_TOKEN` 与所需的 OC App/Runner token，随后：

```bash
docker compose config
docker compose up -d oc-app oc-cockpit-backend distribution
curl -fsS http://127.0.0.1:8940/health
curl -fsS -H "Authorization: Bearer $OC_COCKPIT_BACKEND_TOKEN" \
  -H 'X-OC-Principal: founder' -H 'X-OC-Principal-Kind: founder' \
  http://127.0.0.1:8948/v1/snapshot
```

## Cockpit 主机

配置 `cockpit/.env`：

```dotenv
OC_COCKPIT_BACKEND_URL=http://<core-tailnet-ip>:8948
OC_COCKPIT_BACKEND_TOKEN=<private-token>
OC_LOGIN_USER=founder
OC_LOGIN_PASSWORD=<strong-password>
OC_COOKIE_SECURE=1
```

然后运行：

```bash
docker compose -f cockpit/docker-compose.yml config
docker compose -f cockpit/docker-compose.yml up -d --build
```

## 发布前门禁

```bash
uv run contexture check
uv run python -m cockpit.backend.selftest_snapshot
uv run python tools/verification/agent_interface_gate.py offline
npm --prefix cockpit/gateway run smoke
npm --prefix cockpit/panel run build
docker compose config
docker compose -f cockpit/docker-compose.yml config
```

任何 snapshot 来源不可达时，Backend 会在 `sources` 中显式标红；Panel 不回退到缓存或旧进程。
