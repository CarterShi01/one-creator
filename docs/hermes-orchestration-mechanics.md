---
doc: reference
title: "Hermes 原生编排机制 —— profile 派卡 / subagent 委派 / 卡间信息流(学习文档)"
status: current
summary: "Hermes 原生编排机制 —— profile 派卡 / subagent 委派 / 卡间信息流(学习文档)"
last_reconciled: "2026-07-03"
---

> 📌 **活参考(非现状权威)。** 仍在用的菜单 / 仍成立的机制参考;系统**现状**以 [`design/`](design/) 为准,历史调研在 [`research/`](research/)。

# Hermes 原生编排机制 —— profile 派卡 / subagent 委派 / 卡间信息流(学习文档)

> 维护:对 `vendor/hermes-agent` 逐函数核实(2026-06,pin 当前)。所有断言带 `file:line`。
> 用途:理解多级 profile 派卡、subagent 嵌套深度、卡间信息如何传递,以及 OC 远程 CC 手如何适配这些原生行为。

## 0. 一句话地图

Hermes 有**两套独立的"嵌套/委派"机制,别混**:

| | **看板卡(kanban)** | **`delegate_task` 子代理** |
|---|---|---|
| 派给谁 | **具名 profile**(`assignee`=角色名,按 description 路由) | **泛化子代理**(goal+role,**非具名 profile**) |
| 持久性 | 持久,脑侧组织树 | 会话内,当轮 fan-out |
| 深度 | **无硬限**(卡树,成本约束) | **硬钳 [1,3]**,默认 1(扁平,孙子被拒) |
| 信息流 | `build_worker_context`(卡 + 父卡 handoff + 评论…) | 父 agent 直接把 goal/context 塞给子 agent |

## 1. Profile 嵌套(cto → security-leader → security-dev)= 走看板,深度无限

**能,且正路是看板。** 机制:

- `spawn: orchestrator` 的角色(如 cto)decompose / `kanban_create` 建卡 → 卡 `assignee=security-leader`(一个 profile)。
- `security-leader` **也设 orchestrator**,它跑自己的卡时 `kanban_create` 子卡派给 `security-dev`(`spawn: leaf`)。
- **每一级都是具名 profile,深度无硬限制**(`kanban_db.py` 卡树无 depth cap,不像 delegate 的 [1,3])。

佐证:decompose 把 triage 卡扇成子卡 DAG,**"root 仍活着、成为所有子卡的 parent,全部完成时 root 的 assignee(orchestrator profile)醒来,可判断完成并再加卡"**(`hermes_cli/kanban_decompose.py` 头注释)。worker 有 `kanban_create` "spawn follow-up work"(`tools/kanban_tools.py:159`)。一次 `decompose` 只下 **2 级**(root→children,子卡出来是 `todo` 不是 `triage`,不自动递归);**更深靠 orchestrator 子卡再建卡 / root 再加卡 / 把卡重放回 triage**。

> ⚠️ 代价:每多一级 orchestrator = 多一层"判断+建卡"的 LLM 调用 + 编排开销。**够用就好,别为对称加层。**(team-ops `checkup` 该盯:加中间层会不会和上下游路由混淆。)

## 2. Subagent 委派(`delegate_task`)= 深度受限 [1,3]

与看板不同,**会话内子代理委派有硬深度限**:

- `MAX_DEPTH = 1`,**默认扁平:parent(depth 0) → child(depth 1);孙子被拒**(`tools/delegate_tool.py:133`)。
- 可配 `delegation.max_spawn_depth`,**钳制在 [1,3]**(`_get_max_spawn_depth`,delegate_tool.py:395)。抬到 2-3 才解锁嵌套编排。
- 子代理**默认不能再委派**(delegate_task 从 child 工具里 strip 掉,delegate_tool.py:47 "no recursive delegation");**但 `role='orchestrator'` 的子代理会重获委派权**(delegate_tool.py:119-121,且 `max_spawn_depth>=2` 时)。
- 委派的是**泛化子代理**(`_build_child_agent(task_index, goal, context, ...)`,delegate_tool.py:870)—— 吃 goal+context+role,**不是具名 profile/SOUL**。

