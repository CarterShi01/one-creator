# Panel — OC App 的人用适配面

Panel 只负责浏览器交互、输入校验和页面投影。账号、会话、授权、Snapshot、Project Task、Agent Session、
Distribution 等事实都由 OC App 的统一 REST 门面提供；Panel 不持有私有上游 token，也不自行签发身份。

```text
Official: Browser → WorkOS AuthKit → Home session
Private:  Browser → official one-time handoff → Cockpit → local Account session
```

WorkOS credentials exist only in official Home. A distributed private Panel
uses `home_handoff`, verifies an Ed25519 token with the official public key,
then signs the existing local Account assertion with a per-Instance HMAC
secret. No official private key or WorkOS API key enters a user's Instance.

`GET /api/setup` is an anonymous, bounded `oc.agent-setup/1` projection of the
same Distribution-owned OC App endpoint. It forwards no browser cookie or human
authorization, follows no redirects, rejects a noncanonical/mismatched selected
OC origin and responses over 32 KiB, and never substitutes documentation for a
missing contract (503). Software availability and signed/pinned release truth
remain Distribution-owned; `/oc` and `/oc.ps1` stay the existing bootstrap
entrances, not an invented central CDN. The human `/setup` page tells an existing
Agent to detect its environment and execute enrollment. MCP and optional Host
execution consent remain separate; `/link` retains private Account authority.

主要配置：

| 变量 | 默认 | 说明 |
|---|---:|---|
| `OC_APP_BASE_URL` | 空 | 必填，OC App 唯一根地址 |
| `OC_PANEL_HOST` / `OC_PANEL_PORT` | `127.0.0.1` / `8787` | Panel 监听地址 |
| `OC_SESSION_TTL_SEC` | `604800` | Cookie `Max-Age`；真实会话有效期仍由 Account 决定 |
| `OC_COOKIE_SECURE` | `1` | 公网 HTTPS 必须保持开启 |
| `OC_PANEL_PUBLIC_URL` | 空 | 展示给用户的安装命令来源地址 |
| `OC_IDENTITY_PROVIDER` | 空 | 官方为 `workos`，私有 Instance 为 `home_handoff`；不提供密码兼容入口 |
| `WORKOS_CLIENT_ID` / `WORKOS_API_KEY` | 空 | 仅进入官方 Panel 服务端，绝不进入浏览器镜像 |
| `WORKOS_REDIRECT_URI` | 空 | 必须与 WorkOS Staging/Production Redirect URI 精确一致 |
| `WORKOS_LOGOUT_RETURN_URI` | 空 | WorkOS 会话退出后的官网地址 |
| `OC_IDENTITY_ASSERTION_SECRET` | 空 | Panel 与私有 OC App 之间的 32+ byte 独立 HMAC 密钥 |
| `OC_OFFICIAL_HOME_ORIGIN` | 空 | 私有模式使用的官方 HTTPS Home origin |
| `OC_PRIVATE_PUBLIC_ORIGIN` | 空 | 私有 Cockpit 的 HTTPS origin；本机可为 loopback HTTP |
| `OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64` | 空 | 官方 handoff Ed25519 公钥 PEM 的 base64 |

验证：

```bash
npm run build
npm run smoke
uv run python -m oc_app.tests.check_panel_single_facade
```
