---
id: "0094"
title: "Runner 改为 ACP-first —— Hermes 先行,Kanban 保持任务真相,/do 启动执行,/next 统一注意力队列"
status: accepted
date: 2026-08-06
deciders: [founder, architect]
tags: [architecture, execution, runner, automation, acp, hitl, kanban, command-surface]
decision: "把 ADR 0092 的 runner 驱动裁定从『第一方 CLI 优先』改为 **ACP-first**。① `oc run` 仍是随 `oc` 分发的手侧 pull runner,仍通过 `work_next → work_context → work_signal → work_alive` 接 Hermes Kanban,不引入第二套 Task 真相源。② runner 的标准执行接口改为 ACP:本轮只实现/对齐 Hermes ACP driver;Claude Code/Codex 因订阅/凭证路径与 ACP 可用性不稳定,暂不作为 runner 执行体,未来 deepseek+claude-code 或 deepseek+codex 魔改版只要暴露 ACP,以 driver 插件接入。③ HITL 不再由 OC 自造一套 decision_request 协议;approval/clarify/choices/respond 语义优先复用 ACP/Hermes Gateway 事件,OC 只把 pending request 持久投影到 Kanban pending item + blocked 状态(当前实现为带 OC_HITL_REQUEST marker 的 comment),让 `/next` 与 cockpit 读同一份待人项。④ `/do` 的确认语义补齐为『落 WorkItem + DAG 并立即 kick execution』,当前 session 可先推进可执行项,runner 后台继续消费 ready DAG。⑤ `/next` 不再按 L3 前/后分裂:它永远是『现在需要我处理什么』的人类注意力队列;人工 ready 卡、ACP approval/clarify、验收/打回、接手/撤销都是同一队列的 item。⑥ CLI driver 保留为 legacy/debug 插槽,不作为 L3 标准路径;其存在不得改变 `/do`、`/next`、Kanban glue 的语义。"
why: "创始人 2026-08-06 重新定调:当前不追求 Claude Code/Codex runner,可假定未来使用 deepseek+claude-code 或 deepseek+codex 的魔改 ACP 版本;现在只要走最标准、最薄的路径,把扩展接口留好。由此推翻 ADR 0092 的关键前提:当时为规避 Claude/Codex ACP 凭证路径不明,选择直接 spawn `claude -p` / `codex exec`。在新的约束下,这个选择反而会迫使 OC 自己定义 HITL request/response、resume 与事件翻译,与『薄 glue』目标相反。Hermes 已经有 ACP adapter 与 Gateway live run 的 approval/clarify 能力,Kanban 已经有 card/event/comment/blocked/unblock 的任务真相;最小正确做法是把两者桥起来,而不是在 runner 里发明第三套交互协议。重要边界:ACP 管一次 live agent run,Kanban 管 WorkItem/Card/DAG/owner/run_id/验收;两者不能互相替代。pending approval/clarify 必须落 Kanban pending projection,因为用户可能从 cockpit 或 `/next` 回答,runner/session 也可能重启或断线;若 live ACP session 还活着,回答同时 respond 回去继续原 run,否则由 runner 基于 Kanban context durable resume。这样既吃 Hermes 原生能力,又保留跨 session、跨入口、跨机器的可靠性。"
design_refs: ["work", "task-automation-runtime"]
project: "one-creator"
supersedes: "0092"
superseded_by: null
depends_on: ["0081", "0083", "0088", "0089", "0091", "0093"]
related_to: ["0010", "0048", "0054", "0072", "0119"]
kanban: ""
---

# 0094. Runner 改为 ACP-first

> 2026-08-24：执行接口 ACP-first 的裁定继续有效；其中“自建 Runner
> supervisor/lease/checkpoint”与“HITL 权威落 Kanban comment”的部分已由
> [ADR 0119](0119-runner-truth-execution-realign-acp-prefect-kanboard.md) 修订为
> Prefect durable flow + Kanboard comment 投影。

> **一句话(Y-statement)**:在「Claude Code/Codex 暂不作为 runner 执行体,但未来会有 ACP 化执行体;
> Hermes 已有 ACP/Gateway HITL,Kanban 已是任务真相」的 context 下,面对「怎么做最标准最薄的
> L3 runner」的问题,我们决定:**runner 标准接口改为 ACP-first,本轮 Hermes 先行,OC 只做
> ACP live run 与 Kanban Task 的 glue**;从而避免自造 agent 交互协议,接受 CC/Codex runner
> 暂时不可用,拒绝继续把 CLI JSONL 当 L3 标准执行接口。