→ 所以 **"组织架构式的 profile 嵌套"用看板(§1),不用 delegate_task**;delegate_task 适合"当轮并行子工作"。

## 3. 卡与卡之间的信息传递 = `build_worker_context`

**核心函数:`build_worker_context(conn, task_id)`(`hermes_cli/kanban_db.py:6719`)** —— worker 认领卡时**自动**组装的完整初始上下文,docstring 明确 6 段顺序:

```
1. Task title
2. Task body(8KB 上限)                                  ← 这张卡的 spec
3. Prior attempts on THIS task(重试历史 runs)
4. ★ Structured handoff results of every done PARENT task ← 卡间信息传递就在这
     —— 优先 run.summary / run.metadata,回退 task.result
5. Cross-task role history(该 assignee 最近 5 条完成的 run)
6. Comment thread(最近 30 条评论)                        ← 仅存量 Hermes 板的历史交接
(+ Attachments:文件,绝对 stored_path 给 worker 自己读)
```
全部**有界**(`_CTX_MAX_*`,kanban_db.py:181-184),防 context 爆。

> 这段描述的是存量 Hermes 板。新 Backlog Card 的交接已经收敛为
> `INHERITED / NOTES / FINDING / ACCEPTANCE` 四条边，自由 `kanban_comment` 不再公开。

链路三块:① 边 = `task_links` 表(`SELECT parent_id FROM task_links WHERE child_id=?`,kanban_db.py:~6843);
② 完成写 handoff:`handoff_summary = summary if summary is not None else result`(kanban_db.py:3932)→ 落到 `task_runs`;
③ 子卡 `build_worker_context` 自动注入每个 **done** parent 的 `run.summary`(无则 `task.result`)。worker 也可主动 `kanban_show`(`tools/kanban_tools.py:339`,返回 parents/children/comments/runs)。

> **卡间不是"消息直传",是经看板的结构化交接**:parent 写 summary → 子卡上下文自动带上。多级派卡(§1)的信息流就靠这条链,每一跳 parent summary 自动喂下一跳。

## 4. 共享 board + 隔离 session(切 profile 时看得到卡、但没有聊天上下文)

**看板是【共享】的,故意的**(`hermes_cli/kanban_db.py` 模块 docstring):
> *"Profiles intentionally collapse onto a shared board: it IS the cross-profile coordination primitive. A worker spawned with `hermes -p <profile>` joins the same board as the dispatcher."*
> *":229 The kanban board is shared across profiles **by design** ... resolving through the active profile's HERMES_HOME would silently fork the board per profile, which breaks the dispatcher/worker handoff."*

所以**切到 profile A**:

| | 答案 | 依据 |
|---|---|---|
| 看得到上层 leader 派给 A 的卡? | **能** | board 共享;A(toolsets 含 `kanban`)`recall_board(view=mine)` 即见(整板视野 `view=list/boards` 为座舱专属)。卡 `assignee` 必填(kanban_tools.py:735 "name the profile that should execute") |
| 有 leader 的聊天上下文? | **没有** | session/memory **per-profile 隔离**;leader 的对话不在 A 空间 |
| A 怎么拿任务信息? | 经**卡**(body+parent handoff+comments),**不经聊天** | `build_worker_context` / `kanban_show` |

**为什么这样设计**(回答"难道不是基于 profile 传递?是隔离难做才这样?"):

- 任务**是**基于 profile 的(`assignee`=profile);board **没有**完全隔离——它**故意共享**(协调原语)。
- 聊天上下文不传是**刻意设计,不是做不到**:Hermes 选**经看板的结构化交接**(body/summary/comments/parent-results)而非**隐式聊天上下文共享**。decompose 原话:*"Each child task body is what a fresh worker will read with **no other context**."*
- 好处:**有界**(防 context 爆)、**可并行+可重现**(每 worker 拿新鲜自包含上下文,重试也干净)、**handoff 是显式契约**(写进去的事实,不靠"聊天里恰好说过")。

→ **模型 = 共享看板(协调)+ 隔离会话(执行)+ 卡作为显式结构化交接(信息流)。**

## 5. OC 远程 CC 手怎么适配这些原生行为

