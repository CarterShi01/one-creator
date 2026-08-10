---
id: "0106"
title: "Project 补 `status` 退场轴,并把「闭集只收活的」定成三个公民共用的一条纪律"
status: accepted
date: 2026-08-10
deciders: [founder]
tags: [project, goal, declaration, lifecycle, closed-set, citizen-migration]
decision: "①【补轴】`Project` 加 `status: active | paused | archived`,**词汇原样复用 `Area`**(不造新词),缺省 `active`;修饰用 `transition_only` 而不是 `Area`/`Goal` 的 `founder_only` —— 因为 project 是本仓**唯一一个公网也能建**的声明公民(ADR 0071/0072),能建却不能收是不对称的。②【补两个动词】`project_archive`(active|paused → archived)与 `project_pause`/`project_resume`(active ⇄ paused),全部 `exposure=\"hidden\"` —— 按 ADR 0084 的『intake vs 变更』判据,结束一个项目是**变更**,座舱专属,不进 L3 阶段档。③【定纪律】**闭集只收活的**:`Project.refs()` 与 `Goal.keys()` 一律加 status 过滤,与既有的 `Area.keys(status=\"active\")` 对齐。④【archived 不可逆,paused 可逆】archived 是退场态不是删除(历史可查),**没有取消归档的回路**,与 `workitem_abandon` 同一条;paused 是「这阵子不做」,必须可逆,否则人会拿 archived 当暂停用,把一个不可逆的门当可逆的使。⑤【不删数据】归档的项目仍在 `project/core/`、仍可 `project://<slug>` 读到 —— 消失的只是它在**闭集**里的位置。"
why: "第一性:声明层的闭集是**给 agent 用的选项集**,而不是**给人看的档案**。两者今天被同一个函数回答,于是『这个项目还在不在』与『还该不该往里放新东西』被压成了同一个问题。机械证据是同一个域家族里同一件事**有三种状态**,而且这三种状态没有任何一处写下过理由:`Area` 有 status 轴、闭集**筛了**(`appliers.py` 的 `Area.keys(status=\"active\")`,`goal_upsert` 的 area 参数因此是活领域 enum);`Goal` 有 status 轴(`active/done/dropped`)、闭集**没筛**(`workitem_service.live_authorities()` 取 `Goal.keys()` 全量)—— 也就是说**今天可以把一件新 WorkItem 挂到一个已经 dropped 的目标上**,而那正是 goal 的 status 存在要防的;`Project` **连轴都没有** —— 五个项目里 `oc-e2e-demo` 是一次性 e2e 演示,它永远不会被做,也永远无法从任何列表里退场。第二,代价不是审美而是带宽:project 被 35 个文件当成活的枚举(`project_refs` / `projects_registry` / `project/core` 三类引用),每多一个死项目,`workitem_create` 的候选、`/work items` 的清单、座舱的项目选择器就多一行噪声;而 OC 的第一性是**在人与 agent 的边界上管理上下文**,一份必须每次跳过三行才读得到重点的清单,就是这道边界上的熵。第三,为什么 `transition_only` 而不是抄 `Area` 的 `founder_only`:`founder_only` 的前提是『只有创始人手改 YAML』,而 ADR 0071 已经把『建项目』给了公网意图链路、ADR 0072 又给了隧道直调 —— 建的入口有三个、收的入口一个都没有,那不是保守是残缺。`transition_only` 恰好表达『工具能设,但只能经特定 transition 设』(ADR 0103 的字段修饰,workitem 的 `status` 同款),它比 `founder_only` 严:`@write` 永远碰不到它。第四,为什么 archived 不可逆而 paused 可逆:`workitem_abandon` 的 docstring 已经写死『作废是退场态不是删除,历史仍可查,但没有取消归档的回路』——**一个可逆的终态不是终态**。但项目是长命容器不是工作单元,『这阵子不做这条线』是常态(`Area` 也正是因此才有 paused),没有 paused 的话人一定会拿 archived 当暂停用,于是那道不可逆的门被当成可逆的使 —— 那比没有门更危险。第五,为什么现在做而不是等:ADR 0103 把 manifest 变成**派生真相源**,`disclosure.l3.tools` 与闭集都从类反射;此刻补轴只是一次字段声明 + 两个 transition,而每晚一天,『闭集怎么取』这件事就在更多下游固化一次(35 处已经是既成事实)。第六,为什么不顺手把 `Goal.keys()` 也改成 `founder_only`→`transition_only`:那是 goal 的写模型问题,不属本裁决;本 ADR 只把**闭集过滤**这一条统一,goal 的 status 由谁写维持现状(创始人手改),留待 goal 自己那一轮。"
design_refs: ["project-declaration-layer", "citizen-object-model", "domain-resource-protocol"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0103", "0071"]
related_to: ["0084", "0104", "0062"]
---

# 0106. Project 的退场轴 —— 以及「闭集只收活的」

> **一句话(Y-statement)**:在「`project` 是七个公民里唯一没有退场态的那个,而它被 35 处
> 当成活的枚举」的背景下,面对「一个做完/放弃的项目永远无法从任何清单里退场」,
> 我们决定**补 `status: active|paused|archived` 轴 + 两个座舱专属的 transition,
> 并把「闭集只收活的」定成 Area/Goal/Project 共用的一条纪律**,
> 而不是**继续让"归档"靠人去记**,以此获得「清单里只剩该看的」,
> 代价是**两个新动词与一次闭集行为变化**,我们接受它因为
> **那两个动词不进手面,而闭集变化恰恰是这次要的**。

---

## 1. 触发:同一件事,三个公民三种状态

迁移到对象模型之后,三个类的 status 轴摆在一起才看得见这个不一致 ——
而**没有任何一处写下过为什么它们不同**:

| 公民 | 有 status 轴? | 闭集筛了吗 | 后果 |
|---|---|---|---|
| `Area` | ✅ `active/paused/archived` | ✅ `Area.keys(status="active")` | `goal_upsert` 的 area 参数是**活领域** enum |
| `Goal` | ✅ `active/done/dropped` | ❌ `Goal.keys()` 全量 | **今天能把新 WorkItem 挂到一个 `dropped` 的目标上** |
| `Project` | ❌ **没有** | ❌ `Project.refs()` 全量 | 一个做完的项目**永远无法退场** |

第二行是这次顺带发现的真缺陷:goal 的 status 存在就是为了表达「这条目标不追了」,
而 `live_authorities()` 把它整个忽略。**声明了却不生效的契约点比没有更坏** ——
这是本轮迁移里第四次撞见同一个形状(前三次:`key_field` 之外的硬闸、
`mode="create"` 从未实现、`command_exposure` 与实际注册脱节)。

## 2. 代价是带宽,不是整洁

project 被 **35 个文件**当成活的枚举。每多一个死项目:

- `workitem_create` 的 `project_ref` 候选多一行
- `/work items` 的清单多一行
- 座舱项目选择器多一行
- `board_refs_by_project` 多一条映射

`oc-e2e-demo` 是一次性 e2e 演示,它**永远不会被做**,也永远不会消失。

OC 的第一性是「在人与 agent 的边界上管理上下文」。一份必须每次跳过几行才读得到重点的
清单,就是这道边界上的熵 —— 而这里的熵有一个**一次性**的消除办法。

## 3. 为什么是 `transition_only` 而不是抄 Area 的 `founder_only`

`founder_only` 的前提是「只有创始人手改 YAML」。而 project 不满足这个前提:

    ADR 0071  公网意图链路能建 project
    ADR 0072  隧道直调 brain-mcp 也能建
    ADR 0103  `project_upsert` 是反射注册的 typed 写

**建的入口有三个,收的入口一个都没有。** 那不是保守,是残缺。

`transition_only` 恰好表达「工具能设,但只能经特定 transition 设」,而且它比
`founder_only` **更严**的地方在于:`@write` 永远碰不到它 —— `project_upsert`
无论怎么调都改不了 status,只有那两个 transition 能。

## 4. 为什么 archived 不可逆、paused 可逆

`workitem_abandon` 的 docstring 已经把前一半写死了:

> 作废是**退场态不是删除** —— 历史仍可查,但**没有取消归档的回路**。

**一个可逆的终态不是终态。**

但项目是**长命容器**不是工作单元。「这阵子不做这条线」是常态 ——
`Area` 正是因此才同时有 `paused` 与 `archived`。**没有 paused 的话,人一定会拿
archived 当暂停用**,于是那道不可逆的门被当成可逆的使,那比没有门更危险。

## 5. 归档 ≠ 删除

归档的项目**仍在 `project/core/`、仍能 `project://<slug>` 读到**。
消失的只是它在**闭集**里的位置 —— 也就是「还该不该往里放新东西」的那个答案。

这条区分是本 ADR 的核心:**闭集是给 agent 用的选项集,不是给人看的档案。**
两者今天被同一个函数回答,于是「还在不在」与「还该不该」被压成了同一个问题。

## 6. 不做什么

- **不删 `Goal` 的 status 写模型** —— 本裁决只统一**闭集过滤**这一条;
  goal 的 status 由谁写(创始人手改)维持现状,留待 goal 自己那一轮。
- **不给 project 加 `done`** —— 项目不是工作项,它没有"验收"这个动作;
  做完一个项目的正确表达是 archived。词汇复用 `Area` 而不是 `Goal`,理由在这。
- **回填五个存量声明**(每份加一行 `status: active`)。
  草拟本 ADR 时我写的是「缺省 `active`,存量不需要回填」——**那是错的**:
  让 `status` 可缺席意味着「没有 status」成为一个与 `active` 并存的合法状态,
  而那正是同一天我给 `goals: []` 判过的**说不清的中间态**。
  一个只在默认值里存在的规则,读的人看不见、写的人不知道。回填一次,让它显式。

## 7. 判据(任一不成立即应重开此裁决)

1. project 的建入口仍多于收入口(否则 `founder_only` 就够);
2. 闭集与档案仍是两个问题(否则合并回一个函数更简单);
3. 死项目的数量仍会增长(一次性演示项目、结束的 venture、放弃的 lab)。
