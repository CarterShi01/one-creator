# e2e Runner/自动化线测试设计 — 与 M 轴并行的第二条线

> **状态:** R0-R12、F3 与生产 TTL endurance 均已脚本化（2026-08-13）。最新完整回执为
> 17 pass / 1 fail / 0 skip：实现判据全部通过，唯一失败是 Claude 官方订阅周额度 429；额度恢复后
> 只需重跑 F3，不需要改实现。M 轴仍独立保持已完成。
>
> 权威设计见 [`automation-runner.md`](../design/automation-runner.md)(Runner Core 架构、
> §19 验收矩阵是本文档 R0-R9 的直接出处)与
> [`cron-runner-placement.md`](../design/cron-runner-placement.md)(R10/R11 出处)。
> 本文只是把这两份设计文档已经写好的验收矩阵**编译成可执行的 e2e 脚本族**,不重新发明判据。

## 0. 为什么要和 M 轴分开

OC 有两条根本不同的执行范式,`docs/design/3-surfaces/progressive-disclosure.md` 意义上是两个不同的"接触面":

| | M 轴(已完成,`e2e/journeys/m*.sh`) | Runner 轴(本文档,`e2e/runner/r*.sh`) |
|---|---|---|
| 谁在"驾驶" | 人(模拟 persona)经 slash command 逐轮打字 | 没有人;Trigger Producer 幂等产生 WorkItem,Runner Supervisor 自主发现/领取/执行 |
| 断言的东西 | 会话轮次、工具调用形状、HITL 两轮确认模式、指令覆盖 | Card/lease/execution 终态、容量与并发边界、fencing、durable resume |
| actor 原语 | `scenarios/lib/actor.sh`(真 `claude -p` + persona 渲染) | 没有 actor——`producer.sh` 直接经 MCP 建卡,`observe.sh` 轮询终态 |
| 典型失败模式 | 命令路由错、HITL 断章、persona 角色混淆 | 双跑、丢单、越权自动执行、容量泄漏、恢复后语义不一致 |
| 已验证层级 | 只有真跑(persona LLM),无 offline 版本 | 已有很厚的 offline selftest(48+5+59+27+11+11+6 项),**唯独没有真实生产环境的端到端层** |

两条线的"公民"也不同:M 轴测的是**十个 slash 命令**这个人机边界;Runner 轴测的是
`automation-runner.md` §2 定义的**六个身份**(Trigger Producer / Resident Agent / Brain /
Runner Node / Driver Instance / Worker Session)之间的边界。M 轴的产物是"一个人能不能顺利
把系统用起来";Runner 轴的产物是"没有人在看的时候,系统会不会做错事、丢东西或越权"。

这正是 OC 的两大功能线(超级个体的两只手:一只是**你亲自用**的 Hand/命令面,一只是**替你
盯着、自己动**的常驻 Agent/自动化面),因此 e2e 也理应是两条独立的轴,共享底层 `lib/`
原语(`mcp_call.py`)但不共享 actor 范式。

## 1. 判据来源:不重新发明,只编译

`automation-runner.md` §19 已经是一份验收矩阵;`cron-runner-placement.md` 的"四条承重规则"
+ §3 服务端路由算法 8 步 已经是可判定的契约。本文档的工作只是把这些已经写好的判据,
一条条映射成可以真跑一次拿到 pass/fail 的脚本,并标出:

- 能不能用**纯 Zone-0(直接 MCP 调用,不经真 Driver)**测,还是必须**真跑一次 Driver
  执行**(花真钱、有真副作用);
- 生产 3-node 栈(`hermes-core-01` / `core-codex-login-01` / `core-claude-login-01`,
  经 `work_runner_nodes` 实测均 `health=ok, online=true`)上跑,风险等级多高。

## 2. 轴设计:R0-R12 + F3

