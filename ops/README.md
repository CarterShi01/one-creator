# Operations — 系统运行与交付面

`ops/` 负责把 `oc_app`、`runner`、`hermes` 和经过登记的 `external` 运行依赖装配到具体
宿主，并提供统一的部署、观测和恢复入口。它是 conductor，不是这些模块的 owner。

## 只负责四件事

1. **prepare**：校验宿主、环境变量、目录权限、网络和构建前置；
2. **apply**：装配 Compose，执行 up/down/reconcile/release/rollback；
3. **observe**：读取 `oc_app/domains/infra` 的期望状态，对照 Docker/host/network 现实；
4. **recover**：组织裸机恢复、部署回滚和跨模块恢复顺序。

目标结构只在有真实实现时逐步形成：

```text
ops/
├── env/          环境契约与只读 preflight
├── compose/      跨模块部署装配；根 Compose 最终只作薄入口
├── deploy/       up/down/status/reconcile/rollback
├── host/         nginx/systemd/cron/tailscale 宿主接线
├── observe/      doctor、live view、跨组件 probe
├── migrations/  有回滚与 receipt 的一次性部署迁移
└── runbooks/     bootstrap/deploy/rollback/recovery
```

当前这些实现仍在 `infra/deploy/` 与 `infra/governance/`，因为并行中的 OC App 单一门面迁移
正在修改最终服务、端口和 doctor。此目录先固定所有权契约，不抢先搬动其 active files。

## 输入与输出

输入：

- 模块自己的 image/Dockerfile/entrypoint；
- External manifest 中的版本、状态和健康契约；
- `oc_app/domains/infra` 的 Machine/Hand/Component/Expectation/Procedure 声明；
- 宿主本地、gitignored 的环境与 secret values。

输出：

- 正在运行的容器、宿主任务和网络接线；
- 可丢弃的现场 health state；
- 可审计的部署/迁移 receipt 与恢复结果。

## 禁止事项

- 不保存业务模型、授权规则或 WorkItem mutation；
- 不保存第三方源码、模块 Dockerfile 或 Provider Home；
- 不提交 secret value、登录态或真实生产数据；
- 不创建 Compose 之外的第二套服务 registry；
- 不以 `scripts/`、`utils/`、`misc/` 重新形成杂物桶；
- doctor 只报告漂移，不自动修改业务状态。

详细分阶段计划见
[`docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md`](../docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md)。
