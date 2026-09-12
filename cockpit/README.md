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
- `web/`：仍在 `oc` 独立产品入口运行的 Legacy React 界面和 Playwright UI contract；
- `web-next/`：在 `oc-next` 独立产品入口运行的 Cockpit Next 界面、UI contract 与唯一系统 Persona Journey；
- `release-remote.sh`、`docker-compose.yml`：北京部署入口。

Cockpit Next 把“消息”和“助理”保留为两个一级入口：消息是虚拟秘书筛选后递交给用户的关注面；助理代表
秘书本身，二级页依次为“对话 / 自动化 / 能力与连接”。能力与连接读取 Information API，展示
Information Hermes 与 InfoInteractionOfficer 的能力及下游连接。工作台包含“运行中心 / 执行现场”。

权威设计见 [`docs/design/30-interfaces/cockpit.md`](../docs/design/30-interfaces/cockpit.md)；运行拓扑见
[`docs/design/00-system/topology.md`](../docs/design/00-system/topology.md)；发布程序见
[`docs/cockpit-one-command-release.md`](../docs/cockpit-one-command-release.md)。历史 bus、Brain MCP 与 Task
Plane 计划只保留在 Git 历史，不在本目录维持第二套设计。

常用验证：

```bash
npm --prefix cockpit/panel run build
npm --prefix cockpit/web run build
npm --prefix cockpit/web run lint
npm --prefix cockpit/web run test:ui-contract -- ui-contract/contracts.spec.ts ui-contract/ui-actions.spec.ts
npm --prefix cockpit/web-next run verify
npm --prefix cockpit/web-next run check:release
bash e2e/run.sh contract
```