| ID | 判据出处(§) | 层级 | 需要真 Driver? | 本轮执行 |
|---|---|---|---|---|
| R0 | §19 行1"Resident重复投同一event" | producer 幂等 | 否(Zone-0) | ✅ 跑 |
| R1 | §19 行2"mode-b Hermes Card 永不取得lease" | 自动化闸 | 否(Zone-0) | ✅ 跑 |
| R2 | §19 行3"1个slot、10张ready Card只领1张" | 容量截断 | 否(Zone-0) | ✅ 跑 |
| R3 | §19 行4/6"两个Runner竞争同一卡"+"lease被取代" | lease fencing | 否(Zone-0,伪造第二 `runner_id` 竞争,不需要真起第二个进程) | ✅ 跑 |
| R4 | §19 行7/8 approval live/dead 热冷恢复 | HITL durable resume | 否（Brain durable 热冷等价路径） | ✅ 跑 |
| R5 | §19 行6/7 lease取代 + Runner执行中重启 | fencing / durable resume | 是（真实 Codex Node 重启） | ✅ 跑 |
| R6 | §19 行10"kick丢失,poll兜底" | producer→runner 唤醒 | 否 | ✅ 跑 |
| R7 | §19 行11"同项目两张代码卡" | 隔离与背压 | 否（结构断言；F3补真实三卡） | ✅ 跑 |
| R8 | §19 行12/13 Driver不可达/未配置 fail-closed | Driver 健康降级 | 否 | ✅ 跑 |
| R9 | §19 全篇 + 2026-08-12 在线回执 | **端到端金丝雀** | 是(唯一目的就是真跑一次) | ✅ 真 Codex Node 全过 |
| R10 | `cron-runner-placement.md` §5 cron→Workflow producer 迁移 | 生产者分类 | 否(静态 + Zone-0 producer) | ✅ 跑 |
| R11 | `cron-runner-placement.md` §2-3 Role fallback_hands 路由 | 服务端 placement | 否(Zone-0) | ✅ 跑 |
| R12 | §17/§19 autonomy最小权限 | 逐 Card tool policy | 是（真 Codex read-only） | ✅ 跑 |
| F3 | §19 多 Driver 故障隔离 | 三 Node 同时执行、精确 Worker 故障、Gateway 工作区 | 是 | ⚠ Claude额度429；其余判据通过 |

## 3. 目录与共享基础设施

```
e2e/runner/
├── lib/
│   ├── producer.sh     # 直接经 MCP workitem_create 建 mode-a WorkItem,不经 persona/LLM
│   └── observe.sh      # 轮询 work_executions / recall_board / work_runner_nodes,断言终态
├── r0-idempotent-producer.sh
├── r1-mode-gate.sh
├── r2-capacity-cap.sh
├── r3-lease-fencing.sh
├── r4-hitl-resume.sh … r9-e2e-canary.sh
├── r10-cron-migration.sh
├── r11-role-fallback.sh
├── r12-card-tool-policy.sh
├── f3-hermes-longrun.sh / f3-concurrency.sh
└── r5a-lease-renewal-ttl.sh
```

复用 `e2e/lib/mcp_call.py`(极简 MCP JSON-RPC 客户端,免费)与 `e2e/scenarios/lib/journey-common.sh`
里已经验证过的 `reset_project()`(清场用)。不复用 `actor.sh`——这条线没有 persona。

### 3.1 `producer.sh` 的核心动作

```bash
producer_create_workitem <project_ref> <title> <hand_ref> [idempotency_key]
  # workitem_create(project_ref=..., title=..., autonomy="mode-a",
  #                  execution_policy={"allowed_hand_refs":[hand_ref]}, ...)
  # 返回 workitem id + root board/card
```

用真实、极小、可验收的负载(与 M 轴同款克制:在 `algorithm_practice` 加一行注释级别的改动),
不做业务价值判断,只做"这条链路走没走通"的判断。

### 3.2 `observe.sh` 的核心动作

```bash
observe_wait_execution <project> <board> <card_id> # 轮询 durable execution；Card 在 lease 期间可仍投影 ready
observe_wait_terminal <board> <card_id> <timeout>  # 等 done/blocked/cancelled
observe_execution <project> <board> <card_id>      # work_execution_get 读精确 checkpoint
observe_nodes                                       # work_runner_nodes,读 online/health/capacity
```

全部只读、Zone-0、不调 LLM。

## 4. R0-R3、R9 详细设计

### R0 — 幂等生产者

同一个 `idempotency_key`(信封字段,§4.1)重复调用两次 producer,断言:第二次要么复用
同一个 WorkItem id,要么明确拒绝重复创建;板上只出现一个业务图,不出现两个。

### R1 — mode-a / mode-b 自动化闸

建两张卡:一张 `autonomy=mode-a`,一张 `autonomy=mode-b`(或不填,默认非自动)。直接调用
`work_next(automated=true, executor=..., runner_id=..., limit=10)`,断言返回集合只含
mode-a 那张,mode-b 那张永不出现——即使它 `status=ready`。

