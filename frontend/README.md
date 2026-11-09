# Frontend（Cockpit）

Cockpit 是 OC 面向人的生命周期投影，不是业务后端或第二套权限系统。浏览器与桌面客户端都直接调用
OC App 的人类 API `/v1/*`（会话 cookie `oc_session`，`/v1/me`、`/v1/auth/*`、`/v1/server-info`、
`/v1/system/role-map`）；页面所需的组合由客户端视图层在本地完成；所有业务裁决仍由 owner Module 完成。

```text
Web / Client → workspace/（视图层 query/views）→ OC App /v1/* → Module API
```

目录：

- `contract/`：Workspace kernel 与两端共用的 TypeScript 合同；
- `frontend-core/`：路由与工作面解析；
- `workspace/`：不依赖平台入口的共享产品 kernel（路由、身份门、查询/状态、`query/views` 视图层、UI 与全部业务工作面）；
- `client/`：客户端界面（`@frontend/client`；整体打包进 Electron 安装包，由 `frontend/client/host`（Electron 主进程与打包）的 `npm run app:build` 复制到 `frontend/client/host/app`，从 `oc-app://workspace` 加载）；
- `web/`：网页版（浏览器/手机 `/m`、`/setup` `/link` 设备接入）、UI contract 与系统 Persona Journey。

服务端部署见 `deployment/personal`（Edge 只提供网页版静态文件并把 `/v1`、`/mcp`、分发路径转给 OC App）；
官方账号与身份服务见 `official/identity`。

两端保留“消息 / 外部 Agent / Agent / 空间 / 系统”五个一级入口与所有现有子工作面，展示 OC 拥有的事实与治理。
外部 Agent 在自己的客户端管理模型、Session、MCP 和 Connector；Cockpit 不提供供应商聊天 relay。

权威设计见 [`docs/design/30-interfaces/cockpit.md`](../docs/design/30-interfaces/cockpit.md) 与
[`docs/briefs/contextoctopus-frontend-restructure-design.md`](../docs/briefs/contextoctopus-frontend-restructure-design.md)。

常用验证：

```bash
npm --prefix frontend/workspace run typecheck
npm --prefix frontend/workspace test
npm --prefix frontend/client run build
npm --prefix frontend/web run verify
bash e2e/run.sh check
```

前端 clean install 顺序：`workspace` → `client` / `web`，每个目录都有独立 `package-lock.json`。
