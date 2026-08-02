---
id: "0087"
title: "运行页看板按 WorkItem 切分 —— 修订 ADR 0083 §6 的层次分派"
status: accepted
date: 2026-08-02
deciders: [founder]
tags: [cockpit, kanban, workitem, board, ia]
decision: "运行页的看板分辨率从**项目板**改为**一个 WorkItem 一块板**(卡集 = 该 WorkItem `root_card` 的执行子图),并把生命周期/持球者两排筛选提升为**两个分辨率共用**。这**修订 ADR 0083 §6** 的层次分派 —— §6 把项目板派给运行页、把子图下钻派给 WorkItem 详情页,本 ADR 让运行页也按 WorkItem 切。0083 的其余部分(四动作写闭集、卡详情走按需端点、run-id 守卫穿透、Partner 裁剪)**原样有效**。切不动时(无 `root_card`,典型是 Partner 被服务端裁掉 join key)**退回项目板**,不伪装成空板。"
why: "创始人的心智模型是「WorkItem 是顶层的一个活,看板是这个活的详情,卡比 WorkItem 细一级」;而 0083 §6 当时按『读模型不污染』把 DAG 钉在 Card 层、只允许详情页下钻。落地后发现 §6 的分派在运行页产生了一个断层:人在运行页看到的是**全项目**混在一起的六列,没法回答『这个活走到哪了』——而那正是运行页存在的理由。改判的依据不是审美:板在物理上是**项目级**的(`workitem_service.py` 按 `board_refs_by_project` 取板,一个项目一块板,所有 WorkItem 的 root card 都挂在上面),所以『按 WorkItem 看』这层切分**必须由消费侧做**,Brain 不存在第二种板。代价是诚实性负担全落在前端,且**子图 ≠ 严格的成员集**(见后果),这些必须逐条显式呈现,不能靠沉默。"
design_refs: []
depends_on: ["0083"]
related_to: ["0081", "0062", "0010"]
project: "one-creator"
superseded_by: null
---

# 0087. 运行页看板按 WorkItem 切分(修订 ADR 0083 §6)

> **一句话(Y-statement)**:在"运行页的看板是全项目六列、回答不了『这个活走到哪了』"的 context 下,
> 面对"WorkItem 与 Card 差一层、而 Hermes 只有项目级板"的题,我们决定
> **在消费侧按 `root_card` 的执行子图把板切成一个 WorkItem 一块**,
> 放弃"维持 §6 的分派"与"在 Brain 造第二种板",
> 以达成**运行页可直接回答业务粒度的进度问题**,
> 接受**子图不是严格成员集**与**诚实性负担全在前端**。

## 为什么 / 取舍

| 选项 | 结果 |
|---|---|
| 维持 0083 §6(项目板 + 详情页下钻) | 运行页答不了"这个活走到哪了";要看得跳详情页,一次一个 |
| **消费侧按子图切(选中)** | 零 Brain 改动;卡集来自已在快照里的 `board_graphs` |
| Brain 新增 workitem-scoped 板投影 | 数据其实已被算出来(`adapters/workitems.py` 取 subgraph 到 5000 节点)但被丢弃;要新投影 + 新白名单。**留作后路**,不是现在 |

选消费侧,是因为 Brain 侧**没有**第二种板可投——板就是项目级的,切分是纯粹的读模型问题。

## 后果

**好**
- 运行页直接按业务粒度回答进度;筛选两排跨分辨率共用,点"阻塞"看板跟着收窄。
- WorkItem 详情页有站内入口下钻到自己的板(`?v=runs&bv=board&wib=<id>`)。

**代价 —— 都必须在 UI 上显式说出来,不能沉默**
1. **子图 ≠ 成员集**:`CardGraph` = 根卡 + 它**依赖的祖先**。root 的下游卡、非祖先旁支卡不在图里,
   因此不在这块板上。契约里没有 card→workitem 反向指针,前端补不出来。
