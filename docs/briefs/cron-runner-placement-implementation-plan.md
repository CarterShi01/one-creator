# Cron 迁移与 Runner 自动降级实施执行文档

> 状态：执行中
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

- [ ] `roster.schema.json` 增加 Role `execution.fallback_hands`；
- [ ] resolver 的 role view 暴露 execution；
- [ ] `validate_roster.py` 校验 fallback Hand 外键、唯一性与非原生；
- [ ] `team_tools.role_placements(role)` 派生原生 + fallback 顺序；
- [ ] 给需要 mode-a 自动降级的 CC Role 显式增加 Hermes fallback；
- [ ] 补 Team selftest。

验收：未声明 fallback 的 Role 不会被其他 Hand 领取；`dev` 的原生层仍是 Claude Code。

### P2 — Brain 服务端路由

- [ ] 统一候选面纳入所有合法 Role（包括 Hermes）；
- [ ] 增加 runner routing 模块，复用 `runner_node.list_nodes`；
- [ ] schedulable 判据覆盖 freshness/health/capacity/project/allowed seat；
- [ ] 支持 WorkItem preferred seat；
- [ ] 新卡按第一可用 placement 层选择；
- [ ] 已由本 Runner 持有的鲜活 lease 绕过重新放置，但仍过 mode-a/allow-list 硬门；
- [ ] Runner 首轮 poll 前先 heartbeat；
- [ ] 领取响应公开聚合 routing counters；
- [ ] 补 native/fallback/recovery/offline/capacity 测试。

验收：primary online 时 fallback 领不到；primary offline/blocked/full 时显式 fallback 可领；旧 lease 不搬家。

### P3 — Workflow 自动化生产契约

- [ ] Workflow schema validator 支持 `automation.mode/preferred_hand_refs/allowed_hand_refs`；
- [ ] WorkItem draft 写入 autonomy 与 Hand policy；
- [ ] producer owner 使用部署 principal；
- [ ] 实例化成功后 best-effort runner kick；
- [ ] cron wrapper 使用稳定 ISO 周期 run id，不再传错误的项目板 `--board`；
- [ ] cron/event 自动流程补 mode-a 声明；
- [ ] 补幂等、owner、policy、kick 测试。

验收：同一周触发两次只产生一个 WorkItem/root graph，且 founder Runner 可见。

### P4 — Cron 迁移与清理

- [ ] 新增 notebook gardener/synthesizer 单卡 Workflow 与薄 wrapper；
- [ ] 安装/更新 Git 中有 authority 的 cron wrapper 到 Provider Home；
- [ ] 用 CLI 注册两条根级 no-agent producer；
- [ ] 用 CLI 删除两条 Profile agent cron；
- [ ] 删除 `wf-resume-watch`；
- [ ] 删除失效的 `hermes-home-backup`；
- [ ] 修复并运行 `idea-top3-lark`；
- [ ] 三条既有 weekly producer 手工触发一次验证幂等；
- [ ] 暂停旧 `oc-reflux-reflect`，以免继续绕过 WorkItem 直接运行 Agent；后续只在 producer 迁完后恢复。

验收：启用 job 中无已知必然失败项；Profile job 清零；业务 agent 不在 cron 进程直接运行。

### P5 — 验证、部署与收口

- [ ] Team/Workflow/Brain/Runner 相关 selftest 全绿；
- [ ] 部署 Brain/Runner/cron wrapper；
- [ ] 三个核心 Runner Node 均在线且 health/capacity 正常；
- [ ] 建立 throwaway mode-a WorkItem 验证 native 与 fallback，再清理测试数据；
- [ ] Cockpit snapshot 可见 Runner 状态；
- [ ] 更新 `docs/design/README.md`、`automation-runner.md`、`SCHEMA.md`、`TODO.md`；
- [ ] 检查 git diff、提交并推送 `master`。

## 3. 回滚与安全

- Team fallback 声明可单独删除，原生 `labels.hand` 不变；
- 路由异常时设 `OC_DISPATCH_BY_OWNER` 不能绕过自动化/lease 硬门；应回滚代码而非放宽门；
- Cron 迁移前保留 job id 清单，只有新 wrapper 验证后才 remove 旧 job；
- Presence DB 不迁移业务数据，回滚不会触及 WorkItem/Card/lease；
- 测试 WorkItem 使用稳定 probe id 并在验证后 cancel/archive，不复用真实业务卡。

## 4. 实施记录

实施中逐阶段把 `[ ]` 更新为 `[x]`，并在最终提交前记录：测试命令、部署 commit、Runner Node 快照、
cron 最终清单与已知未启用项。若任何步骤未验收，不得把本文状态改为完成。
