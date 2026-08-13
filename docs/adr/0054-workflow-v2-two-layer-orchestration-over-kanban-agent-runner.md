---
id: "0054"
title: "workflow v2 二层架构:业务编排层(v2 图)骑执行层(kanban)+ agent runner 委派,不造第二异步引擎"
status: superseded
date: 2026-07-01
decision: "v2 workflow = 上层业务编排 spec(LangGraph 式,与同步/异步无关);kanban = 下层执行/分解运行时。补一个 agent runner:把 v2 节点派成一张 kanban 卡、挂起图、卡子树完成再恢复——委派原生 kanban 跑异步,绝不自造第二个 DAG 引擎。v2 ⊇ v1。"
why: "现 v2 只建了'同步半边'(llm/tool/code 进程内 runner),故'不见卡'——这违背'v2 当统一标准'的初衷。抽象本身与同步/异步无关(挂起/恢复机制 human_approval 已在用);缺的只是一个委派 kanban 的派卡 runner。"
design_refs: []
deciders: [founder, architect]
consulted: [dev]
informed: [pm, qa]
tags: [architecture, workflow, orchestration, kanban, langgraph, glue-only, single-writer]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-07-01 idea-factory top-3 → cto 拆卡:审查 v1/v2 冗余疑虑,定 v2 二层架构"
trigger: "founder 质疑 v2'不见卡'违背初衷、担心 v1/v2 两套并行冗余,要求逐行审查 v2 设计再判"
supersedes: null
superseded_by: "0116"
depends_on: ["0009", "0019"]
related_to: ["0008"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0116](0116-workflow-retired-into-team-skill-sedimentation.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0054. workflow v2 二层架构:业务编排层骑 kanban 执行层 + agent runner 委派

> **一句话(Y-statement)**:在 v2 workflow 已落地但"不见卡"、创始人疑其与 v1 冗余的背景下,面对
> "v2 抽象到底是不是同步专用、能不能吞并 v1"这一问,我们决定 **把 v2 定位为上层业务编排 spec、
> kanban 为下层执行/分解运行时,并补一个把节点派成卡、委派 kanban 跑异步的 `agent` runner**,
> 放弃"v2 只做同步数据图"与"v2 自建第二个异步引擎"两条路,以达成 **一套 LangGraph 式统一标准、
> v2 ⊇ v1、单写者不破**,接受 **恢复钩子接缝需实现、并行异步扇出留后续增量** 两处代价。

## 为什么 / 取舍

### 背景与误判纠正

v2(`workflow_v2.py`,ADR 0019 之后于 2026-06-24 `6e15832` 落地)带来 LangGraph 式 state-graph 抽象
(state+reducer / nodes[llm·tool·code·human_approval] / edges / conditional_edges / forks / checkpoint),
但**现有 5 个 workflow 全是 v1(`tasks:`),v2 零生产用户**。本会话要拿"idea-factory top-3 → cto 拆卡"
当 v2 第一个真用户时,暴露一个现象:**v2 的 `llm` 节点是无工具的纯文本调用,建不出真看板卡**——于是
"调 cto 去拆"在 v2 里只能产出一段文字,不落卡。CC 一度据此判定"v2=同步专用、本质不同于 v1"。

**逐行审查 `run_graph` 后纠正此判断(本 ADR 的事实基础):**

- **抽象与同步/异步无关。** `nodes/edges/state/reducer/conditional/fork/checkpoint` 只描述"DAG + 数据流",
  spec 里没有任何一处规定同步执行。
- **挂起→落盘→将来恢复的机制 v2 已具备、且在用。** `human_approval` 节点走
  `_save_checkpoint(...) + raise HumanApprovalPending`,`--resume` 从 `__next__` 续跑
  (`workflow_v2.py:281-283 / 256-257`)——这就是异步的本质(跨时间暂停再恢复)。
- **runner 可插拔**(`runners[kind](node, state)`);`default_runners()` 只发了 **llm/tool/code 三个进程内
  runner**,**没有**把节点派成 kanban 卡、卡完成再恢复图的 runner。

**净结论:v2"不见卡"不是抽象内在属性,而是少了一个 runner。当前 v2 = 统一 spec 的"同步半边",半成品——
非设计错、非与 v1 冗余。**

### 创始人的二层模型(本 ADR 采纳的架构)

> v2 workflow 与 kanban DAG 是**两个海拔**,不是两个干同一件事的引擎:
> - **v2 = 业务编排层**:声明"大流程有哪几步"(粗粒度、稳定、可复用、人写)。
> - **kanban = 执行运行层**:一个 v2 节点落成一张卡后,承接它的角色(如 cto)在**运行时**基于团队
>   resource/profile 把它**动态展开成一个子 DAG**、派给具体角色(细粒度、动态、dispatcher 驱动)。
>
> 一个 v2 节点 →(在下层)膨胀成一整棵 kanban 子树;v2 对那棵子树**刻意无知**——正是抽象边界该有的样子。

这与 ADR 0019 的"卡 = 宏观/微观隔膜"同构,并把它从"一只手内 subagent"推广到"v2 节点 ↔ kanban 子树"。

### 考虑过的选项

| 选项 | 做法 | 契合单写者/Hermes-中心 | 是否统一标准 | 冗余风险 | 判 |
|---|---|---|---|---|---|
| **O1 v2 只做同步 + code-node 建卡 hack** | 保持 v2 同步;用一个 code 节点直接 `create_task` 建卡 | ◑ 卡还是落 kanban | ✗ 回避了"v2 能否建卡"的核心问题 | 低 | 权宜,不测真章 |
| **O2 v2 补 `agent` runner,委派 kanban(选)** | 加一个 runner:节点→卡(复用 `kb.create_task`),挂起图,卡子树完成→恢复 | ✓ 卡经大脑写 board,kanban 仍唯一异步运行时 | ✓ 一套 LangGraph 式 spec,v2 ⊇ v1 | 无(委派非重造) | **选** |
| **O3 v2 自建异步引擎** | v2 自己做 dispatch/heartbeat/completion 持久驱动 | ✗ 第二个任务状态权威 | ✓ 但重造 | **高(两套 DAG 运行时=真冗余)** | 否 |
| **O4 弃 v2,只留 v1** | 删 state-graph,保留 workflow-as-tool | ✓ | ✗ 丢工业对齐/条件/fork/确定性节点 | 无 | 否(丢掉 v2 真价值的一半) |

**判 O2 ≫ O1 > O4 > O3**:O2 唯一同时满足"统一标准 + 单写者 + 无冗余"。

## 决定(Decision)

**① 定位(二层契约):**
- **v2 = 上层业务编排 spec**(与同步/异步无关的 DAG 描述;工业对齐 LangGraph 概念)。
- **kanban = 下层执行/分解运行时**(原生已是异步卡-DAG 执行器:父子卡、ready 派发、完成推进)。
- **节点 runner 决定该节点怎么跑**:确定性节点(tool/code/轻 llm)进程内同步跑;**agent 节点委派 kanban 异步跑**。

**② 补 `agent` runner(v2↔kanban 接缝),三条接口钉死:**
- **下行**:agent 节点派卡时,把 `渲染后的 prompt + 相关 state`(如 3 个 idea)灌进卡(`kb.create_task(assignee=node.role, body=…, skills=…, idempotency_key=…)`,复用 v1 instantiate 的同一原语)。
- **完成语义**:**v2 节点"完成" ⟺ 那张根卡的整棵子树完成**。原生 kanban 父/子卡完成语义已提供(父卡不到子卡全完不算完)——恢复钩子挂根卡完成即天然等齐子树。
- **上行**:根卡完成时,把它的 handoff/complete summary **回灌进 v2 state**(原生 `complete_task` summary 现成),供下游节点用。
- **挂起/恢复**:agent 节点派卡后像 human_approval 一样落 checkpoint 并挂起;**恢复由原生 kanban 的卡完成事件触发 `run --resume`**。correlation 用已有的 `workflow_template_id` / `current_step_key` 两列(v1 已在写)。

**③ 硬约束(单写者 / 无第二引擎):**
> **agent runner 只能委派原生 kanban 跑异步,绝不自造 dispatch/heartbeat/completion。** kanban 仍是任务状态唯一写者与唯一异步运行时;v2 只"递卡 + 据完成事件推进图"。违此即 O3 的两套 DAG 运行时=真冗余。

**④ 海拔纪律(冗余唯一会溜回来的地方):**
> v2 节点 = 稳定、跨角色的**业务步骤**(或确定性数据步骤);kanban 展开 = 某一步的**动态、按资源的细分**。
> 别让 v2 节点下沉到"具体实现卡"粒度。判据:**v2 答"业务有哪几个阶段",kanban 答"每阶段拿什么团队怎么干"。**

**⑤ 结论:v2 ⊇ v1。** v1 = "所有节点都是 agent runner 的 v2 图"。二者不再是两套并行系统,而是同一 spec 的两种 runner 选择;v1 作为特例长期共存,shape 检测(`tasks:`→v1 / `nodes:`→v2)不变、v1 零回归。

## 后果

**好的:**
- 一套工业对齐(LangGraph 概念)的统一编排标准;v2 吞并 v1 于抽象层,消解"两套并行冗余"疑虑——靠**海拔区分**而非重复。
- agent 节点**委派**原生 kanban(它本就是异步卡-DAG 执行器),不重造异步引擎;单写者/Hermes-中心不破。
- 一个 v2 图可**混合**确定性节点(tool/code,进程内、不烧 token、不落卡)与 agent 节点(派卡、异步、可再分解)——这是 v1(全是卡)和"纯同步 v2"(不建卡)都表达不了的,正是 idea-factory top-3→cto 拆卡这类"确定性拉取 + agent 判断"流的正解。

**坏的 / 代价:**
- **恢复钩子是真接缝,需实现**:卡完成事件 → 定位所属 v2 run 的当前步 → `run --resume`。原料齐(完成事件 + 两列 correlation + checkpoint),但要接线。
- **并行异步扇出留后续**:现 `run_graph` 挂起/恢复是单个 `__next__`(线性)。一个 v2 图里并行派多张 agent 卡(fork)需把恢复态从"一个下一步"升级成"一组在飞节点"——**后续增量**,线性场景(如本期 fetch→decompose)不需要。
- **海拔漂移风险**:若 v2 节点粒度下沉到实现卡,会和 kanban 分解重叠——靠④的纪律 + review 守。

**后续动作:**
- 实现最小 `agent` runner(线性)+ 卡完成→`run --resume` 恢复钩子;拿 idea-factory top-3→cto 拆卡当第一个真用户跑通(= 对 v2 能否吞并 v1 的实测)。
- 跑通后复盘 v2 是否"挣到存在":顺=保留并推广;绕/无价值=有据收缩(甚至只留 workflow-as-tool 那半)。
- 并行异步扇出(fork 的 agent 节点)作为独立增量,需要时再做。

## 实现状态(2026-07-01)

- ✅ **agent runner**(`workflow_v2.py`):节点→`kb.create_task`(role→assignee、prompt→body、gate:human→park blocked);验 role/prompt。
- ✅ **挂起/恢复核心(L1)**:非终端 agent 派卡后抛 `CardPending`(checkpoint 记 `__cards__[node]=card_id`);`run_graph(card_results={node: summary})` resume 时把 summary 灌入 writes、推进下游。selftest 35/35 跨所有 PYTHONHASHSEED。
- ✅ **自动触发(L3)**:`workflow.py try-resume <yaml> --checkpoint <cp>` —— 读挂起点,卡(及子树)`status==done` → `latest_summary` 取摘要 → resume;未完成打印 pending(幂等,watcher/cron 反复调=自动推进,不改 vendor kanban)。`run`/`try-resume` 均优雅处理 CardPending。
- ✅ **端到端活验**:非终端 agent 图 run→挂起(卡 blocked)→完成卡→try-resume→summary 灌入下游 code 节点跑完、checkpoint 自动删。**多步 agent DAG 成立**。
- ✅ 顺带修 2 个 v2 预存 bug:fork worker_node 误入 entries + set 序非确定性(PYTHONHASHSEED flaky);brain-mcp 重构后 `import hermes_native` 断裂(v1 建卡也一起断,补 `import _paths`)。
- 🔲 **仍未做(留后续增量)**:并行异步扇出(`fork` 的 agent worker + 等齐,需从"单 `__next__`"升级成"一组在飞节点"的 resume 态);L3 watcher/cron 的常驻编排(现为手动/可脚本调 try-resume)。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/` 与代码;v2 执行器真相源 = `workflows/scripts/workflow_v2.py` + `workflows/SCHEMA.md`。本文过期会被加历史 banner。

## Links
- 前身:ADR 0019(v1 声明式工作流定义层;"卡=宏观/微观隔膜")· ADR 0009(Hermes 唯一编排者、board 单写者)· ADR 0008(内外双环、控制面单写者)
- 代码真相源:`workflows/scripts/workflow_v2.py`(`run_graph` / `default_runners` / `HumanApprovalPending`)· `workflows/scripts/workflow.py`(v1 `instantiate` / `kb.create_task` 原语,agent runner 复用它)· `workflows/SCHEMA.md`
- 相关记忆:`workflow-v2-and-as-tool` · `workflow-definition-layer-landed` · `architecture-hermes-centric-pivot`
