# Hermes — 常驻 Agent Provider

`hermes/` 只拥有 One-Creator 使用的 Hermes Provider 运行子系统：上游 overlay 构建、
tracked patch、Provider 特有 entrypoint/probe，以及与这些产物直接相关的 runbook。

## 终态定位

OC 有三条使用主线路，Hermes 在第三条承担完整的常驻响应职责：

1. **交互式 Hand**：统一在 Omnigent Workbench 管理 Agent 与多 Session；
2. **Task 自动执行**：Prefect 调度 Omnigent Session；
3. **常驻 Hermes**：Conversation 负责 Cockpit 助理 Session；Information 以 InfoInteractionOfficer 处理外部信息；Cron 负责无人值守触发和执行。

前两条不要求经过 Resident Hermes；作为一种 Hand 的 Hermes 仍可被 Omnigent 使用。业务读写都经过
OC App Module API；各实例 Home 保存自己的 Provider-native 配置、Session、cron、IM 状态与凭据，
不成为 OC 业务数据库。Cockpit 与 WebUI 进入同一个 Resident，不建立 `oc-cockpit` profile 或第二个 Agent。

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

## 不属于这里

- 通用人工 Agent/Session 工作台与自动 Task 执行：属于 Omnigent + `hands/` + `automation/`；
- Cockpit/OC App 的入口 UI 与 principal 授权：分别属于 `cockpit/` 和 `oc_app/`；
- 自动 Task 的 Prefect flow：`automation/`；Host/Harness/Session：`hands/`；
- Role、Profile、Skill：OC App 的 Team domain；
- Provider Home、登录态、session 与备份：Storage custody；
- 全系统端口、网络、卷和服务装配：`ops/`；
- Lark MCP、DERP 与 Router 等共享能力：`substrate/`；Happy 远程会话 relay：`hands/remote_access/`。

## 构建与部署

构建资产的唯一入口是 `hermes/build/...`。`ops/deploy/up.sh` 构建 pinned upstream base，再通过根 Compose 薄入口
装配全栈，并从 `hermes/instances/cron/system_jobs/` reconcile Cron 实例的系统任务。系统 cron 不属于 Distribution；
Provider Home 中只保存 Operations 安装出的运行副本。旧的顶层 `infra/` 路径已经退役，不提供兼容链接。

所有实例共用一份 pinned Hermes 核心与 overlay 镜像，各自在 `instances/<kind>/` 保存薄装配，并隔离
Home、凭据、Session 和工作区。Conversation、Team 与 Cron 服务都常驻；模型只在收到回合或到期任务时运行。
Team 和 Information 的 Agent 工具面限于各自声明的 OC App Contexture scope 与受控公网检索，MCP 工具没有实际注册时会在模型创建前拒绝 Run。
未来 Goal/Project 只有出现真实场景时才增加同级实例，不复制 Hermes 底座。

## 边界验证

```bash
python3 hermes/selftest_layout.py
```

完整迁移顺序见
[`docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md`](../docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md)。