---

## 1. 分层

```
/do                     用户发起:意图 → WorkItem + DAG + autonomy → kick execution
/next                   用户接管:人工 ready 卡 / approval / clarify / 验收 / 接手
Hermes Kanban           Task 真相:Card / DAG / blocked / run_id / unblock / acceptance
oc run                  手侧 pull runner:claim ready card, start ACP run, bridge events
ACP / Hermes Gateway    live run:message/progress/tool/approval/clarify/respond
```

**ACP 不是 Task 系统。** 它只管一次 agent run 里的交互。WorkItem、Card、DAG、依赖推进、
归属、验收仍归 Hermes Kanban。

---

## 2. `/do` 的确认语义

`/do` 的一次点头不是只落板,而是:

1. `workitem_create`
2. `team_commit` 落 DAG
3. 写入 autonomy / coverage / runner readiness
4. **立即 kick execution**
5. 当前 session 可先推进它能做的 ready item
6. runner 后台继续消费后续 ready DAG

没有 runner 时,第 4 步降级为当前 session 尽力推进 + 明确告诉用户哪些项会停在 `/next`。

---

## 3. `/next` 的统一语义

`/next` 永远回答同一个问题:

> 现在需要我处理什么?

它不再分成「L3 前领卡」与「L3 后收件箱」两套定义。ready 卡如果必须人干,就是一个
attention item;runner 留下的 approval/clarify 也是 attention item;验收/打回/接手同理。

runner 的作用是抢先消费不需要人的 ready 卡,从而减少 `/next` 里的人工项,而不是改变
`/next` 的定义。

---

## 4. HITL:复用 ACP 词汇,Kanban 持久投影

不新增 OC 自有 decision protocol。标准映射如下:

| ACP / Hermes live run | Kanban 持久投影 | `/next` / cockpit 展示 |
|---|---|---|
| `approval.requested` | `OC_HITL_REQUEST` comment, `request_type=approval`, card blocked | 批准一次 / 本活 / 拒绝 / 我接手 |
| `clarify.requested` | `OC_HITL_REQUEST` comment, `request_type=clarify`, card blocked | 回答问题 / 我接手 |
| `approval.resolved` / `clarify.resolved` | `hitl.resolved` comment, unblock 或重算 ready | 从队列消失或继续显示下一项 |
| run completed | `work_signal(done, result, summary)` | 进度/验收 |
| run failed | `work_signal(blocked|failed, reason)` + event | 等人处理 |

Kanban event payload 只存引用与安全摘要:

```yaml
source: acp
gateway_run_id: ...
request_id: ...
request_type: approval | clarify
card: ...
board: ...
run_id: ...
choices: [once, session, deny]   # approval 时
question: ...                    # clarify 时
```

如果 live ACP session 还活着,用户在 `/next` 或 cockpit 回答后,runner/brain 同时调用 ACP respond
让原 run 继续;如果 session 已经没了,回答仍留在 Kanban,runner 后续用 card context durable resume。

---

## 5. Driver 策略

| driver | 状态 | 用途 |
|---|---|---|
| `hermes-acp` | 本轮标准路径 | Hermes ACP/Gateway,先把 L3 闭环跑通 |
| `claude-code-acp` | 未来插件 | deepseek+claude-code 或其他 ACP 化版本出现后接入 |
| `codex-acp` | 未来插件 | deepseek+codex 或其他 ACP 化版本出现后接入 |
| `cli` | legacy/debug | 可保留做本地探测,不得作为 L3 标准路径 |

---

## 6. 0092 被取代的部分

- 被取代:第一方 CLI 是默认 driver;ACP 本轮不启用;`claude -p` 越权即退出作为标准 HITL。
- 保留:pull runner 拓扑;随 bundle 无条件安装但默认关;两道合取;Kanban 单一 Task authority;
  per-card run;runlog;预算/健康上浮。

---

## 7. 实施顺序

1. 修订 `/do` `/next` 命令 spec 与 command-surface brief。
2. 修订 runner brief:ACP-first、Hermes driver W1、CLI 降为 legacy/debug。
3. W0 代码默认配置改为 `driver: hermes-acp`,但仍只轮询/通知/铺装,不实现 ACP。
4. W1 再实现 Hermes ACP driver 与 Kanban HITL 投影。
