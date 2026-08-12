# Cron 迁移与 Runner 自动降级实施执行文档

> 状态：已完成（2026-08-12）
>
> 基线：2026-08-12 `master`
> 设计：[`../design/cron-runner-placement.md`](../design/cron-runner-placement.md)

## 0. 完成定义

本计划只有同时满足以下结果才算完成：

1. Team 可声明 Role 原生 Hand 之外的显式 fallback，且 schema/validator/查询同源；
2. Hermes Role 也进入统一 Runner 候选面；
3. Brain 以 WorkItem policy、Runner 心跳/健康/容量与 Role placement 做服务端选择；
4. fallback 只领新卡，本 Runner 已持有的租约可继续恢复；
5. Workflow cron 产出的 WorkItem 是 `mode-a`、owner 正确、周期幂等并 kick Runner；
6. Notebook 两条 Profile agent cron 迁成 Workflow producer；废弃 watcher/backup 不再报错；
7. 保留的确定性 cron 可运行；
8. 核心机三个 Runner 心跳、自动路由与 Cockpit 投影经现场验证；
9. 文档、TODO、部署件与代码事实一致，相关测试全绿。

## 1. 现有能力复用清单

| 需要 | 已有 authority | 本次只补什么 |
|---|---|---|
| Role→原生 Hand | `team/core/roster.yaml labels.hand` | `execution.fallback_hands` |
| 具体席位声明 | `infra/core/hands.yaml` | 不新增 registry |
| 在线/健康/容量 | `oc.db.runner_node` + heartbeat | schedulable 查询/选择 |
| 唤醒 | `runner_kick` | producer 落图后调用 |
| 自动化授权 | WorkItem `autonomy/execution_policy` | Workflow 编译写入 |
| 任务领取与防双跑 | `work_lease` | placement 放在 claim 前；保留 owned lease |
| 外部执行恢复 | `runner_execution` | 不改 authority |
| 固定流程 | `workflows/*.yaml` + graph writer | cron 契约与两个模板 |
| Profile 能力 | Hermes Profile materialization | 移除 Profile 私有调度职责 |

禁止新增 Task queue、Runner SQLite、调度 daemon、Profile 状态机或 heartbeat Git store。

## 2. 有序实施步骤

### P0 — 基线与 cron 盘点

- [x] 确认最新代码/部署 checkout/运行容器；
- [x] 核对 Team、WorkItem、Runner、Storage、Workflow 现有契约；
- [x] 通过 Hermes `jobs.json` 和 CLI 盘点 9 条根 job、2 条 Profile job；
- [x] 确认 `runner_node`/Cockpit 已存在，避免重造。

验收：设计文档中的现状表能逐项回指代码或运行态。

### P1 — Team Execution Placement

- [x] `roster.schema.json` 增加 Role `execution.fallback_hands`；
- [x] resolver 的 role view 暴露 execution；
- [x] `validate_roster.py` 校验 fallback Hand 外键、唯一性与非原生；
- [x] `team_tools.role_placements(role)` 派生原生 + fallback 顺序；
- [x] 给需要 mode-a 自动降级的 CC Role 显式增加 Hermes fallback；
- [x] 补 Team selftest。

验收：未声明 fallback 的 Role 不会被其他 Hand 领取；`dev` 的原生层仍是 Claude Code。

### P2 — Brain 服务端路由

- [x] 统一候选面纳入所有合法 Role（包括 Hermes）；
- [x] 增加 runner routing 模块，复用 `runner_node.list_nodes`；
- [x] schedulable 判据覆盖 freshness/health/capacity/project/allowed seat；
- [x] 支持 WorkItem preferred seat；
- [x] 新卡按第一可用 placement 层选择；
- [x] 已由本 Runner 持有的鲜活 lease 绕过重新放置，但仍过 mode-a/allow-list 硬门；
- [x] Runner 首轮 poll 前先 heartbeat；
- [x] 领取响应公开聚合 routing counters；
- [x] 补 native/fallback/recovery/offline/capacity 测试。

验收：primary online 时 fallback 领不到；primary offline/blocked/full 时显式 fallback 可领；旧 lease 不搬家。

### P3 — Workflow 自动化生产契约

- [x] Workflow schema validator 支持 `automation.mode/preferred_hand_refs/allowed_hand_refs`；
- [x] WorkItem draft 写入 autonomy 与 Hand policy；
- [x] producer owner 使用认证 principal；
- [x] 增加 `work_workflow_start`：Hermes 只提交固定模板/run id，Brain 在 Storage authority 内实例化；
- [x] 实例化成功后 best-effort runner kick；
- [x] cron wrapper 使用稳定 ISO 周期 run id，不再传错误的项目板 `--board`；
- [x] cron/event 自动流程补 mode-a 声明；
- [x] 补幂等、owner、policy、kick 与 Producer 边界测试。