2. **两个读者、两个上限**:`execution_summary` 走 `adapters/workitems.py`(per-workitem,limit 5000);
   `board_graphs` 走 `adapters/kanban.py::graphs`(按 **sink 卡**枚举,node_limit 500、**最多 20 张图**)。
   同一个 `subgraph()`,不同参数与枚举 → 摘要计数与板上卡数**可以对不上**。故板头**不并排**放摘要计数。
3. **20 张图的上限不带任何标志**:前端分不出"这个 root 不成图"与"被上限截在外面"。
   所以缺图文案**不断言原因**,把两种可能都摆出来。
4. **sink ≠ WorkItem root**:归属只能按 WorkItem 的图算。按 `graphs` 全集算会让非 workitem 图里的卡
   **两边都不出现**(没人渲染 + 被当已归属排除)——那是"把有显示成没有"。
5. **图截断 ⇒ 归属判断不可靠**:被截掉的卡确实有主。此时"未归属"区必须软化成"归属未知"。
6. **Partner 结构性切不动**:`principal.ts` 对 partner 置 `root_card: null`,join key 被服务端销毁。
   此时**退回项目板**并说明原因,而不是给 N 个"没有 root Card"的灰盒子。

**后续动作**
- 若量级上来(WorkItem > 20 / 单图 > 500 节点),上面 2、3 会从"偶发对不上"变成"经常缺板";
  届时走"Brain 新增 workitem-scoped 投影"那条后路 —— 数据已经在算,只是被丢在
  `adapters/workitems.py::_aggregate` 的返回值之外。

## 追记(2026-08-03):镜头退为 legacy,主路改成**物理分区**

上面那道镜头的全部损耗,根因只有一个:**板是项目级的,而人要看的是活**。
创始人裁定「跨 WorkItem 依赖不需要」(活与活之间的传递走 Context / 长期文档,
不走 `task_links`)之后,这条约束消失了 —— 于是主路改成**一个 WorkItem 一块板**:
`compile()` 直接给 `board_ref = kanban://<wi_id>`,板在 `bind_root()` 首次
`connect()` 时自动 provision。

**为什么这不是"早该这么做"**:板是 `task_links` 的**依赖宇宙**(边在单块板的 SQLite 内,
表上没有 board 列,跨板依赖在结构上不可表达)。板≥最大依赖图,原设计因此是对的 ——
它只是在"依赖必须能跨活"这个前提下才对,而那个前提被裁掉了。

**这轮才知道、且改变了成本的四件事**(都不是设计问题,是既有实现的事实):
1. `runtime.board_ref` **本来就是 per-WorkItem 且 required**,只是被项目级映射表填成同一个值
   → 改的是赋值,**schema 一个字都不用动**;
2. **Hermes 没有任何删除/归档看板的原语** → 板只增不减。补偿是
   `workitem_boards.live_boards()`:只收 active 的活的板,四条投影扇出 +
   5 分钟 housekeeping cron + 用量账本全改吃它,**死板退出所有热路径**(磁盘上还在);
3. **没有跨板搬卡的原语** → 存量活的卡永远在项目板上,**混合模式永久**。
   故 `workitem/api.py` 的板等式松成集合成员(不松则存量记录全部冻死),
   座舱保留镜头作 legacy 路径,并在 UI 上把「子图近似」显式标出来 ——
   两条路长得一样,不标就等于把近似说成精确;
4. **手的取活面是按板的**(`recall_board(view="mine")` 只查一块板)——
   板一分,打工手直接拿不到活。这是本次最严重的功能性断点,已改为跨活板合并。

**代价照旧记在案**:板无界增长(欠上游一个回收原语,见 docs/TODO.md);
投影的板/图上限仍是静默截断;Brain 侧真板行为在开发机零验证,押在核心机 preflight
(`docs/handoff/2026-08-03-workitem-per-board/`)。

> 注:这是**决策档案**。0083 的四动作闭集、按需卡详情、run-id 守卫、Partner 裁剪等**未被本 ADR 触动**。
> 代码里凡涉及本次切分的注释一律指向 0087,**不得再引用 §6 作为依据** —— §6 论证的是反面。
