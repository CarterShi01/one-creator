---
doc: design
title: "命令面 — /do 放大意图 · /next 压缩注意力 · Kanban/ACP 薄胶水"
status: current
adrs: ["0005", "0007", "0008", "0009", "0010", "0081", "0083", "0084", "0089", "0093", "0094"]
last_reconciled: "2026-08-06"
---

# 命令面

OC 手侧用户命令只保留四个:`/do`、`/next`、`/learn`、`/brain`。本章只讲前两个。

`/do` 是人 → 系统:把一句意图放大成 WorkItem、DAG、配队与当前 session 的执行启动。
`/next` 是系统 → 人:把无界状态压缩成当前需要人处理的注意力队列。

旧 `/team`、`/work` 已退役。它们暴露的是系统内部分类(队伍/活、new/plan/items/enable),
不是用户动作。

## 1. `/do`

`/do <一句话>` 必须一次摊开、一次点头:

1. 判断是否需要上板,并给理由。
2. 定位新 WorkItem 或追加到已有 WorkItem。
3. 起草 WorkItem 元数据,不要求用户填表。
4. 拆 DAG,预演人工推进计划,确认点头后当前 session 先做什么、哪些要人。
5. 顺手配队,缺角色/能力要说明,不能静默。
6. 等用户确认后同时落 WorkItem + DAG。
7. **立即 kick execution**:当前 session 先推能安全执行的 ready 项;runner 只在明确可用时作为后台补充。
8. 回执必须包含 WorkItem ref、Card refs、座舱链接、已启动/等待人的说明。

硬边界:敲 `/do` 本身不自动落板;用户点头后也不能只落板不启动。

## 2. `/next`

`/next` 永远回答一个问题:

> 现在需要我处理什么?

它不按 L3 前/后拆两套心智。runner 出现后只是抢先消费不需要人的 ready 卡,让队列变短;
`/next` 的定义不变。

注意力来源按优先级聚合:

1. ACP/Hermes live run 投影到 Kanban 的 pending approval/clarify。
2. 等验收、打回、撤销、接手。
3. runner 离线、超预算、driver 不可用等健康异常。
4. 必须人亲自执行的 ready 卡。

人工执行卡展示前必须走只读 inbox:先 `work_changes` / `recall_board(view=mine)` 压缩候选,
用户确认后才进入 worker 闭环:`work_next → work_context → 执行 → work_signal → work_alive`。
这只是 `/next` 的一种 item,不是命令的全部语义。

## 3. 双面分工

| 操作 | 权威入口 |
|---|---|
| 提事 / 拆图 / 配队 / 设自治 | CLI `/do` |
| 人的注意力队列 | CLI `/next` 与 cockpit 对等 |
| 人工执行一张卡 | CLI `/next` |
| approval / clarification / design choice | ACP live run → Kanban pending item;`/next` 与 cockpit 都可答 |
| 验收 / 打回 / 撤销 / 接手 | `/next` 与 cockpit 对等 |
| 全局视野、goal、area、项目声明 | cockpit |

双面可以都有入口,但真相只能一份。CLI 与 cockpit 不复制状态,只写同一套 brain/Hermes store。

## 4. Kanban 与 ACP 的分层

Kanban 是 Task 真相源:WorkItem、Card、DAG、owner、run_id、blocked/unblock、acceptance 都归它。

ACP/Hermes Gateway 是 live run 交互面:message、progress、tool、approval、clarify、respond 都归它。

runner 只做 glue:

1. 从 Kanban 经 `work_next(executor=hermes)` pull 适合 Hermes 执行的 ready card。
2. 用 card context 启动 Hermes ACP run。
3. 把 completed/failed 映射成 `work_signal`。
4. 把 pending approval/clarify 持久投影成带 `OC_HITL_REQUEST` marker 的 Kanban comment + blocked card。
5. 用户从 `/next` 或 cockpit 回答时,若 live session 还活着就 respond 回 ACP;否则保留答案供 runner durable resume。

手面开放两组 agent relay 能力,但入口语义不同:

1. `/next` 只用 `work_pending` / `work_respond` 处理上浮到 board 的 pending HITL,不直接操作 live run。
2. `/brain` 可用 `agent_run_start/observe/cancel` 起一个临时 Hermes run,并用
   `agent_run_status/approve/clarify/message` 处理这个 run 的即时交互。

这不是让用户学第二套命令树,而是让 CLI 的 `/brain <自然语言>` 与 oc-cockpit Action bot 共用同一条通天窗。

不新增 OC 自有 `decision_request` 协议,也不引入第二套 Task 状态。

## 5. 不变量

1. 手不直接改 Card 控制态;仍通过 `work_signal` 或 cockpit/brain 的既有写路。
2. `board` 与 `run_id` 必须一路带回;未知 board 不猜、不静默新建。
3. `/do` 的 coverage 必须在确认前展示;确认后必须启动推进。
4. `/next` 只报影响当前 principal 的 item;跨用户不可见。
5. `truncated`、`failed_boards`、`unattributed` 必须如实上浮。
6. 当前用户体验人工优先;runner 标准 driver 是 `hermes-acp`,但在低成本 CC/Codex ACP 底座建好前不作为主路径承诺。
7. Claude Code/Codex 只有未来 ACP 化 driver 插槽,legacy CLI 不能定义 L3 语义。
