# Operations — 系统运行与交付面

`ops/` 负责把 `oc_app`、`runner`、`hermes` 和经过登记的 `external` 运行依赖装配到具体
宿主，并提供统一的部署、观测和恢复入口。它是 conductor，不是这些模块的 owner。

## 只负责四件事

1. **prepare**：校验宿主、环境变量、目录权限、网络和构建前置；
2. **apply**：装配 Compose，执行 up/down/reconcile/release/rollback；
3. **observe**：读取 `oc_app/modules/infra` 的期望状态，对照 Docker/host/network 现实；
4. **recover**：组织裸机恢复、部署回滚和跨模块恢复顺序。

当前结构：

```text
ops/
├── compose/stack.yml                  跨模块部署装配；根 Compose 是薄入口
├── deploy/up.sh                       构建并拉起全栈
├── deploy/ensure_hermes_api_server.sh Hermes API 接线与验证
├── host/nginx/                        nginx 宿主接线说明
├── migrations/infra-to-ops-host-paths.sh  旧宿主 cron 路径的显式迁移/回滚
└── observe/                           doctor 与声明驱动的现场视图
```

第三方服务自己的 Dockerfile、独立 Compose 与说明留在对应 `external/<kind>/<component>/`。
OC App 与 Runner 各自拥有运行镜像；Operations 只引用，不复制。

Hermes 的常驻身份在 Compose 中按故障域拆为默认 Gateway、固定 `oc-cockpit` backend 与
`hermes-schedule` 内网 Provider API。后者在 Hermes runtime 内管理物理 cron；OC App 只通过
`OC_HERMES_SCHEDULE_URL` 调用，不挂载 Provider Home。三者是同一个 Resident Provider 的运行单元，
不是三套业务服务。

## 操作入口

```bash
./ops/deploy/up.sh
./ops/deploy/ensure_hermes_api_server.sh
python3 ops/observe/doctor.py --no-alert
python3 ops/observe/infra_view.py
# 默认只检查；确认窗口与回滚路径后才显式 apply
./ops/migrations/infra-to-ops-host-paths.sh --check
./ops/migrations/infra-to-ops-host-paths.sh --apply
```

## 输入与输出

输入：

- 模块自己的 image/Dockerfile/entrypoint；
- External manifest 中的版本、状态和健康契约；
- `oc_app/modules/infra` 的 Machine/HandSeat/Component/Expectation/Procedure 声明；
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
