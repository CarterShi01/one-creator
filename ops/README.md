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
├── deploy/reconcile_host_cron.py      幂等维护 OC 自有宿主 cron 块
├── schedules/hermes/                  核心机 Resident Hermes 系统 schedule 声明、wrapper 与 reconciler
├── host/nginx/                        nginx 宿主接线说明
├── migrations/infra-to-ops-host-paths.sh  旧宿主 cron 路径的显式迁移/回滚
└── observe/                           doctor 与声明驱动的现场视图
```

第三方服务自己的 Dockerfile、独立 Compose 与说明留在对应 `external/<kind>/<runtime>/`。
OC App 与 Runner 各自拥有运行镜像；Operations 只引用，不复制。

Hermes 的常驻身份在 Compose 中只有 `hermes-agent`；WebUI 和 Cockpit Action 共用该 Gateway、
Provider Home 与完整工具面。`hermes-schedule` 和 `hermes-provider` 是窄合同内网 sidecar：
前者在 Hermes runtime 内管理物理 cron，后者投影 provider metadata；OC App 只通过显式 URL
调用，不挂载 Provider Home。sidecar 不构成第二个 Agent 或业务服务。

定时任务分两类。用户创建的 schedule 归 OC Schedule Module，经 Provider API 管理；核心机自身必须
存在的运营任务归 Operations，在 `schedules/hermes/jobs.json` 声明，由部署 reconciler 幂等安装到
Provider Home。Home 中的脚本只是部署副本，Distribution 不拥有这些核心机运行态。

## 操作入口

```bash
./ops/deploy/up.sh
./ops/deploy/ensure_hermes_api_server.sh
python3 ops/deploy/reconcile_host_cron.py --check
docker exec oc-hermes-agent /opt/hermes/.venv/bin/python /one-creator/ops/schedules/hermes/reconcile.py --check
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
- `oc_app/modules/infra` 的 Machine 声明，以及 `oc_app/modules/operations` 的 Deployed Unit/Expectation 目录；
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
