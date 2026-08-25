# Hermes — 常驻 Agent Provider

`hermes/` 只拥有 One-Creator 使用的 Hermes Provider 运行子系统：上游 overlay 构建、
tracked patch、Provider 特有 entrypoint/probe，以及与这些产物直接相关的 runbook。

## 当前内容

| 路径 | 所有权 |
|---|---|
| `build/agent/` | Hermes Agent overlay image；在 pinned upstream base 上安装 Claude Code 和 Provider 运行工具 |
| `build/webui/` | Hermes WebUI overlay image 与 WebUI upstream patch |
| `patches/agent/` | Hermes Agent API 的 tracked、可重复应用的 upstream patch |

## 不属于这里

- OC 对 Hermes 的身份、授权与 Agent Run 适配：`oc_app/modules/agent_run/adapters/`；
- 自动化执行 Worker、ACP driver 和 Prefect flow：`runner/`；
- Role、Profile、Skill：OC App 的 Team domain；
- Provider Home、登录态、session 与备份：Storage custody；
- 全系统端口、网络、卷和服务装配：`ops/`；
- Lark MCP、DERP、Happy、Router 等第三方服务：`external/`。

## 构建与部署

构建资产的唯一入口是 `hermes/build/...`；补丁的唯一入口是 `hermes/patches/...`。
`ops/deploy/up.sh` 负责幂等应用补丁、构建 pinned upstream base，再通过根 Compose 薄入口
装配全栈。旧的顶层 `infra/` 路径已经退役，不提供兼容链接。

## 边界验证

```bash
python3 hermes/selftest_layout.py
```

完整迁移顺序见
[`docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md`](../docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md)。
