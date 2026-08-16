---
id: "0083"
title: "看板切能力 —— Cockpit 原生承接 Hermes 看板的读模型与写动作闭集;修订 ADR 0079 的 Panel 面边界"
status: accepted
date: 2026-07-31
deciders: [founder, architect]
tags: [cockpit, kanban, hermes, board, capability-projection, bot-surface, concurrency, dag]
decision: "按 ADR 0082 的『切能力』主路,把 Hermes 看板作为**档2 私域可控面**原生投影进 Cockpit:①【读】三个投影各走各的路 —— 板(`board_digest`)与图(`subgraph`,自带 depth)走**快照**,卡详情(`get`,含 body/comments 正文)**必须走按需端点、绝不进快照**(metadata-only 内核 ADR 0062 不放松);②【写】放行一个**四动作闭集** `board.comment / board.complete / board.block / board.cancel`,全部复用已存在的 `kanban_*` 工具,Brain 侧零新写代码;③【明确不放行】`kanban_claim`(认领是执行手的动作,人去 claim 会与 dispatcher 抢同一个 run)、`kanban_sweep`(家务)、**改依赖边**(改图=改执行计划,且 Hermes 侧无对应工具);④【并发】ADR 0010 的 run-id 守卫**必须穿透到 UI**:`complete/block` 原样回传 `expected_run_id`,收到 `stale: true` **禁止自动重试**,只能刷新并告知人;⑤【渲染】不引入任何图库,用 `subgraph` 自带的 `depth` 做 CSS grid 分层 + SVG 连边,`truncated` 必须显式呈现;⑥【边界修订】本 ADR **修订 ADR 0079 的一条边界**——`BOT_PRIMITIVES` 从只含 `memory_write` 扩为再含新的 `BOARD_INTENTS` 闭集,即『看板原语不进入公网 Panel 的 MCP 面』这一条不再成立,其余 0079 决定原样有效;⑦【权限】`board.*` 一律 `audiences: [founder]`、`effect: write` 配 `authorization: preview`,Partner 403 且快照按 `projectRef ∩ public` 裁。看板留在 **Card 层**,不上卷到 WorkItem 层;WorkItem 详情页经 `runtime.root_card_ref` 下钻到自己的子图,该字段为 null 时 fail-soft。"
why: "看板是**人 ↔ 任务**的最底层一环:每一次派工、阻塞、验收都在这里发生。它不在 Cockpit 里有清晰的操作视图,产品就是不完整的 —— 每次都要跳去另一个系统,而那个系统还在私域、公网终端不一定够得到。ADR 0082 判定看板是档2(写入有 schema、经派工与 approvals 这道中介、逐次可审可回),且切面必须在协议层做。落到实处时发现成本远低于预期:`subgraph()` 早已实现且自带 `depth`,`active_runs` 的依赖关系早已在快照里,四个写工具早已带 run-id 守卫在 COCKPIT_SURFACE 上跑 —— OC 已经把最贵的部分(准入链、ACL、审计、工具路由、投影管道)建完了,本轮只是把有限的命令闭集接上去。这条路的安全性是**结构性**的:Cockpit 物理上只有这四个动作的调用能力,chat 不在闭集里,不需要任何白名单去挡它。唯一真正的代价是要修订 ADR 0079 的一条明文边界(`gate/persona.py` 的『其它看板原语不进入公网 Panel 的 MCP 面』),这不是顺手改一行,而是一次显式的边界重判:当时把看板原语挡在外面是因为没有分档判据,只能一刀切;现在有了可控性判据,四个动作逐条过判后放行,`claim/sweep/改依赖` 继续挡住。卡详情走按需端点而非快照,是因为它含 body/comments 正文,而快照恒 metadata-only —— 这条内核一个字都不放松。"
design_refs: ["control-plane"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0079", "0082"]
related_to: ["0010", "0062", "0066", "0072", "0077", "0081"]
kanban: ""
---

# 0083. 看板切能力(Cockpit 原生承接 Hermes 看板)

> **一句话(Y-statement)**:在"看板是人↔任务的最底层一环、却只存在于私域 Hermes WebUI"的 context 下,
> 面对"怎么只把看板放行给 Cockpit 而不放行 chat"的题,我们决定**按 ADR 0082 的切能力主路,
> 投影看板读模型 + 放行四动作写闭集**,放弃"反代整个 webui"与"在 Cockpit 复制一个 Task 编辑器",
> 以达成**危险动作结构性不可表达 · Brain 侧零新写代码 · 并发守卫穿透到 UI**,
> 接受**必须修订 ADR 0079 的一条边界**与**卡详情不能进快照**,且 **glue-only**(复用既有工具与管道)。

## Context

### 1. 为什么必须做

ADR 0081 把 Card/DAG/Run 的操作面留在 Hermes WebUI,Cockpit 只看业务摘要。但看板是**人 ↔ 任务**
的最底层一环:派工、阻塞、验收都在这里发生。它不在 Cockpit 里,意味着任何一次推进都要跳系统,
而那个系统在私域、公网终端不一定够得到 —— 产品是断的。

### 2. 为什么现在能做

ADR 0082 给了判据:看板是**档2 私域可控面**(写入有 schema · 经派工与 approvals 中介 · 逐次可审可回),
且切面要在协议层做。看板恰好**有完整的协议表示**,chat 恰好没有 —— 这就是能只放行前者的原因。

### 3. 已有的地基(核实过,不是估计)

| 能力 | 现状 |
|---|---|
| `kanban_tools.subgraph(root_id)` | ✅ 已实现,返回 `{cards[{id,title,assignee,status,depth}], links[], truncated}`,**自带 depth** |
| `active_runs()` 的依赖关系 | ✅ 已在快照 `runs` 源里(`depends_on` / `unlocks`) |
| `board_digest()` | ✅ 已在快照 `kanban` 源里 |
| `kanban_comment/complete/block/cancel` | ✅ 已注册在 COCKPIT_SURFACE(`:8932`),带 ADR 0010 run-id 守卫 |
| 唯一写路径 | ✅ 全经 `native/hermes_native.py` 反腐层 → `hermes_cli.kanban_db` 事务,不裸操作 sqlite |
| Cockpit 准入 / ACL / 审计 / Bot 工具路由 | ✅ 已部署(ADR 0072 / 0079) |

**最贵的部分已经建完了。**

### 4. 挡路的那条边界

[`brain-mcp/gate/persona.py`](../../brain-mcp/gate/persona.py) 明文写着:

```python
# Bot 只需项目记忆写原语；其它看板/housekeeping 原语不进入公网 Panel 的 MCP 面。
BOT_PRIMITIVES = frozenset({"memory_write"})
```

这是 ADR 0079 的显式决定。当时**没有分档判据**,只能一刀切;现在有了,需要逐条重判。

## 决策

### 1. 读:三个投影,三条不同的路

| 投影 | 数据源 | 走哪条路 | 为什么 |
|---|---|---|---|
| **板 board** | `board_digest()` | 快照(已在) | metadata,量由 limit 控住 |
| **图 graph** | `subgraph(root_id)` | 快照(新增源) | 只有 id/title/assignee/status/depth,**无正文** |
| **卡详情 card** | `get(task_id)` | **按需端点,绝不进快照** | 含 `body` / `comments` = **正文** |

> ★ **卡详情不进快照**是硬约束:快照恒 metadata-only(ADR 0062),这条一个字都不放松。
> 按需端点的形制照抄 `context_read`——经 Panel 鉴权后按 id 委派读取,正文瞬时不落盘。

### 2. 写:四动作闭集(Brain 侧零新代码)

| 动作 | 复用工具 | 守卫 |
|---|---|---|
| `board.comment` | `kanban_comment` | append-only |
| `board.complete` | `kanban_complete` | **需 `expected_run_id`** |
| `board.block` | `kanban_block` | **需 `expected_run_id`** |
| `board.cancel` | `kanban_cancel` | archive + 关 run |

### 3. 明确不放行(逐条给理由,不是省略)

| 不放行 | 理由 |
|---|---|
| `kanban_claim` | **认领是执行手的动作**。人去 claim 会与 Hermes dispatcher 抢同一个 run,制造出一个没有执行者的 running 卡 |
| `kanban_sweep` | 家务原语,不是工作面 |
| **改依赖边**(`task_links` 写) | 改图 = 改执行计划,风险等级与"推进一张卡"完全不同;且 Hermes 侧本就无对应工具 |
| 解除阻塞 / 改指派 / 改优先级 | Brain 侧**当前确实没有**对应工具(`blocked→ready` 需配 `recompute_ready`)。要做得先加工具,不在本轮闭集 |

### 4. 并发:run-id 守卫必须穿透到 UI

Hermes dispatcher 与人**同时**在写这张表,ADR 0010 的守卫是唯一保护:

- UI 从卡上原样带回 `current_run_id` 作为 `expected_run_id`;
- 返回 `stale: true` 时**禁止自动重试** —— 刷新 + 明确告诉人"这张卡已被推进"。

**吞掉 stale 去重试 = 把并发保护废掉。** 这条写进契约,不是实现建议。

### 5. 渲染:不引入图库

`subgraph` 自带 `depth`,且 Hermes 的边是**单类型 parent→child**(图接近树):
用 CSS grid 按 depth 分列 + SVG 折线连边即可。上 reactflow / dagre 是在为"通用图"付费。

`truncated: true` 必须**显式呈现"图被截断"**,不得装作完整。

### 6. 层次:看板留在 Card 层

**不把 DAG 上卷到 WorkItem 层。** WorkItem 是粗粒度业务对象,Card 是执行细节 —— 强行合并会污染
两边的读模型。两个入口共用同一组件:

- **运行页**:列表 ↔ 看板 视图切换;
- **WorkItem 详情页**:经 `runtime.root_card_ref` 下钻到自己的子图。

⚠️ binding saga 尚未落地,`root_card_ref` 可能为 `null` → **fail-soft**,不报错、不空白页。

### 7. 边界修订:ADR 0079 的一条

```python
BOARD_INTENTS = frozenset({
    "kanban_comment", "kanban_complete", "kanban_block", "kanban_cancel",
    "kanban_subgraph",          # 读:图
    "kanban_card",              # 读:卡详情(按需正文)
})
BOT_PRIMITIVES = frozenset({"memory_write"}) | BOARD_INTENTS
```

**本 ADR 只修订这一条边界**(「其它看板原语不进入公网 Panel 的 MCP 面」不再成立);
ADR 0079 的其余决定 —— Bot 独立角色/端口、`tools/tool_calls` 原生循环、preview write 暂停等人决策、
Panel/Gateway 独立 Tailscale 身份、Semantic 单一 transport copy —— **原样有效,不受影响**。

### 8. 权限

- `board.*` 一律 `audiences: ["founder"]`;Partner 403(默认已 fail-closed)。
- `effect: write` 配 `authorization: preview`(人确认后执行,同 `declaration.upsert`)。
- 快照的 board / graph 按 `projectRef ∩ public` 裁 —— Partner 连读都只看得到公开项目的板。

### 9. 分期

| 期 | 内容 | 主要改动面 |
|---|---|---|
| **P0** | 读:板 + 图 | Brain `projection/adapters/kanban.py` 加 subgraph 源;Cockpit contract/panel/web |
| **P1** | 卡详情按需端点 | Brain 薄读工具;Panel 按需路由;Web 详情抽屉 |
| **P2** | 四动作写闭集 | Brain `gate/persona.py` BOARD_INTENTS;Cockpit bot-tool / registry / router |
| **P3** | 解除阻塞 / 改指派 / 改优先级 | Brain 需新工具(本轮不做) |

实施权威见 [`docs/briefs/cockpit-board-surface-spec-and-plan.md`](../briefs/cockpit-board-surface-spec-and-plan.md)。

## Consequences

**好的**

- 看板第一次在 Cockpit 里有原生操作视图,推进工作不再必须跳系统。
- 危险动作(chat / claim / 改图)因**不在闭集里而结构性不可表达**,不需要白名单去挡。
- Brain 侧写路径零新代码,复用已带守卫的工具 —— 不新增可能坏的执行面。
- 图渲染零新依赖。

**代价 / 已接受**

- **修订了 ADR 0079 的一条边界** —— Panel 的 MCP 面从"只有记忆写"扩到"记忆写 + 看板六件"。
- **卡详情不能进快照** → 多一条按需链路,离线/私域不可达时详情不可用(与 ADR 0072 的取舍一致)。
- **解除阻塞等动作本轮做不了** —— Brain 侧确实没有工具,不假装有。
- **Cockpit 与 dispatcher 并发** → 依赖 run-id 守卫;守卫被吞就会静默丢写。

## 明确不做

- 不做 chat(ADR 0082 档3)。
- 不做拖拽改依赖、不做 `claim`、不做 `sweep`。
- 不引入图库,不做虚拟滚动/分页(先靠 `limit`,量真的上来再说)。
- 不把 DAG 上卷到 WorkItem 层。
- 不反代 Hermes WebUI(ADR 0082 §7:切能力优先于切路由)。
