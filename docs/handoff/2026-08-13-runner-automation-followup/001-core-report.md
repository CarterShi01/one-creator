---
ticket: 2026-08-13-runner-automation-followup
seq: 001
side: core
status: in-progress
---

# Runner 自动化生产收尾 — 001 · core → 下一核心机 Session

> 本文件是 2026-08-12 至 2026-08-13 Runner、cron 迁移、心跳 placement 与自动降级实施的
> 一次性交接；推送后不再修改。下一 Session 仍在核心机继续，故保持 `status: in-progress`。

## 一句话结论

**核心架构、生产主链路与实施计划 P0-P5 已完成并部署；完整长时/故障矩阵、reflux producer
迁移和逐 Card tool policy 仍未完成。** 用户于 2026-08-13 明确裁决：**不需要为高风险流程
额外叠加容器级安全隔离**，不得再把这一项列为目标、缺口或完成条件；现有 worktree、Codex
`workspace-write` sandbox、claim 前 sandbox preflight 和 fail-closed 行为继续保留，不要削弱。

## 基线与已部署提交

交接撰写前已执行 `git fetch origin master`，当时：

```text
one-creator HEAD          454c9ca70e285d4392dce982d909fe9d82271c32
origin/master             454c9ca70e285d4392dce982d909fe9d82271c32
工作树                    clean
部署 checkout             /home/claude-user/workspace/one-creator
```

关键提交按先后顺序：

```text
de7a1469 docs(runner): define cron migration and heartbeat fallback
c7d32290 feat(runner): add heartbeat placement and workflow producers
6a85e79d fix(runner): harden durable automation recovery
0f2cc582 test(runner): observe claims through durable execution
454c9ca7 fix(runner): preflight Codex sandbox before claim
```

本 handoff 只增加本文档；实际产品部署基线仍是 `454c9ca7`。

## 已完成，不要重复实现

1. 顶层 [`runner/`](../../../runner/) 已是唯一实现 authority；Team materialize 只负责安装和分发。
   `oc run`、`~/.oc/runner/`、systemd/Windows 服务契约与既有配置保持兼容。
2. Resident Agent/cron 是 Producer；Brain 是 WorkItem、Card/DAG、lease、pending 和 execution
   checkpoint 的唯一真相；Runner 是常驻 pull consumer；一张 Card 启动一个短生命周期 Driver
   进程或 ACP session。
3. Claude Code 本机 lane 使用 `claude -p --output-format stream-json`；Codex 使用
   `codex exec --json --sandbox workspace-write`；没有交互式 TUI 自动化。
4. Brain 已在 claim 前联算 `mode-a`、WorkItem execution policy、Role 原生/fallback placement、
   Runner freshness/health/capacity/project 和 preferred/allowed seat；鲜活自有 lease 不搬家。
5. Runner Supervisor 已有有界并发、显式 `work_renew`、`work_alive` 取消检查、进程组终止、
   durable checkpoint、启动 reconcile、terminal outcome 重交和 HITL pending outcome 重交。
6. HITL 请求与答复的新写面已迁到 Card NOTES；旧 comment 只作迁移读兼容。Brain 写面瞬断时
   不再重跑 Driver；无 lease 的遗留 execution 会在启动对账中收敛为 `lost`。
7. 每张代码 Card 默认使用 detached Git worktree；脏源和错误项目目录 fail-closed。
8. Workflow producer 已幂等创建 `mode-a` WorkItem/DAG，并 best-effort kick Runner；稳定周期 run id
   在模板漂移后复用已持久的旧 DAG，不拿新模板改写在飞实例。
9. 五条业务 cron 已迁成固定 Workflow 的 no-agent 薄 producer；Notebook 两条 Profile agent cron、
   `wf-resume-watch`、失效 `hermes-home-backup` 已删除。Profile 仍承载 Role identity、SOUL、skill、
   MCP、model 和 memory，但不再拥有调度、队列、lease 或重试。
10. Role placement 和自动降级已落地：原生 Hand 优先，只有显式 `execution.fallback_hands` 才能降级；
    fallback 只影响新卡，不抢已在飞的 lease。
11. Cockpit snapshot 已投影 Runner online/health/capacity/active/renew error；拉不到快照时仍拒绝用缓存
    冒充现状。
12. R0-R3、R9-R11 已在生产 Brain/Storage 上通过。R9 由正式 Codex Node 自主 claim，形成 durable
    execution，并在 checkpoint worktree 写出唯一 marker，不是脚本手动领取或空手报 done。

权威设计与实施记录：