OC 的桥(`brain-mcp/bridge.py` + `infra/build/patches/0001-kanban-handoff-worker.patch`)**插进原生 worker 生命周期、不是平行路径**:patch 的 `_handoff_worker_argv` 让 `_default_spawn` 多一支(assignee ∈ `handoff_roles` 或卡带 `external-bridge` skill → 起桥而非 LLM worker),桥**继承同一份 worker env**(`HERMES_KANBAN_TASK/_RUN_ID/_BOARD/_DB`),patch 原话 *"reuses the entire native worker lifecycle ... instead of a parallel execution path"*。→ 同卡/同 run/同 board,§1-4 机制**全不破**。

CC 手经 **brain-mcp 工具**读写卡。两个已做的适配(2026-06):

1. **`work_context` 复用原生 `build_worker_context`**(`brain-mcp/kanban_tools.py:get`,返回 `context` 字段)——
   此前 brain-mcp 的 `get` 只给 build_worker_context 的子集(缺 prior-attempts/role-history/attachments)。
   现在直接 `kb.build_worker_context(conn, task_id)` → **bridge CC 读到与原生 LLM worker 全等的 6 项**,零漂移。
2. **远程附件缺口由 `work_context` 取回**(`brain-mcp/kanban_tools.py:attachment_get` + `server.py`;原 `attachment_get` MCP 工具已并入 `work_context` 的 `fetch=` 参数)——
   build_worker_context 用绝对 `stored_path` 暴露附件,**远程 CC 在另一台机读不到**。brain-mcp 跑在脑侧主机、文件在本地,
   故由它读 blob、经 MCP(tailnet)流给远程 CC(text→utf-8 / binary→base64,2MB 上限),**免挂载**。

验证:`OC_HERMES_SRC=$(pwd)/vendor/hermes-agent python3 brain-mcp/selftest_worker_context.py`(12/12,
含 parent handoff 注入 + 附件取回);未回归 `selftest_runid`(12/12)/`selftest_bridge`(20/20)/`selftest_team`(14/14)。

**纪律**:上游 CC 完成时 `work_signal` 必须同时带 `result`+`summary`(桥据此做原生 complete,`result`/`summary` 都透传),否则下游 parent-handoff 是空的(= OC roster worker 纪律已要求的 `kanban_complete(summary, metadata)` —— 后者是脑侧原生 helper 签名,由桥代手调用)。

> ⚠️ **更正(2026-08-02,commit `73de83c`)**:上面这条纪律此前**在签名上不可能满足** —— `work_signal`
> 根本没有 `summary` 参数(`work_api.py`),`bridge.tick` 也是位置传参调 `complete(result)`、`summary`
> 恒为 `None`。即:外部执行的卡**永远**走 `handoff_summary = ... else result` 回退,交接被压成一行
> 字符串;`result` 也缺时更会静默塞 `"done (external hand)"`,下游子卡把这七个字当成上游真实产出读。
> 现已三处补齐(`signal()` / `work_signal()` / `bridge.tick()`),纪律**才真正可执行**;两者都缺时改为
> 自描述占位符 + 一条 `handoff:missing` OUTBOX 告警事件(不再静默)。
> 覆盖见 `brain-mcp/tests/selftest_handoff_chain.py`(此前 `selftest_worker_context` 绕过了
> work_signal→bridge 这条路、断言还用 `or` 分辨不出落的是哪个字段;`selftest_bridge` 则只断言
> `active_runs` 投影,不看子卡 context —— 交集是盲区)。

## 6. 对 OC 的设计启示

- **多级团队(cto→leader→dev)用看板 orchestrator 链**,天然支持、信息流自动;**别用 delegate_task 搭组织树**(深度钳死、非具名)。
- 这套"共享 board + 隔离会话 + 卡作契约"**天生契合 OC 的"外部手=report-only 异步 subagent"**:手读卡→干活→写 summary→下游自动读到,**不需要也不应该共享聊天上下文**。
- 远程手只要 brain-mcp 在脑侧 + tailnet 通,`work_context`(全 context + `fetch=` 取附件)就把"手拿到的 context"补成与原生 worker 全等。