### R2 — 容量截断

建 3-5 张 ready 卡(同一 `allowed_hand_refs`),调用 `work_next(automated=true, limit=1)`,
断言只返回 1 张,其余仍是未领取状态(不是"预占但未执行")。

### R3 — 租约 fencing

用两个不同的伪造 `runner_id`(不需要真起两个 Runner 进程,直接两次 `work_next`/`work_lease`
调用即可复现竞争)争抢同一张卡:

1. `runner_id=A` 领取成功,拿到 `run_id_1`。
2. `runner_id=B` 尝试领取同一张卡 → 必须失败(卡已被合法持有)。
3. 用 `runner_id=A` 释放或被判定失效(`work_alive=false`)后,`runner_id=B` 重新领取拿到
   `run_id_2`。
4. 用 `run_id_1`(旧票)尝试 `work_signal(done)` → 必须被拒(fencing 生效,不能用过期的
   `run_id` 提交终态)。

### R9 — 端到端金丝雀

设计意图:复现 `automation-runner.md` §19 末尾"2026-08-12 核心机首轮在线回执"里已经做过
一次的真实验收,把它变成**可重复回归**,而不是一次性的人工记录。

流程:

1. 直接经 `producer.sh` 建一个 mode-a WorkItem；负载只在隔离 worktree 的
   `e2e/runner/CANARY.md` 追加唯一 marker，默认指定 `dev-codex + hand://codex-core`。
2. **不发送任何消息、不调用任何 persona/actor**——纯粹等待生产 Runner Supervisor 的
   poll 循环自己发现并领取。
3. `observe.sh` 轮询直到形成带 `runner_id/executor` 的 durable execution（证明真被领取）；不能把
   Card status 离开 `ready` 当作 claim 证据，因为 lease/execution 与 Card 投影是两套事实。
4. 继续轮询直到 Card 终态(`done`),期间记录 `execution_id`/`driver`/耗时。
5. 断言:Card 终态、真实 marker 位于 checkpoint 记录的隔离 workspace，且
   `work_execution_get` 的 checkpoint 完整(`state=terminal`、executor/workspace 非空)。
6. 清场:探针改动是否保留由这轮判断(与 M 轴一致的"项目状态可持久但要 rigorous"原则)——
   预期是真实的、可解释的一行改动,保留即可,不强制回滚。

这条是唯一"必须花真钱"的核心测试——如果它不过,说明整条自动化线在生产环境实际不可用,
不管 offline selftest 多绿都不算数。

## 5. R10/R11 — 已落成的 Zone-0 回归

### R10 — Cron → Workflow producer 迁移语义

判据(出自 `cron-runner-placement.md` §5.2、§7):

- 同一个 cron job 两次触发(同一 ISO 周期 key,如 `github-trending-weekly:2026-W33`)→
  只产生一个 WorkItem/root graph,不重复建图。
- 已退役 job(§5.3 列出的 `wf-resume-watch`/`hermes-home-backup`)不应再在 cron 进程内
  直接启动 Agent——这条应该是一条**静态断言**(grep cron 定义,不应出现直接 Agent 调用),
  不需要真跑。
- `oc-reflux-reflect` 类"先停止 cron 内直接 Agent fanout,迁成可审计 WorkItem producer
  后再启用"的迁移状态,应该在迁移完成后补一条"producer 幂等 + 不再有 cron 内联 Agent"
  的组合断言。

实际脚本同时读取 Provider Home 的三份 `jobs.json`，确认六条 producer（含 reflux）
active/no-agent/空 prompt、两条 Profile cron 清零、退役项消失。随后对同一 ISO week 连续调用两次
`work_workflow_start`，断言同一 WorkItem、第二次 `deduped=true`，并读取 WorkItem 验证
`autonomy=mode-a + workflow_ref`。模板在周期内更新时，稳定 `run_id` 复用旧实例及其已持久 DAG，
不拿新模板改写在飞实例。

### R11 — Role 自动降级 fallback_hands 路由

判据(出自 `cron-runner-placement.md` §2、§3、§3.1):

- 声明了 `execution.fallback_hands: [hermes]` 的 Role,原生 Hand 离线时,新卡应该路由到
  fallback Hand;原生 Hand 恢复后,**已经在飞的 fallback 租约不会被抢走**(只影响新卡)。
