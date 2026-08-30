# Panel — OC App 的人用适配面

Panel 只负责浏览器交互、输入校验和页面投影。账号、会话、授权、Snapshot、Project Task、Agent Session、
Distribution 等事实都由 OC App 的统一 REST 门面提供；Panel 不持有私有上游 token，也不自行签发身份。

```text
Browser → Panel /api/* → OC App :8932/v1/*
          HttpOnly cookie ────────┘ (Account 签发的 oc1 opaque session)
```

主要配置：

| 变量 | 默认 | 说明 |
|---|---:|---|
| `OC_APP_BASE_URL` | 空 | 必填，OC App 唯一根地址 |
| `OC_PANEL_HOST` / `OC_PANEL_PORT` | `127.0.0.1` / `8787` | Panel 监听地址 |
| `OC_SESSION_TTL_SEC` | `604800` | Cookie `Max-Age`；真实会话有效期仍由 Account 决定 |
| `OC_COOKIE_SECURE` | `1` | 公网 HTTPS 必须保持开启 |
| `OC_PANEL_PUBLIC_URL` | 空 | 展示给用户的安装命令来源地址 |

验证：

```bash
npm run build
npm run smoke
uv run python -m oc_app.tests.check_panel_single_facade
```