- [`docs/design/3-surfaces/surfaces.md`](../../design/automation-runner.md) §17-§21；
- [`docs/design/3-surfaces/surfaces.md`](../../design/cron-runner-placement.md)；
- [`docs/briefs/cron-runner-placement-implementation-plan.md`](../../briefs/cron-runner-placement-implementation-plan.md)；
- [`docs/briefs/e2e-runner-automation-test-design.md`](../../briefs/e2e-runner-automation-test-design.md)；
- [`docs/TODO.md`](../../TODO.md) 中 “`oc run` runner 的生产启用与在线故障演练”。

## 当前生产事实

交接前现场核验结果：

| Runner Node | Driver | Hand | 项目 | capacity/active | 状态 |
|---|---|---|---|---|---|
| `core-claude-login-01` | `claude-code-print` | `hand://cc-core` | `one-creator` | `1/0` | online、health=ok |
| `core-codex-login-01` | `codex-exec` | `hand://codex-core` | `one-creator` | `1/0` | online、health=ok |
| `hermes-core-01` | `hermes-acp` | `hand://hermes-core` | `one-creator`,`notebook-manager` | `1/0` | online、health=ok |

- `systemctl --user is-active oc-run@claude oc-run@codex`：两项均 `active`。
- Compose 的 `brain-mcp-orchestrator`、`brain-mcp-cockpit-bot`、`oc-runner-hermes` 均在运行。
- `http://100.80.85.62:8932/cockpit/health` 与 `:8933/cockpit/health` 均为 HTTP 200 `ok`；
  两面的 `/cockpit/snapshot` 均为 HTTP 200。不要误探 `/health`，该路径返回 404 是路由不存在，
  不是服务离线。
- 两个本机 login-state Driver 的 health 均 ready；Codex 结果含 `sandbox_checked=true`。
- 核心机加载了 `/etc/apparmor.d/oc-codex-runner`，只给 Codex 原生二进制 `userns`；仓库来源是
  [`runner/security/oc-codex-runner.apparmor`](../../../runner/security/oc-codex-runner.apparmor)。不要
  关闭宿主全局 AppArmor userns 限制。
- Claude/Codex 配置分别在 `~/.oc/runner-claude.yaml`、`~/.oc/runner-codex.yaml`；两者当前
  `global=1`、`per_project=1`、`lease_renew_seconds=300`、Driver `max_run_seconds=3600`。
- 默认 lease TTL 是 2700 秒，authority 在
  [`brain-mcp/domains/work/work_lease.py`](../../../brain-mcp/domains/work/work_lease.py)。
- `work_executions` 对三个正式 Node 的当前 active count 均为 0。

历史 E2E probe Node 会继续出现在 `work_runner_nodes` 中，状态为 `online=false/health=blocked/capacity=0`；
它们是 presence 历史，不是生产节点故障。判断生产状态时只看上表三个正式 `runner_id`。

R9 留下的金丝雀 WorkItem 是：

```text
workitem://one-creator/wi_23b4e7b9c6a8540b8a394e09d398c035
```

其 Card/execution 已完成，但 WorkItem 没有自动走业务 acceptance/materialization，仍可显示 active；这是
测试脚本刻意保留的执行证据，不表示 Driver 未完成。隔离 worktree 中的 `e2e/runner/CANARY.md` 单文件
diff 也是预期证据；主 checkout 仍应 clean。

## 仍未完成：下一 Session 的执行顺序

### F0 — 先确认基线，没有漂移再继续

```bash
cd /home/claude-user/workspace/one-creator
git pull --ff-only origin master
git status --short
systemctl --user is-active oc-run@claude oc-run@codex
docker compose ps brain-mcp-orchestrator brain-mcp-cockpit-bot oc-runner-hermes

source e2e/lib/common.sh
mcp_orch work_runner_nodes '{}'
mcp_orch work_executions '{"runner_id":"core-claude-login-01","limit":100}'
mcp_orch work_executions '{"runner_id":"core-codex-login-01","limit":100}'
mcp_orch work_executions '{"runner_id":"hermes-core-01","limit":100}'
```

若 `master` 已前进，先核对新代码对本文剩余项和设计文档的影响；不要在陈基线上写测试。

### F1 — 完成长时 lease 与外部取代的生产故障回执

这是 [`automation-runner.md`](../../design/automation-runner.md) §19 尚未兑现的两条：

1. **执行跨过原始 2700 秒 lease TTL。** 至少观察到一次 `work_renew` 把 `expires_at` 向后推进，
   任务跨过首次 lease 的原到期时刻后仍能以同一 holder/run_id 提交终态；Node 的
   `renew_errors=0`。不能只把 TTL 临时缩短后称为“>45 分钟生产验收”。负载应是隔离 probe，避免
   让模型空耗 45 分钟；如需新增可控长跑 Test Driver，它只能用于 E2E，不能成为第二套生产执行体。