- 不在 `fallback_hands` 列表里的 Hand,即使"恰好在线",也不能消费该 Role 的卡
  (§2:"不在 execution.fallback_hands 中的 Hand 永远不能因'恰好在线'而消费该 Role")。
- §3 的 8 步服务端路由算法,每一步都应该有一条独立可证伪的断言(owner 闸、autonomy 闸、
  席位授权闸、鲜活租约优先恢复、Role placement 读取、node schedulable 判据、
  preferred_hand_refs 优先层、原子 claim)。

R11 使用只服务 `oc-e2e-demo` 的短租约伪 Node，不开关三个生产 Node、不调用模型：CC 满载、Hermes
有容量、Codex 在线但无 Role placement。它证明 Codex 不能消费 `dev`、Hermes 可 fallback、CC 恢复后
不能抢在飞 lease、Hermes 用原 `run_id` 收卡，以及 `preferred_hand_refs` 可显式选择 fallback。

本轮还补上 `work_next(board=<exact>)` 的契约：Brain 必须先按板前缀 Project 做 owner 可见性过滤，再
收窄为精确板。修复前它把 `project/unit` 错当 Project slug，候选在 placement 前已变为空集合。

## 6. 2026-08-13 执行发现与回归证据

- R0-R3 全过：producer 幂等、mode-a 门、容量先截断后领租约、run-id fencing 均在生产 Storage 上成立；
- R10 全过：同时修复了 Provider cron 文件被 root 写成 `0600` 导致宿主不可读，以及模板漂移使同周期
  producer 报 `ConflictError` 的重放缺陷；
- R11 全过：unauthorized Codex 被拒、Hermes fallback/owned recovery/preferred seat 均成立；
- R9 首轮不是成功回执：它暴露了自由 comment 写面已退役但 HITL 仍调用 `K.comment`、Brain 投影失败后
  Runner 重跑 Driver、以及遗留 execution 永久 `running` 三个缺陷。实现现已改成 lease-fenced NOTES、
  投影前持久 `pending_outcome` 并只重交投影、启动时用 `work_alive` 把无租约执行收敛为 `lost`；
- R9 必须在 Runner source checkout clean 时运行。脚本支持 `OC_E2E_REPORT_ROOT` 把报告写到仓外，避免
  测试自己的报告文件触发 dirty-source 安全闸。
- R9 终验由 `core-codex-login-01` 自主形成 `state=running` 的精确 execution，随后 Card/Execution 均到
  terminal，checkpoint worktree 内命中本轮唯一 marker。期间真实暴露 Ubuntu 24.04 AppArmor 阻止
  Codex bubblewrap userns；核心机安装了只授予 Codex 原生二进制 `userns` 的窄 profile，并给
  `codex-exec` 增加领卡前无模型 sandbox preflight。同类故障今后先降 Node health，不再领真实卡。
- canary 只要求隔离 worktree 内保留单文件 diff，不要求 Agent commit；`workspace-write` 保护 Git 元数据
  是预期安全边界，提交/集成应由后续显式发布流程负责。
- R5A 使用生产 TTL=2700 秒运行 3083 秒，10 次 renew 后跨过首次到期点并用原 run-id 收卡；R4-R8、
  R5C 重启恢复、Hermes Gateway 长跑与 R12 read-only 拒写均通过。
- `runner-full-20260813-fixed` 中 F3 观测到 `active=1,1,1`、三个 execution/worktree、精确 Codex PID
  终止后该 lane 无 marker 且诚实 blocked、Hermes 独立 done/marker、三个 Node 最终恢复 idle。Claude lane
  返回官方周额度 429（重置 2026-08-16 07:00 Asia/Shanghai），Runner 诚实 blocked、未写 marker；这是
  最新回执唯一失败项。

## 7. 与 M 轴、既有 selftest 的关系

- `run.sh audit`(闸 A)目前只审计 M 轴的命令覆盖;Runner 轴不经过 slash command,天然
  不该被闸 A 统计,也不需要新增闸 A 条目。
- Runner 轴不吃 M 轴的 `# uses:` 约定,而是每条脚本头部注明"判据出处"(对应 §19 哪一行 /
  `cron-runner-placement.md` 哪一节),方便回溯设计文档改了要不要跟着改测试。
- 离线 selftest(`selftest_runner*.py`/`selftest_work_dispatch.py`/`selftest_work_claim.py`)
  继续覆盖单元与组装层正确性;本轴只补**生产 3-node 栈上真实跑一遍**这一层,两者不重叠
  不替代。
