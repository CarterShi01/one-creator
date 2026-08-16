---
doc: design
title: "命令面 — 编译列(/ask · /result)× 收敛列(/do · /next)· Kanban/ACP 薄胶水"
status: current
adrs: ["0005", "0007", "0008", "0009", "0010", "0081", "0083", "0084", "0089", "0093", "0094", "0095", "0099"]
last_reconciled: "2026-08-13"
---

# 命令面

## 0. 一张 2×2(ADR 0095)

OC 是一台上下文编译器。它的用户命令按**方向 × 算子**排成两列,不是一个平铺的列表:

|  | **编译**(保真 · 翻译) | **收敛**(压缩 · 落地) |
|---|---|---|
| **人 → agent** | **`/ask`** 把一句话放大成意图保真的 agent prompt | **`/do`** 落成 WorkItem + DAG 并启动 |
| **agent → 人** | **`/result`** 按人当初的关注点翻译一张卡的结果 | **`/next`** 压成现在该你处理的可决项 |

`/learn`(回流)与 `/brain`(问脑)是横切,不进本表。

**为什么是这四格**:CLAUDE.md 定义了两个接收者、两种分辨率,但收敛那一列先落地了、
编译那一列一直空着 —— 于是「上下文编译器」只有落地与压缩,没有任何保真动作。
ADR 0095 补齐编译列。

**两列的姿态相反,这是刻意的:**

- `/ask` **先质询再服从**;`/do` **服从并放大**。塞进同一个命令必然互相污染
  (要么每次都拦一下,要么让模型自己判断该不该拦 = 靠自觉 = 必漏)。
- `/next` 回答**"要不要你动手"**;`/result` 回答**"这到底意味着什么"**。
  筛选做到极致,输出仍是一串互不相关的原子事实 —— 理解不是靠更好的摘要产生的,
  是靠**同一张表被反复更新**产生的。

**两个编译命令共用同一张表**:`/ask` 列出的关注点由 `/do` 写进 WorkItem 的
`ask{verbatim,premises,not_this}`,`/result` 就是照着它逐条汇报、写进 `ledger[]`。
没有前者,后者只能猜人在意什么。

`/team`、`/work` 曾按"暴露的是系统内部分类(队伍/活、new/plan/items/enable)而非用户动作"
被退役,**2026-08-08(commit `45b7b11d`)又恢复为显式域命令** —— 它们与 `/project`、`/ocgoal`
一起构成四条**域前门**。当前命令真相统一位于 `distribution/entrypoints/specs/`；DomainSurface 只声明
领域 operation 与 operator，不携带厂商命令文件或 slash 格式。

**恢复不推翻封顶法则,是把两类命令分开了:**

| | 2×2 那四格 | 域前门 |
|---|---|---|
| 是什么 | **人机默认入口** —— 按方向×算子编译上下文 | 用户**明确要按某个域操作**时的显式入口 |
| 谁 | `/ask` `/do` `/result` `/next` | `/team` `/work` `/project` `/ocgoal` |
| 默认吗 | ✅ 用户说"做 X"一律走 `/do` 的预演流程 | ❌ 只在用户点名该域时用 |
| 登记在 | `distribution/entrypoints/specs/` | `distribution/entrypoints/specs/`，并引用对应 Domain operation |

`/work` 自己的头注写着这条纪律:「`/do` / `/next` 仍是默认人机入口;若用户只是说"做 X",
转入 `/do` 的预演流程」。**封顶法则守的是"命令要对应人的真实动作",不是命令的个数** ——
四条域前门对应"我要管这个域"这个真实动作,与 `/ask`/`/result` 同理,故不破封顶。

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
2. WorkItem 台账中未 ack 的 `broken` 判断(继续做会扩大返工)。
3. 等验收、打回、撤销、接手。
4. apply 失败或待批准的 `team_resource_draft`。
5. runner 离线、超预算、driver 不可用等健康异常。
6. 必须人亲自执行的 ready 卡。