2. **Worker 运行中 lease 被取消或 run_id 被取代。** Supervisor 必须在 `work_alive` 或
   `work_renew` 拒绝后设置 cancel，Driver 子进程/ACP run 停止；旧 run_id 的 checkpoint/终态写入被
   fencing 拒绝，execution 最终收敛为 `cancelled` 或 `lost`，不能继续标 terminal/done。

只操作专用 probe WorkItem/Card；不要改真实业务卡，也不要直接编辑生产 DB 来伪造“通过”。若确需
故障注入，先把注入动作做成边界明确、可恢复的 E2E helper，并记录原值和恢复结果。

### F2 — 补齐 Runner 轴 R4-R8 可重复在线测试

当前仓库只有 `r0-r3`、`r9-r11` 脚本；R4-R8 的定义已在
[`e2e-runner-automation-test-design.md`](../../briefs/e2e-runner-automation-test-design.md) 冻结：

| Case | 未完成验收 | 成功判据 |
|---|---|---|
| R4 | HITL live/dead 热冷恢复 | live run 仍在时答复先持久化再 relay/attach；run 已死时同一答复进入冷启动 context，且不重复副作用 |
| R5 | Runner 执行中重启 | 重启后依据 Brain checkpoint attach 或 cold resume；同 Card 不静默丢失、不创建无关的第二条 execution |
| R6 | kick 丢失 | producer 不调用或故意丢失 kick，普通 poll 仍在有界时间内自主 claim |
| R7 | 同项目两张代码卡 | `per_project=1` 时严格串行；显式独立 worktree + 提高容量后才允许并行，两个 workspace/diff 不串线 |
| R8 | Driver 未配置/不可达 | Node claim 前 health=blocked、capacity=0，不消费 Card；其他健康 lane 不受影响 |

R4 要覆盖 permission 与 input 中至少能代表热/冷两条恢复路径的请求。人的答案必须先在 Brain/Card NOTES
可读，再观察 Gateway relay；不能只验证 Gateway 内存态。R5 已有一次 Codex root 人工现场成功，但还缺
可重复脚本，所以不要重复造恢复机制，只把现有能力编译成 E2E。

### F3 — Hermes Gateway 长跑与真实高并发

1. 用 `hermes-core-01` 做一次超过正常短任务窗口的 Gateway run，持续观察 checkpoint cursor、
   `work_alive`、`work_renew`、Node active/health 与终态回写；覆盖 Gateway 短暂不可达后的恢复，不得复制
   Hermes session 状态到 Runner 自建存储。
2. 做真实多卡负载：至少跨两个项目或在明确启用独立 worktree 后提高同项目并发；验证全局容量、
   per-project 容量、pending-human 背压、租约互斥、workspace 隔离和一个 Worker 失败不拖垮其他 Worker。
3. 压测结束恢复生产容量配置，并确认三个 Node `active=0/health=ok/renew_errors=0`。不要为了并发验收
   永久提高核心机默认容量。

R7 可以承接 F3 的同项目并发部分；F1 的 >45 分钟回执也可以由 Hermes 长跑承接，但每条判据必须有
独立、可读的 receipt，不能用“同一次大概覆盖了”代替。

### F4 — 把 `oc-reflux-reflect` 迁成 Workflow producer 后再恢复

当前 `oc-reflux-reflect` 是 paused，不能直接启用旧 job。按已有五条 producer 的相同模式：

1. 把固定流程声明为仓库 Workflow；明确 owner、inputs、Role、`mode-a` 和 execution policy；
2. cron 只运行 no-agent 薄 wrapper，提交固定 workflow name + 稳定周期 run id；
3. 同周期重放只得到一个 WorkItem/root graph；cron 进程内不能直接启动 Agent；
4. 先手工运行并核对 WorkItem/DAG/Runner execution，再恢复 job；
5. 更新 R10，断言 reflux 已是 active producer 而非 paused legacy agent job。

`idea-factory-daily` 的 paused 状态是独立的数据源决策，不属于本 Runner 收尾，不能顺手启用。

### F5 — WorkItem autonomy 编译为逐 Card tool policy

当前 Claude `allowed_tools` 是机器 lane 级固定白名单，不能声称已经实现逐 Card 最小权限。下一步应在
Brain/Runner 既有 execution policy 上增加**编译层**，不要新增另一套权限 authority：

