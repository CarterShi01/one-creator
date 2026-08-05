# `oc run` —— ACP-first 手侧 pull runner:规格与实施计划

> **状态:** W0-W5 baseline implemented;durable resume/live hardening remains(权威决策见
> [ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md),取代
> [ADR 0092](../adr/0092-ocgo-pull-runner-first-party-cli-declarative-escalation.md))
>
> **写给谁:** 接力实现的 agent。本文假定你已读过 ADR 0094;**判据在那边,机械在这里**。
>
> **本计划包含:** `oc run` 子命令、最小 MCP 客户端、Hermes ACP driver、ACP live run →
> Kanban event/blocked 的 HITL 投影、runlog、runner readiness、装机集成、W0-W5。
>
> **本计划不包含:** ① 沙箱 ② Claude Code/Codex CLI runner ③ 自造 decision protocol
> ④ 任何第二套 Task 状态。CLI driver 可保留为 legacy/debug 插槽,不得作为 L3 标准路径。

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
        Hermes Kanban  ←── Task/Card/DAG/run_id/blocked/验收唯一真相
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

| 路径 | 是什么 |
|---|---|
| `team/materialize/client/oc` | `oc run` 薄转发到 Python |
| `team/materialize/client/runner/oc_runner.py` | runner 主体:配置、poll、状态、driver 调度 |
| `team/materialize/client/runner/mcp_client.py` | 最小 MCP over HTTP 客户端(stdlib only) |
| `team/materialize/client/runner/drivers/hermes_acp.py` | W1 新增:Hermes ACP/Gateway driver |
| `team/materialize/client/runner/hitl.py` | W1 新增:ACP request ↔ Kanban event 投影 |
| `team/materialize/client/runner/runlog.py` | W1 新增:ACP 事件全量本机落盘 |
| `team/materialize/client/runner/service/` | systemd user unit + Windows 计划任务模板 |
| `team/materialize/compile/*/apply.sh` | bundle 落地时无条件铺 `runner/` |
| `brain-mcp/tests/selftest_runner.py` | 离线契约测试 |

`oc` shell 仍只做薄转发:`exec python3 ~/.oc/runner/oc_runner.py "$@"`。

---

## 2. 配置

`~/.oc/runner.yaml`:

```yaml
enabled: false
projects: []
engine: hermes
driver: hermes-acp
poll:
  idle_seconds: 30
  max_backoff_seconds: 300
concurrency: 1
limits:
  weekly_session_minutes: 600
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
        if over_budget(cfg):
            report_runner_attention("budget")
            return
        for project in cfg.projects:
            cards = mcp.call("work_next", {"project": project, "executor": "hermes"})
            for card in runnable(cards):
                run_one(card)
        sleep(backoff)
```

`run_one(card)`:

1. `work_context(task_id, board=card["board"])`,board 必须原样带回。
2. 读 WorkItem autonomy;`mode-b` 跳过,留给 `/next` 人工项。
3. 建立 per-card run state 与 runlog。
4. 启动 Hermes ACP/Gateway session,注入 card context。
5. 监听 ACP events,全量写 runlog。
6. 普通进度只进 runlog;会改变人判断的事件才投影到 Kanban。
7. `work_alive` 返回 false 时取消 ACP session。
8. run completed → `work_signal(done, result, summary)`。
9. run failed → `work_signal(blocked|failed, reason)`。
10. pending approval/clarify → `OC_HITL_REQUEST` comment + block card。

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
| `approval.requested` | `OC_HITL_REQUEST` comment + card blocked | 批准一次 / 批准本活 / 拒绝 / 我接手 |
| `clarify.requested` | `OC_HITL_REQUEST` comment + card blocked | 回答 / 我接手 |
| user answered | `hitl.resolved` + comment | 从队列消失或继续下一项 |
| live session alive | respond 回 ACP | 原 run 继续 |
| live session dead | 保留回答 | runner 后续 durable resume |

`/next` 与 cockpit 只消费 Kanban pending human item,不各自读一套私有状态。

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

- `approval.requested` / `clarify.requested` 写 Kanban `OC_HITL_REQUEST` comment。
- Gateway 只返回 awaiting 状态、没返回事件时,runner 合成 pending request 防止无限等待。
- card 进入 blocked。
- `/next` 与 cockpit 使用同一 Kanban pending item。
- 手面开放 `agent_run_status/approve/clarify/message` 与 `kanban_unblock`,但不开放 `agent_run_start/observe/cancel`。

未做:

- 用户回答后的 durable resume 状态机。

验收:

- 同一条 approval 在 cockpit 与 `/next` 只出现一次。
- 任一入口回答后另一入口消失。
- live session dead 时答案不丢,runner 可重新 resume。

### W3:runner readiness + `/do` kick

已做:

- `/do` 预演展示 runner readiness。
- 确认后 kick execution。
- `oc run once` 提供新活冷启动入口,不必等 30s poll。

验收:

- `/do ... 全交给你` 回车后,ready 卡立即进入 running 或给出明确降级说明。

### W4:预算/健康上浮

已做:

- runner heartbeat / last_seen。
- 超预算、driver 不可用、ACP 不可达上浮到 Kanban pending human item。
- `oc run status` 展示 driver/gateway/usage/last_seen。

验收:

- 关掉 Hermes ACP/Gateway 后,`/next` 与 cockpit 都看到 runner 异常。

### W5:未来 driver 插槽

已做:

- `claude-code-acp` / `codex-acp` 只作为 driver 名称与接口保留。
- 不实现、不默认、不影响 Hermes ACP 路线。
- 配到 future driver 时,runner 只按对应 executor 取卡并显式 blocked,不偷偷走 legacy CLI。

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
- `selftest_runner.py`:覆盖 `oc run once`、预算闸、future driver 显式降级。
- 后续补 `selftest_next_attention.py`:同一 pending item 经 `/next` 与 cockpit 投影一致。

---

## 9. 相关文档

- 权威决策:[ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md)
- 被取代:[ADR 0092](../adr/0092-ocgo-pull-runner-first-party-cli-declarative-escalation.md)
- 命令面:[`command-surface-v2-do-next-spec-and-plan.md`](command-surface-v2-do-next-spec-and-plan.md)
- 讨论稿:[`full-automation-runner-ocgo-discussion.md`](full-automation-runner-ocgo-discussion.md)
