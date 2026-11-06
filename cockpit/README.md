# Cockpit

Cockpit 是 OC 面向人的生命周期投影，不是业务后端或第二套权限系统。浏览器只连接 Gateway；Panel 从
OC App 的显式 Human HTTP 路由组装页面 DTO；所有业务裁决仍由 owner Module 完成。

```text
Browser → gateway/ → panel/ → OC App /v1/* → Module API
                         └── resources/role-map/（构建期双 MCP Role 图谱）
```

目录：

- `contract/`：Panel 与 Web 共用的 TypeScript 合同；
- `gateway/`：公网边缘、session/cookie 与受控转发；
- `panel/`：页面资源组装、Agent 中继、Role 图谱校验与服务端投影；
- `web-next/`：唯一 Cockpit Web 界面、UI contract 与系统 Persona Journey；
- `release-remote.sh`、`docker-compose.yml`：北京部署入口。

Cockpit Next 围绕“消息 / 自动化 / 工作台 / 空间 / 知识 / 系统”展示 OC 拥有的事实与治理。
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
npm --prefix cockpit/web-next run verify
npm --prefix cockpit/web-next run check:release
bash e2e/run.sh check
```
