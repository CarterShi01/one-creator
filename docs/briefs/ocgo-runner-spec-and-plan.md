# `oc run` —— ACP-first 手侧 pull runner:规格与实施计划

> **状态:** 通用Runner M0-M5与原W0-W6已实现，`/do` kick、Cockpit Runner health、
> 核心机Hermes/Claude Code/Codex三个Node均已接线。2026-08-12已完成Codex自动Card/WorkItem正式验收、
> Runner进程重启续跑与Claude Code官方JSON Driver真实回执；长时续租和HITL live/dead故障矩阵继续按
> `automation-runner.md` §19执行。(权威决策见
> [ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md),取代
> [ADR 0092](../adr/0092-ocgo-pull-runner-first-party-cli-declarative-escalation.md))
> **2026-08-12 续接:** 通用Runner方案已落地：实现authority已从历史
> `team/materialize/client/runner/`抽离到顶层`runner/`，但`oc run`入口、bundle分发、
> `~/.oc/runner/`安装位置、本机登录态复用与默认关闭全部保持。后续M0-M5以
> [`automation-runner.md`](../design/automation-runner.md)为准，本文W0-W5继续记录已落地基线。
>
> **写给谁:** 接力实现的 agent。本文假定你已读过 ADR 0094;**判据在那边,机械在这里**。
>
> **本计划包含:** `oc run` 子命令、最小 MCP 客户端、Hermes ACP driver、ACP live run →
> Kanban event/blocked 的 HITL 投影、runlog、runner readiness、装机集成、W0-W5。
>
> **仍不包含:** ① 自动操纵Claude Code/Codex TUI或搬运订阅凭证 ② 自造decision protocol
> ③ 任何第二套Task状态。代码隔离已用worktree落基线；更强容器sandbox按风险叠加。

---

## 0. 一页纸

```
用户: /do <一句话> 全交给你
        │
        ▼
  WorkItem + DAG + autonomy
        │
        ├─ 当前 session:立刻推进能安全做的 ready 项
        │
        └─ execution kick
             │
             ▼
        oc run (pull runner)
             │  work_next / work_context / work_alive / work_signal
             ▼
        Brain + Backlog ←── Task/Card/DAG/run_id/blocked/验收唯一真相
             ▲
             │  OC_HITL_REQUEST / hitl.resolved projection
             │
        Hermes ACP/Gateway live run
             │  approval.requested / clarify.requested / respond
             ▼
        /next + cockpit:同一批 pending human items
```

**ACP 管 live agent run;Kanban 管 Task 真相。runner 只做 glue。**

---

## 1. 落点

### 1.1 当前代码位置

| 路径 | 是什么 |
|---|---|
| `team/materialize/client/oc` | `oc run` 薄转发到 Python |
| `runner/oc_runner/cli.py` | runner 主体:配置、poll、状态与Core回写 |
| `runner/oc_runner/supervisor.py` | 有界Worker Pool、alive/renew/cancel与容量 |
| `runner/oc_runner/mcp_client.py` | 最小 MCP over HTTP客户端(stdlib only) |
| `runner/oc_runner/drivers/` | Hermes + 可配置CC/Codex ACP/Gateway driver |
| `runner/oc_runner/workspace.py` | 每Card worktree隔离与共享目录风险闸 |
| `runner/oc_runner/hitl.py` / `runlog.py` | ACP pending投影描述与本机事件日志 |
| `runner/service/` | systemd user unit + Windows计划任务模板 |
| `team/materialize/compile/*/apply.sh` | bundle 落地时无条件铺 `runner/` |
| `brain-mcp/tests/selftest_runner.py` | 离线契约测试 |

`oc` shell 仍只做薄转发:`exec python3 ~/.oc/runner/oc_runner.py "$@"`。

### 1.2 稳定源码/分发位置

```text
runner/oc_runner/                         # Runner实现authority
├─ cli/config/models/driver/registry
├─ supervisor/recovery/workspace
├─ mcp_client/hitl/runlog
└─ drivers/{hermes_acp,gateway_acp}

team/materialize/client/oc               # `oc run`薄入口，保留
team/materialize/compile/_shared/
  runner_bootstrap.py                    # bundle/install适配器，保留
~/.oc/runner/                            # 安装结果，保留
```

源码归属与运输归属不得再混：顶层Runner拥有运行时代码，Team materialize只将它作为第一方制品打包。
迁移前后以下产品契约逐字保持：

- `oc run <install|start|once|status|logs>`；
- `~/.oc/runner.yaml`、`~/.oc/runner.env`、`~/.oc/runner/oc_runner.py`兼容launcher；
- `oc-run.service` / Windows `OC-Run`；
- bundle无条件铺、`enabled:false`默认不跑；
- 用户在所选机器复用该机自己的Hermes/CC/Codex登录态与workdir，凭证不进入bundle或Brain。

---

## 2. 配置

`~/.oc/runner.yaml`:

```yaml
version: 2
enabled: false
runner_id: ""
projects: {}
engine: hermes
driver: hermes-acp
poll:
  idle_seconds: 30
  max_backoff_seconds: 300
workers:
  global: 2
  per_project: 1
  lease_renew_seconds: 300
  cancel_check_seconds: 10
workspace:
  isolation: worktree
  allow_shared: false
limits:
  weekly_session_minutes: 600
  max_pending_human: 10
runlog:
  dir: ~/.oc/runlogs
  keep_days: 30
  push: false
gateway:
  url: ""
  key: ""
  workspace: ""
  model: ""
  provider: ""
  toolsets: []
  observe_seconds: 2
  max_run_seconds: 3600
```

两道合取不变:

| 层 | 落点 | 默认 |
|---|---|---|
| 机器 | `~/.oc/runner.yaml enabled` | `false` |
| 活 | WorkItem `autonomy` | `mode-b` |

两者都允许时才自动跑。runner 随 bundle 无条件安装,装不等于开。

---

## 3. 循环

```python
def loop(cfg, mcp):
    while True:
        for project in cfg.projects:
            capacity = supervisor.available(project)
            if not preflight(project) or capacity == 0:
                continue
            cards = mcp.call("work_next", {"project": project, "executor": "hermes",
                             "automated": True, "runner_id": runner_id,
                             "limit": capacity})
            for card in runnable(cards):
                supervisor.submit(card)
        supervisor.heartbeat_and_reconcile()
        sleep(backoff)
```

`run_one(card)`:

1. `work_context(task_id, board=card["board"])`,board 必须原样带回。
2. Brain已在发lease前验证WorkItem `active + mode-a + execution_policy`；Runner不自报扩权。
3. 建立 per-card run state 与 runlog。
4. 启动 Hermes ACP/Gateway session,注入 card context。
5. 监听 ACP events,全量写 runlog。
6. 普通进度只进 runlog;会改变人判断的事件才投影到 Kanban。
7. `work_alive` 返回 false 时取消 ACP session。
8. run completed → `work_signal(done, result, summary)`。
9. run failed → `work_signal(blocked|failed, reason)`。
10. pending approval/clarify → Core调用`work_signal`，由Brain生成持久pending并block card。

runner 不直接 complete/block Kanban 控制态;仍通过 `work_signal` 或 cockpit/brain 的既有写路。

---

## 4. ACP HITL 投影

不新增 OC 自有 decision protocol。只定义 ACP/Gateway request 在 Kanban 上怎么落:

```json
{
  "source": "acp",
  "gateway_run_id": "run_...",
  "request_id": "ap_...",
  "request_type": "approval",
  "card": "t_...",
  "board": "wi_...",
  "run_id": "kb_run_...",
  "question": "需要运行 npm install @auth/core",
  "choices": ["once", "session", "deny"]
}
```

clarify:

```json
{
  "source": "acp",
  "gateway_run_id": "run_...",
  "request_id": "cl_...",
  "request_type": "clarify",
  "card": "t_...",
  "board": "wi_...",
  "run_id": "kb_run_...",
  "question": "OAuth provider 先接 GitHub 还是 Google?"
}
```

映射规则:

| ACP event | Kanban | `/next` / cockpit |
|---|---|---|
| `approval.requested` | Brain写`OC_HITL_REQUEST` comment + card blocked | 批准一次 / 批准本活 / 拒绝 / 我接手 |
| `clarify.requested` | Brain写`OC_HITL_REQUEST` comment + card blocked | 回答 / 我接手 |
| user answered | `hitl.resolved` + comment | 从队列消失或继续下一项 |
| live session alive | respond 回 ACP | 原 run 继续 |
| live session dead | 保留回答 | runner 后续 durable resume |

marker/comment由Brain的pending模块生成，Runner只传结构化request。`/next`与 cockpit 只消费
Backlog pending human item，不各自读一套私有状态。

---

## 5. `/do` 配合

`/do` 确认后必须:

1. 落 WorkItem。
2. 落 DAG。
3. 打印 runner readiness 与自动覆盖率。
4. kick execution。
5. 当前 session 立刻推进能做的 ready 项。
6. 明确告诉用户剩余哪些会由 runner 消费、哪些会留到 `/next`。

没有 runner 或 driver 不可用时,不失败;降级为当前 session 尽力推进 + `/next` 人工队列。

---

## 6. `/next` 配合

`/next` 永远是人类注意力队列。来源按优先级聚合:

1. pending ACP approval/clarify 的 Kanban 投影。
2. 等验收 / 打回 / 撤销 / 接手。
3. runner 离线、超预算、driver 不可用。
4. 必须人亲自干的 ready 卡。

ready 人工卡和 runner 上浮没有两套心智;都是“现在需要我处理什么”。

---

## 7. W0-W5

### W0:铺装 + poll + notify

已做:

- `oc run` 薄转发。
- `oc_runner.py` 配置、状态、poll 骨架。
- `mcp_client.py`。
- bundle/apply 无条件铺 `~/.oc/runner/`。
- `enabled:false` 明确退出。
- 只 `work_next` + 通知,不起 ACP session。

验收:

