# Hermes — 独立日常常驻 Agent mock

本目录拥有独立 Hermes mock 的运行子系统：上游 overlay、tracked patch、原生状态桥、
五个角色实例、私有 facade、迁移及部署入口。它继续承担日常工作，不是测试结束后必须下线的服务。
OC 产品不打包或启动它；五个普通身份通过公开 OC MCP 使用 OC，不读取 OC 私有模块、数据库或 Home。

## 当前定位与两阶段顺序

OC 有三条使用主线路，Hermes 在第三条承担完整的常驻响应职责：

1. **交互式 Hand**：统一在 Omnigent Workbench 管理 Agent 与多 Session；
2. **Task 自动执行**：Prefect 调度 Omnigent Session；
3. **外部常驻 Agent**：独立 Hermes 的 Conversation、Cron、Information、Notebook、Team
分别承担对话、无人值守执行、信息、笔记和团队协作；Muse/Grok Bot 将来可以替换或并存。

前两条不要求经过 Resident Hermes；作为一种 Hand 的 Hermes 仍可被 Omnigent 使用。业务读写都经过
公开 OC MCP；各实例 Home 保存自己的 Provider-native 配置、Session、cron、IM 状态与凭据，
不成为 OC 业务数据库。独立 mock UI/facade 与上游 WebUI 使用同一个 Conversation Home；
不借用 OC Cookie，也不创建第二个对话 Agent。

阶段一完成部署隔离、验证并推送 master 后，阶段二才集中全部 Hermes 专用代码和资产到根目录
hermes/。当前独立 UI 仍从 [Cockpit 前端工程](../cockpit/web-next/package.json) 的
`build:mock-hermes` 构建；这是待迁移的物理位置，不是 OC 产品内置 UI，也不是阶段二已经完成。
本树的离线测试证据不代表已提交、推送、部署或生产验收。

## 当前内容

| 路径 | 所有权 |
|---|---|
| `build/agent/` | Hermes Agent overlay image；在 pinned upstream base 上安装 Claude Code 和 Provider 运行工具 |
| `build/webui/` | Hermes WebUI overlay image 与 WebUI upstream patch |
| `provider_service.py` | metadata-only Provider API；解释原生 usage，避免 OC App 扫描 Provider Home |
| `patches/agent/` | Resident native Session/run HTTP seam 的 tracked upstream patch；只补上游缺失合同 |
| `instances/conversation/` | 对话实例的客户端、compose、身份、Home 与 WebUI |
| `resource_agents/` | Team、未来 Goal/Project 专属 API-only 实例共用的生命周期、MCP 就绪门禁、预算与运行回执机制 |
| `instances/team/` | Team 实例的 compose、身份、能力入口和资源记录绑定；不保存 Team 业务规则 |
| `instances/information/` | Information 实例的独立 Home、InfoInteractionOfficer 绑定、事件 Run 和 Contexture scope |
| `instances/cron/` | Cron 实例、Schedule Provider API、独立 Home/ticker 与 source-controlled system jobs |
| `api/resource_agent_client.py` | 专属实例共用的 Session、Run、控制与日程传输 |
| `integrations/skills_hub/` | 对 Hermes 原生 Skills Hub 的无模型、一次性工具桥 |
| `mock/operate.py` | 独立 plan/render/build/up/verify/stop 与 migration-plan；不调用 core apply |
| `mock/migrate.py`、`mock/preflight.py` | owner 的只复制迁移、角色布局和私有启动配置门禁 |
| `mock/facade.py` | 独立 origin、登录和同源原生对话代理；不复用 OC Cookie |
| `resident_sender.py`、`reporting.py` | 公开 Resident 四类元数据 report、持久 outbox 和精确回执 |

## 不属于这里

- 通用人工 Agent/Session 工作台与自动 Task 执行：属于 Omnigent + `hands/` + `automation/`；
- OC 产品 UI 与 principal 授权：分别属于 `cockpit/` 和 `oc_app/`；Hermes 独立 UI 暂存 Cockpit，阶段二迁入本目录；
- 自动 Task 的 Prefect flow：`automation/`；Host/Harness/Session：`hands/`；
- Role、Profile、Skill：OC App 的 Team domain；
- Provider Home、登录态、session 与备份：Storage custody；
- OC 全系统端口、网络、卷和服务装配：`ops/`；独立 mock 装配由本目录的 `mock/operate.py` 拥有；
- Lark MCP、DERP 与 Router 等共享能力：`substrate/`；Happy 远程会话 relay：`hands/remote_access/`。

## 构建与部署

**唯一独立生命周期入口为 [mock/operate.py](mock/operate.py)**，不是 core 的 up/apply/release。
先读 [部署、迁移、验收与回滚手册](../docs/runbooks/hermes-mock-deployment.md)。`plan`、`render`、
`migration-plan` 不启动容器；`build/up/verify/stop` 必须显式 `--confirm-runtime`。
`up` 要求独立 mode-0600 私有 env、五个已准备好的原生 Home、普通身份和 Provider 注册、独立 UI 制品。
只解析该文件一次，不继承 shell 的模型/身份/Compose 覆盖；拒绝 ambient Docker 控制，固定本机 Unix socket。

八个服务为五角色、上游 Conversation WebUI、conversation-reporter、mock-facade；独立网络，不挂载 OC
私有源码/数据。Conversation Home 在 state 根的 conversation/，其余角色在各自 role/home/，保留
receipts/ 与 workspaces/；详见手册布局。源锁和补丁固定不等于 OCI/apt/npm/pip 依赖全部可复现。

**启动不会自动 reconcile Cron，不会暂停或覆盖同名旧日程。** 日程变更是 owner 审查后的独立操作。
原生 execution ledger 与 outbox 保存稳定 Run ID、每目标序号和回执，不能删除它们解决冲突；
tick/health 或旧 `last_status` 不等于某次任务成功。旧 Home/数据保留，迁移不删除、不移动、不覆盖。

## 边界验证

```bash
python3 hermes/selftest_layout.py
```

最新实现证据与限制见 [mock/INTEGRATION.md](mock/INTEGRATION.md) 顶部；旧条目是历史，不能覆盖最新修正。
56 项 Hermes unittest 和阶段一 21/21 离线入口（含 94 项 unittest）是不同批次，不代表浏览器、
原生运行、amd64/arm64 镜像和部署机实测通过；这些仍须按部署手册逐项验收。