1. WorkItem/Workflow autonomy 与 Card 风险/任务类型编译为规范化 tool policy；
2. Runner 只消费编译结果并交给 Driver：Claude 对应 `--allowedTools`/`--disallowedTools`，其他 Driver
   映射各自原生能力；不支持的 Driver 必须 fail-closed 或明确降级，不得静默放宽；
3. policy 固化进 durable execution/checkpoint 或可追溯 receipt，使恢复后的权限不因模板/机器配置漂移；
4. 机器 lane 白名单仍作为上限，Card policy 只能进一步收窄，不能扩大；
5. 补 schema、单元测试、Driver 命令测试与至少一条线上只读/写入拒绝回执。

这项是权限粒度收口，**不是容器隔离**。不要因用户取消容器安全增强而删除现有 Driver sandbox 或
tool whitelist。

### F6 — 最终收口

完成 F1-F5 后：

1. 更新 `automation-runner.md` §17/§19、E2E 设计/summary、cron placement 文档和 `docs/TODO.md`；
2. 明确删除所有已完成的“剩余缺口”，同时写明容器级高风险隔离已由用户排除，不留成 TODO；
3. 跑全量守卫并保存有界回执；
4. 重铺 Brain/Runner/cron wrapper，恢复生产参数；
5. 确认三个正式 Node online/health=ok/active=0，Cockpit 两面 snapshot 200；
6. 分逻辑提交推送 `master`，最后新增下一条 handoff report，将本 ticket 标为 `status: done`。

## 建议验证命令

代码改动后至少运行：

```bash
bash brain-mcp/run-selftests.sh
python3 team/materialize/model/validate_roster.py
python3 workflows/scripts/workflow.py validate-all
python3 -m py_compile runner/oc_runner/*.py runner/oc_runner/drivers/*.py
bash e2e/runner/r0-idempotent-producer.sh
bash e2e/runner/r1-mode-gate.sh
bash e2e/runner/r2-capacity-cap.sh
bash e2e/runner/r3-lease-fencing.sh
bash e2e/runner/r10-cron-migration.sh
bash e2e/runner/r11-role-fallback.sh
```

Runner selftest 当前是 Brain 全量守卫的一部分，交接前最近一次结果为 51/51；Team roster 为 46 Roles、
126 Resources；Workflow 9/9 校验通过。R9 会真实调用 Codex 并产生费用，只在需要重新做生产金丝雀时运行，
且报告根放仓外：

```bash
OC_E2E_REPORT_ROOT=/home/claude-user/.oc/e2e-report bash e2e/runner/r9-e2e-canary.sh
```

## 明确非目标与禁止事项

- **不做额外容器级高风险安全隔离。** 这是用户明确裁决，不是待讨论项。
- 不恢复 Profile 私有 cron/队列/重试；Profile 已退化为能力与身份物化边界。
- 不新增本地 durable task queue、Runner SQLite、第二套 heartbeat store 或第二套 Card/DAG。
- 不让 Brain push/spawn 用户机器执行体；保持 Node pull，kick 只降延迟。
- 不自动操作 Claude/Codex 交互式 TUI；只用正式非交互 JSON/ACP 接口。
- 不复制、上传或提交任何 CLI 登录凭证；每个 Runner 只使用本机账户已有登录态。
- 不用 `danger-full-access` 绕过 Codex sandbox，也不关闭宿主全局 AppArmor userns 保护。
- 不把 R9 worktree 未 commit、历史 probe Node offline、R9 WorkItem 未 accepted 误报成 Runner 主链路失败。
- 不在 `work2` 的 `team/reference/Product-Manager-Skills/` 上处理本单；那是另一工作树的既有未跟踪内容。

## 失败时最有价值的证据

只保存失败命令、退出码及相邻约 20 行，不贴 token、cookie、`.env` 或凭证文件全文：

```bash
journalctl --user -u oc-run@claude -u oc-run@codex --since '-20 min' --no-pager
docker compose logs --since 20m brain-mcp-orchestrator oc-runner-hermes
source e2e/lib/common.sh
mcp_orch work_runner_nodes '{}'
mcp_orch work_executions '{"limit":100}'
```

具体 Card 故障还应保存 `board/card_id/run_id/execution_id/runner_id`、`work_execution_get` 的去敏结果和
对应 `~/.oc/runlogs` 文件路径；不要只用 Card status 推断 claim，因为 lease/execution 与 Card 投影是
不同事实。

## 本 ticket 的完成定义

只有 F1-F5 全部有可重复测试或有界生产回执、文档/TODO 与代码事实一致、生产参数恢复、三个正式 Node
健康且远端 `master` 已包含全部提交时，下一条 core report 才能写 `status: done`。用户排除的容器级安全
隔离不参与完成判定。
