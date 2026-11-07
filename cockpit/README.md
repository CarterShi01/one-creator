# Cockpit

Cockpit 是 OC 面向人的生命周期投影，不是业务后端或第二套权限系统。浏览器只连接 Gateway；Panel 从
OC App 的显式 Human HTTP 路由组装页面 DTO；所有业务裁决仍由 owner Module 完成。

```text
Browser → gateway/ → panel/ → OC App /v1/* → Module API
                         └── resources/role-map/（构建期双 MCP Role 图谱）
```

目录：

- `contract/`：Panel、Workspace kernel 与两端共用的 TypeScript 合同；
- `gateway/`：公网边缘、session/cookie 与受控转发；
- `panel/`：页面资源组装、Agent 中继、Role 图谱校验与服务端投影；
- `workspace/`：不依赖平台入口的共享产品 kernel（路由、身份门、查询/状态、UI 与全部业务工作面）；
- `desktop/`：独立 React 客户端源码、依赖锁与 `dist` 产物；客户端业务能力优先，Web 可以滞后；
- `web-next/`：浏览器/手机、公开 Account/setup adapter、UI contract 与系统 Persona Journey；
- `release-remote.sh`、`docker-compose.yml`：北京部署入口。

两端保留“消息 / 外部 Agent / Agent / 空间 / 系统”五个一级入口与所有现有子工作面，展示 OC 拥有的事实与治理。
外部 Agent 在自己的客户端管理模型、Session、MCP 和 Connector；Cockpit 不提供供应商聊天 relay。
Provider/Offer/Connection 的报告事实位于“系统 → 信息集成”，机器、Agent、程序和成员准入位于
“系统 → 接入与权限”。“知识 → 记忆”统一提供
“资料库 / 长期记忆 / 任务记录”三个三级工作视角。

权威设计见 [`docs/design/30-interfaces/cockpit.md`](../docs/design/30-interfaces/cockpit.md)；运行拓扑见
[`docs/design/00-system/topology.md`](../docs/design/00-system/topology.md)；发布程序见
[`docs/cockpit-one-command-release.md`](../docs/cockpit-one-command-release.md)。历史 bus、Brain MCP 与 Task
Plane 计划只保留在 Git 历史，不在本目录维持第二套设计。

常用验证：

```bash
npm --prefix cockpit/panel run build
npm --prefix cockpit/workspace run typecheck
npm --prefix cockpit/desktop run build
npm --prefix cockpit/web-next run verify
npm --prefix cockpit/web-next run check:release
bash e2e/run.sh check
```

前端 clean install 顺序：`workspace` → `desktop` → `web-next`，每个目录都有独立
`package-lock.json`。Desktop 发布不要求 Web 依赖或源码；Web 为兼容已有桌面 hint 可消费
Desktop shell。生产入口仍是所选 OC HTTPS origin 的 `/cockpit?surface=desktop`，独立客户端
静态资产前缀为 `/_oc_desktop/`；身份、cookie、CSRF 与 API 不换 origin。
