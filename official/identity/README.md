# official/identity — ContextOctopus 官方后台

团队运营的官方身份服务，官网账户区（`/account`）背后的 `/api/*`。Node/TypeScript，零运行时依赖。

负责：WorkOS 登录、官方会话 `oc_home_session`、官方账号、实例注册/认领、预览支付与激活、
为已归属实例签发一次性身份交接（Ed25519）。

硬边界：**官方后台从不调用任何用户实例的 OC App，也从不设置实例 cookie。**

- WorkOS 回调只建立官方会话并跳回 `return_to`。
- `/api/home/cockpits/:id/open` 一律 303 到 `<实例 origin>/v1/auth/start?return_to=<路径>`，
  由实例经身份交接自行登录；交接回调为 `<实例 origin>/v1/auth/callback`。
- 实例归属只来自认领流程（没有 bootstrap 实例）；没有桌面原生登录（客户端不登录官网）。

## 命令

```bash
npm ci
npm test        # tsc 构建 + node --test
npm start       # node dist/src/server.js
```

## 环境变量

| 变量 | 说明 |
|---|---|
| `OC_IDENTITY_HOST` / `OC_IDENTITY_PORT` | 监听地址，默认 `127.0.0.1:18787`（与私有 OC 的 `127.0.0.1:8787` 隔离；兼容 `OC_PANEL_HOST/PORT`） |
| `OC_SESSION_TTL_SEC`、`OC_COOKIE_SECURE` | 官方会话时长；`OC_COOKIE_SECURE=0` 仅限本地 |
| `OC_IDENTITY_PROVIDER=workos` | 启用 WorkOS；需 `WORKOS_CLIENT_ID`、`WORKOS_API_KEY`、`WORKOS_REDIRECT_URI`、`WORKOS_LOGOUT_RETURN_URI` |
| `OC_HOME_ENABLED=1` | 启用 Home；需 `OC_HOME_PUBLIC_ORIGIN`、`OC_HOME_STATE_DIR`、`OC_HOME_CLAIM_HASH_SECRET_B64`、`OC_HOME_HANDOFF_SIGNING_PRIVATE_KEY_B64` |
| `OC_BILLING_PROVIDER=preview` | 预览支付；需 `OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64`、`OC_HOME_ACTIVATION_ISSUER` |
| `OC_HOME_INSTALLER_*`、`OC_HOME_PERSONAL_RELEASE_*`、`OC_HOME_MARKETPLACE_URL` | 安装选项发布信息（全有或全无） |

已删除（不再读取）：`OC_APP_BASE_URL`、`OC_IDENTITY_ASSERTION_SECRET`、`OC_HOME_BOOTSTRAP_INSTANCE_*`。

`contract/home.ts` 是官网前后端共享的 Home 合同。状态文件 schema 仍为 `contextoctopus.home-state/6`
（保留 `nativeGrants` 字段以兼容现有状态与备份，但不再有任何服务写入它）。
