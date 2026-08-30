# Hermes — 常驻 Agent Provider

`hermes/` 只拥有 One-Creator 使用的 Hermes Provider 运行子系统：上游 overlay 构建、
tracked patch、Provider 特有 entrypoint/probe，以及与这些产物直接相关的 runbook。

## 终态定位

OC 有三条使用主线路，Hermes 在其中承担不同角色：

1. **交互式 Hand**：Hermes 是 Claude Code、Codex 的平级可选项，通过 OC App MCP 使用逻辑工作空间；
2. **Task 自动执行**：Prefect 调度 Omnigent Session，Hermes 可以作为被驱动的 Hand；
3. **常驻 Hermes**：Hermes 是外部事件、定时触发和 Cockpit Action Chat 的 Resident Provider。

前两条允许替换 Hand kind，第三条是 Hermes 的常驻职责。无论从哪条线路进入，业务读写都经过 OC App
Module API；Hermes Home 只保存 Provider-native 配置、会话、cron 与凭据，不成为 OC 业务数据库。
`hermes-agent`、固定 `oc-cockpit` profile 和 Schedule API 可以是隔离进程，但共同实现这一 Resident
Provider 身份。

## 当前内容

| 路径 | 所有权 |
|---|---|
| `build/agent/` | Hermes Agent overlay image；在 pinned upstream base 上安装 Claude Code 和 Provider 运行工具 |
| `build/webui/` | Hermes WebUI overlay image 与 WebUI upstream patch |
| `patches/agent/` | Hermes Agent API 的 tracked、可重复应用的 upstream patch |
| `schedule_service.py` | 内网物理 Schedule Provider API；让纯 OC App 镜像无需导入 Hermes runtime |
| `provider_service.py` | metadata-only Provider API；解释原生 usage，避免 OC App 扫描 Provider Home |

## 不属于这里

- OC 对 Hermes 的身份、授权与 Agent Run 适配：`oc_app/modules/agent_run/adapters/`；
- 自动 Task 的 Prefect flow：`automation/`；Host/Harness/Session：`hands/`；
- Role、Profile、Skill：OC App 的 Team domain；
- Provider Home、登录态、session 与备份：Storage custody；
- 全系统端口、网络、卷和服务装配：`ops/`；
- Lark MCP、DERP 与 Router 等共享能力：`substrate/`；Happy 远程会话 relay：`hands/remote_access/`。

## 构建与部署

构建资产的唯一入口是 `hermes/build/...`；补丁的唯一入口是 `hermes/patches/...`。
`ops/deploy/up.sh` 负责幂等应用补丁、构建 pinned upstream base，再通过根 Compose 薄入口
装配全栈，并从 `hermes/scheduling/system_jobs/` reconcile 核心机系统 cron。系统 cron 不属于 Distribution；
Provider Home 中只保存 Operations 安装出的运行副本。旧的顶层 `infra/` 路径已经退役，不提供兼容链接。

## 边界验证

```bash
python3 hermes/selftest_layout.py
```

完整迁移顺序见
[`docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md`](../docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md)。
