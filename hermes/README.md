# Hermes — 常驻 Agent Provider

`hermes/` 只拥有 One-Creator 使用的 Hermes Provider 运行子系统：上游 overlay 构建、
tracked patch、Provider 特有 entrypoint/probe，以及与这些产物直接相关的 runbook。

## 当前内容

| 路径 | 所有权 |
|---|---|
| `build/agent/` | Hermes Agent overlay image；在 pinned upstream base 上安装 Claude Code 和 Provider 运行工具 |
| `build/webui/` | Hermes WebUI overlay image 与 WebUI upstream patch |

Agent API patch 暂仍位于 `infra/build/patches/`：并行中的 OC App 单一门面迁移正在修改其说明，
待该迁移提交后再无冲突地迁入 `hermes/patches/agent/`。

## 不属于这里

- OC 对 Hermes 的身份、授权与 Agent Run 适配：`oc_app/integrations/hermes/`；
- 自动化执行 Worker、ACP driver 和 Prefect flow：`runner/`；
- Role、Profile、Skill：OC App 的 Team domain；
- Provider Home、登录态、session 与备份：Storage custody；
- 全系统端口、网络、卷和服务装配：目标位置 `ops/`；
- Lark MCP、DERP、Happy、Router 等第三方服务：`external/`。

## 构建与兼容路径

当前根 Compose 和 `infra/deploy/up.sh` 仍处于另一迁移的拓扑切换窗口。为保证两个 worktree
并行时零行为变化，旧路径暂时是 canonical tree 的相对符号链接：

```text
infra/build/hermes-agent  -> ../../hermes/build/agent
infra/build/hermes-webui  -> ../../hermes/build/webui
```

新代码和文档应使用 `hermes/build/...`。旧链接只服务当前迁移窗口；完成 `ops/compose` 接线并
更新宿主部署后删除，不能在旧路径重新创建文件。

## 边界验证

```bash
python3 hermes/selftest_layout.py
```

完整迁移顺序见
[`docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md`](../docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md)。