- `selftest_runner.py` 离线通过。
- `selftest_projector.py` 断言 runner 文件和默认 `runner.yaml` 已铺。

### W1:Hermes ACP driver + runlog

已做:

- 新增 `drivers/hermes_acp.py`。
- 起 Hermes ACP/Gateway live run。
- 监听 run events,写本机 runlog。
- completed/failed 映射到 `work_signal`。
- cancel 映射到 ACP session cancel。

验收:

- 假 ACP event 样本离线测试通过。
- 一张只读 Hermes 卡能自动跑完并回写 `result + summary`。

### W2:ACP HITL 投影

已做:

- `approval.requested` / `clarify.requested` 由Core调`work_signal`，Brain统一写`OC_HITL_REQUEST` comment。
- Gateway 只返回 awaiting 状态、没返回事件时,runner 合成 pending request 防止无限等待。
- card 进入 blocked。
- `/next` 与 cockpit 使用同一 Kanban pending item。
- `runner_execution`持久handle/cursor/request/answer；答复后可热attach，Gateway 404时冷启动。

验收:

- 同一条 approval 在 cockpit 与 `/next` 只出现一次。
- 任一入口回答后另一入口消失。
- live session dead 时答案不丢,runner 可重新 resume。

### W3:runner readiness + `/do` kick（已接线）

- `work_runner_heartbeat/nodes` 已提供 principal-scoped 节点、槽位与续租健康投影；Cockpit 状态层可见。
- `/do` 落图后调用 `work_runner_kick(project)`；Runner 在 idle heartbeat 中读取单调水位并提前轮询。
- kick 只降延迟、可丢失；常驻Runner不依赖kick，`work_next` poll仍是正确性主路。
### W4:预算/健康上浮（已接节点中心投影）

- 本机state已记last_seen/usage/recent runs，`oc run status` 展示driver probe、usage与last poll。
- 超预算、driver/Gateway不可用、workspace不安全都在领卡前fail-closed；pending human达上限时背压。
- Brain `runner_node`保存principal-scoped心跳；Cockpit展示在线节点、slot与renew error。
- 预算总量与长周期失败率仍留在本地runlog，尚未建设中心时序指标。

### W5:可配置的新 Driver（已完成，默认fail-closed）

已做:

- `claude-code-acp` / `codex-acp` 已注册为同一`gateway-v1` transport adapter。
- `claude-code-print` / `codex-exec` 使用官方非交互JSON接口复用本机登录态，一Card一进程；
  默认剥离provider API key环境变量，避免认证路径静默切换。
- 必须显式`enabled:true + gateway.url`才health-ready；否则领卡前停止。
- adapter复用所选机器的程序化ACP端点，不读取/上传该机CLI登录凭证，也不偷偷走legacy CLI。

### W6:顶层源码抽离 + 分发兼容（已完成）

- 把当前`team/materialize/client/runner/`机械移动为顶层`runner/oc_runner/`；
- 调整bundle builder与`runner_bootstrap`取源位置；
- `team/materialize/client/oc`继续执行手侧`~/.oc/runner/oc_runner.py`兼容launcher；
- 旧`runner.yaml`原样可读，现有服务无需改名；
- 新旧bundle在相同配置下产生等价Runner安装终态；
- 本波不改Brain协议、不加并发、不实现CC/Codex Driver。

验收：

- 现有`selftest_runner.py` 30项全绿；
- bundle/projector/materialize selftest全绿；
- `oc run status/once/install`在迁移前后输出语义一致；
- `git diff --no-index`只允许包布局所需差异，不允许配置、服务和运行行为漂移。

W6之后的Driver Registry、自动化门禁、容量感知领取、续租、Worker Pool、durable resume与新Driver
也已按[`automation-runner.md`](../design/automation-runner.md) §18 M0b-M5落地；2026-08-12首轮线上
验收已通过，后续长时/故障演练状态只在该文§17/§19维护。

---

## 8. 测试闸

```
python3 brain-mcp/tests/selftest_runner.py
python3 brain-mcp/tests/selftest_projector.py
python3 team/materialize/compile/emit.py --selftest
python3 docs/adr/scripts/validate-adr.py docs/adr
```

W1/W2 后新增:

- `selftest_runner.py`:假 ACP events → runlog / work_signal / hitl projection。
- `selftest_persona.py` / `selftest_layering.py` / `selftest_agent_relay.py`:手面只开放 HITL response 子集。
- `selftest_runner.py`:覆盖 `oc run once`、预算闸与未配置Driver fail-closed。
- 后续补 `selftest_next_attention.py`:同一 pending item 经 `/next` 与 cockpit 投影一致。

---

## 9. 相关文档

- 权威决策:[ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md)
- 被取代:[ADR 0092](../adr/0092-ocgo-pull-runner-first-party-cli-declarative-escalation.md)
- 命令面:[`command-surface-v2-do-next-spec-and-plan.md`](command-surface-v2-do-next-spec-and-plan.md)
- 讨论稿:[`full-automation-runner-ocgo-discussion.md`](full-automation-runner-ocgo-discussion.md)