人工执行卡展示前必须走只读 inbox:先 `work_changes` / `board://{project}/mine` 压缩候选,
用户确认后才进入 worker 闭环:`work_next → work_context → 执行 → work_signal → work_alive`。
这只是 `/next` 的一种 item,不是命令的全部语义。

Team draft 同样先只读:`team_draft_list(pending)` + `team_draft_list(failed)` 只返回有界摘要,
聚焦一条时再 `team_draft_get`。用户明确批准后,`/next` 先以 `source=command:/next`
调用 `approval_prepare`,再把回执三元组交给 `team_draft_decide(approve)`;要求修改/驳回也只写
同一条 draft 状态。它**不转 WorkItem/Card、不交 runner、不直接调 apply/team_upsert**。
Cockpit 与 `/next` 因此只是同一 draft ledger 的两个触发面,不是两套审批系统。

## 2.5 `/ask` 与 `/result`

两条命令各有专章,**本章不复述**(同一面不许两处讲):

| 命令 | 一句话 | 专章 |
|---|---|---|
| `/ask` | 落地**之前**推敲:主线冲突(带出处)· 前提 · 分歧点 · 天花板;产物是一份给 agent 的 prompt,**零存储** | [`ask-command.md`](ask-command.md) |
| `/result` | 按**人当初写下的关注点**为轴汇报一张卡,四态闭集 `met/shifted/broken/new`,其余黑盒 | [`result-command.md`](result-command.md) |

横切的 `/brain` 同样有专章:它是**系统的导航手**,回答关于系统本身的定位/导航/落位三类问题,
只解释与判断、永不改变系统状态,见 [`brain-command.md`](brain-command.md)。本章不复述。

两者共用一张表:`/ask` 列出的关注点由 `/do` 写进 WorkItem 的 `ask{verbatim,premises,not_this}`,
`/result` 照着它逐条汇报、写进 `ledger[]`,`broken` 上浮成 `/next` 的第 5 类。

## 3. 双面分工

| 操作 | 权威入口 |
|---|---|
| 推敲一个还没定的想法 | CLI `/ask` |
| 提事 / 拆图 / 配队 / 设自治 | CLI `/do` |
| 读懂一张卡到底发生了什么 | CLI `/result` |
| 人的注意力队列 | CLI `/next` 与 cockpit 对等 |
| 人工执行一张卡 | CLI `/next` |
| approval / clarification / design choice | ACP live run → Kanban pending item;`/next` 与 cockpit 都可答 |
| team resource draft 批准/返修/驳回 | team draft ledger → `/next` 与 cockpit 共用 `team_draft_decide` |
| 验收 / 打回 / 撤销 / 接手 | `/next` 与 cockpit 对等 |
| 全局视野、goal、area、项目声明 | cockpit |

双面可以都有入口,但真相只能一份。CLI 与 cockpit 不复制状态，
只经同一套 Brain 意图写入 Storage-backed authority。

## 4. Kanban 与 ACP 的分层

WorkItem 是业务/验收边界；Storage `work.unit` 的 Backlog 是 Card/DAG 真相源；
principal `work.runtime-db` 是 owner/lease/run event 真相源。

ACP/Hermes Gateway 是 live run 交互面:message、progress、tool、approval、clarify、respond 都归它。

runner 只做 glue:

1. 经 `work_next(executor=hermes)` 从 Backlog pull 适合 Hermes Hand 执行的 ready card。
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
8. `/ask` 零存储:唯一活下去的是关注点三件,由 `/do` 写进 WorkItem;绝不建第二套任务地图。
9. `verbatim` 永不参与控制 —— 只作为文本进定界块,不参与路由/权限/拼路径。
10. 台账条目必须锚定意图里既有的条目;`verdict=new` 是唯一允许无锚的一档,孤儿即红。
11. `ledger` 只能经 `workitem_ledger` 追加,**不进 `workitem_update` 的业务 patch 面** ——
   一次 patch 覆盖整段历史等于抹掉理解的来源。
12. Team draft 只能经 `team_draft_list/get/decide` 进入 `/next`;批准前必须有针对该 draft 的
    `approval_prepare` 回执,且不得为它另建 WorkItem/Card 或复制审批状态。