验收：同一周触发两次只产生一个 WorkItem/root graph，且 founder Runner 可见。

### P4 — Cron 迁移与清理

- [x] 新增 notebook gardener/synthesizer 单卡 Workflow 与薄 wrapper；
- [x] 安装/更新 Git 中有 authority 的 cron wrapper 到 Provider Home；
- [x] 用 CLI 注册两条根级 no-agent producer；
- [x] 用 CLI 删除两条 Profile agent cron；
- [x] 删除 `wf-resume-watch`；
- [x] 删除失效的 `hermes-home-backup`；
- [x] 修复并运行 `idea-top3-lark`；
- [x] 五条 weekly producer 手工触发并验证成功，同周期重复触发返回 `deduped=true`；
- [x] 暂停旧 `oc-reflux-reflect`，以免继续绕过 WorkItem 直接运行 Agent；后续只在 producer 迁完后恢复。

验收：启用 job 中无已知必然失败项；Profile job 清零；业务 agent 不在 cron 进程直接运行。

### P5 — 验证、部署与收口

- [x] Team/Workflow/Brain/Runner 相关 selftest 全绿；
- [x] 部署 Brain/Runner/cron wrapper；
- [x] 三个核心 Runner Node 均在线且 health/capacity 正常；
- [x] 现场 mode-a Workflow 验证原生 Hermes placement，且 `researcher` 在 CC 满载时由 Hermes fallback 领取；
- [x] Cockpit snapshot 可见 Runner 状态；
- [x] 更新 `automation-runner.md`、`SCHEMA.md`、`TODO.md` 与本设计/执行文档；
- [x] 检查 git diff、提交并推送 `master`。

## 3. 回滚与安全

- Team fallback 声明可单独删除，原生 `labels.hand` 不变；
- 路由异常时设 `OC_DISPATCH_BY_OWNER` 不能绕过自动化/lease 硬门；应回滚代码而非放宽门；
- Cron 迁移前保留 job id 清单，只有新 wrapper 验证后才 remove 旧 job；
- Presence DB 不迁移业务数据，回滚不会触及 WorkItem/Card/lease；
- 测试 WorkItem 使用稳定 probe id 并在验证后 cancel/archive，不复用真实业务卡。

## 4. 实施记录

2026-08-12 核心机实施回执：

- Brain/Hermes/Runner 已按当前 checkout 重建；Hermes Runner 同时声明 `one-creator` 与
  `notebook-manager`，Notebook 仓以 `/notebook` 挂载；
- `work_runner_nodes` 与 `/cockpit/snapshot` 均显示 `hermes-core-01`、`core-claude-login-01`、
  `core-codex-login-01` 在线，`health=ok`，容量投影正常；
- 根 cron 最终为 7 条 active（5 条 Workflow producer、learning report、idea top-3 Lark）和
  2 条 paused（idea factory、reflux）；Notebook 两个 Profile job 均为零；
- 五条 Workflow producer 本轮运行均为 `ok`；同一 notebook 周期二次触发得到同一 request/WorkItem，
  `deduped=true`；`idea-top3-lark` 修复后现场运行 `ok`；
- `selftest_team`、`selftest_runner_routing`、`selftest_work_dispatch`、`selftest_workflow_producer`、
  Workflow WorkItem/validator/persona/layering 等专项测试通过；`brain-mcp/run-selftests.sh` 全绿，
  Team roster `--regen` 一致性闸通过，Workflow 9/9 校验通过。

2026-08-13 可执行 E2E 补充回执：

- `e2e/runner/r10-cron-migration.sh` 现场全过；三个 cron 状态目录曾被容器 root 写成宿主不可读的
  `0600`，已只对目标目录恢复 provider uid/gid，没有扩大修改整个 Home；
- 同周期 producer 在模板更新后曾因 WorkItem 严格幂等比较抛 `ConflictError`。现保留 WorkItem 的严格
  冲突语义，由 Workflow 层按确定性 request identity 读取既有实例，验证 owner/project/workflow_ref，
  并读取旧持久 DAG；稳定 run id 不被重新解释成“套用最新模板”；
- `e2e/runner/r11-role-fallback.sh` 现场全过，覆盖未授权 Codex、CC 满载时 Hermes fallback、CC 恢复后
  owned lease 不搬家、原 run id 收卡和 preferred Hermes；
- E2E 同时发现并修复 exact-board scan：`work_next(board=project/unit)` 先按 Project 做 owner 过滤，再
  收窄指定板，避免 placement 之前候选被错误清空。
