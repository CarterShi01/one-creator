---
id: "0105"
title: "Context 是一级公民,不是元规范:它填不满骨架第一段是因为声明数据放错了地方(在 domain.yaml,不在 core/)"
status: proposed
date: 2026-08-10
deciders: [founder]
tags: [context, citizen, declaration, manifest, citizen-migration, carriers]
decision: "裁定 `context` **是**一级公民,**不**降为 `domain/` 那样的非公民元规范模块;它今天填不满 ADR 0103 五段骨架第一段(`core/` = 人手写的声明数据)的原因不是**没有**声明数据,而是那些数据**放错了文件** —— 15 条 `carriers[]` · 3 条 `context_slots` · 6 个 `refs.schemes` · 2 个 `harvest_specials` 全部手写在 `context/domain.yaml` 里,而 `core/` 只剩一份 `carrier.schema.json` + README。**判据是对照 `architecture`,不是对照 `domain/`**:architecture 的词表(`node_kinds`/`edge_rels`/`axes`)住 `core/vocabulary.yaml` 与 `core/axes.yaml`、`domain.yaml` 里一条注册表都不放;context 扮演的是同一个角色(登记世界上有哪些**种**上下文载体)却把词表放进了 manifest。**同一个角色,相反的放法 —— 那是异常,不是本质差异。** 故落地方向是**把声明数据搬回 `core/`**(`context/core/carriers.yaml` 等),而不是把 context 降级。**这直接解锁两件事**:① ADR 0103 要求 `<citizen>/domain.yaml` 降为反射派生物,而 context 的声明数据正住在那个待派生的文件里 —— 不搬则 context **永远无法迁移**(生成器没有源可读);② 摸排 §1.3 的「context 更像 `domain/`」与由它推出的 B1(先拆 Memory)一并失去前提,Memory 归属退化为一个独立的小问题。"
why: "第一性:判断一个模块是不是一级公民,判据是**它有没有自己的 as-code 声明数据**(ADR 0101),不是**那些数据今天存在哪个文件**。摸排把后者当成了前者,于是从一处**放置错误**推出了一个**本质结论**。机械核查把这一步证伪:context 手写着 15 条 carrier(adr/design/research/product/runbook/reference/claude-md/oc-skills/global-memory/…)、3 条 context_slot、6 个 ref scheme、2 个 harvest token —— **总量比 `architecture` 整个 `core/` 还多**,只是住在 `domain.yaml` 里。说它「连第一段都填不满」在字面上为真,在实质上为假。第二,对照组选错了会得到相反的答案。`domain/` 之所以刻意不是公民,是因为它描述的是**公民自身**(什么算一个一级公民),它高一层;而 `context` 与 `architecture` 描述的都是**世界里的东西**(前者:有哪些种上下文载体;后者:系统里有哪些种节点与边),两者是**平级**的词表持有者。真正的分野是「元规范 vs 词表」,不是「有没有实例」—— 摸排用「没有实例」当判据会连 `architecture` 一起判成非公民(它同样零 mutation、同样只持词表),而 architecture 是公认的公民。第三,这件事有一个**硬到不能拖**的后果:ADR 0103 ⑧ 规定 `<citizen>/domain.yaml` 降为反射派生物。context 的声明数据恰恰住在那个将被生成器覆盖的文件里 —— 也就是说,**只要不搬,context 就永远迈不出迁移第一步**,而且任何一次「顺手把 manifest 降派生」都会**静默抹掉 15 条 carrier 声明**。这不是风格问题,是一颗定时炸弹。第四,把 context 降为元规范模块的代价被低估了:carrier lifecycle / ref 语法 / harvest 去向今天有 `context-manager`(`status: implemented`)、有 `ops/`(四个校验器)、有 `context://` 读面 —— 降级意味着这些要么无家可归,要么塞回 `domain/`,而 `domain/` 明确「没有声明源」。那会把刚拆干净的东西重新搅浑,正是 ADR 0099/0101 反复在拆的那类错误的第五次。第五,**先答这个问题再谈 Memory**:摸排的 B1(把 5 个 memory mutation 从 context 拆出)整个建立在「context 不该拥有正文」之上,而那句话的出处 `domain-resource-protocol.md` §4.6 已被证明是 ADR 0101 漏改的残留(见 ADR 0104 同款判据与 `4b582950`)。前提没了,B1 从「必须先做的前置拆解」退化为「context 迁移时顺带决定 memory-body-write-surface 归谁」的一个小问题。"
design_refs: ["domain-resource-protocol", "citizen-object-model", "declaration-modules"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0103", "0101", "0100"]
related_to: ["0104", "0099", "0086"]
---

# 0105. Context 是公民 —— 它的声明数据放错了地方

> **一句话(Y-statement)**:在「`context/core/` 里零声明数据,七个公民里唯一填不满
> ADR 0103 五段骨架第一段,于是被怀疑该像 `domain/` 一样降为非公民元规范模块」
> 这个 context 下,面对「context 到底是不是一级公民」这个问题,
> 我们决定**认定它是公民,并把它手写在 `domain.yaml` 里的声明数据搬回 `core/`**,
> 放弃「把 context 降级为元规范模块」这条路,
> 以达成**判据回到「有没有 as-code 声明数据」而不是「数据放在哪个文件」·
> 解除 context 迁移的死锁 · 拆掉一颗会静默抹掉 15 条 carrier 声明的定时炸弹**,
> 接受**要做一次纯搬运的重构(声明数据 `domain.yaml` → `core/`),且它必须在
> context 降派生之前完成**。

> ⚠️ **本 ADR 推翻我自己在 `002-lane-b-report.md` §3.3 的倾向。** 那里我倾向「context 更像
> `domain/`」并建议先答降级问题。机械核查之后结论相反 —— 记在这里而不是悄悄改口:
> **当时我把「`core/` 是空的」直接读成了「没有声明数据」,没去查那些数据是不是在别处。**

## 为什么 / 取舍

### 一、摸排的那一步是从「放错地方」推出了「本质不同」

摸排 §1.3 的原话:

> `context/core/` 里没有一行声明数据。而 ADR 0103 的五段骨架第一段就是
> 「`core/` = 人手写的声明数据」。**context 连第一段都填不满。**

**字面为真,实质为假。** 机械数一遍 context 手写的声明数据:

| 在哪 | 是什么 | 条数 |
|---|---|---|
| `context/domain.yaml` `carriers[]` | 载体登记(adr · design · research · product · runbook · reference · claude-md · oc-skills · global-memory · global-notes · project-memory · runlog · user-profile · 两条 session) | **15** |
| `context/domain.yaml` `context_slots[]` | 常驻预算槽(catalog · resident · recall) | **3** |
| `context/domain.yaml` `refs.schemes` | ref scheme 闭集 | **6** |
| `context/domain.yaml` `harvest_specials[]` | 收割去向特例(todo · none) | **2** |
| `context/core/` | `carrier.schema.json` + README | **0 条数据** |

**总量比 `architecture` 整个 `core/` 还多。** 它不是没有声明数据,是数据住在了 manifest 里。

### 二、对照组选错了 —— context 的同类是 `architecture`,不是 `domain/`

这是本 ADR 的枢纽。两个模块摆在一起看:

| | `architecture` | `context` |
|---|---|---|
| 它登记什么 | 系统里有哪些**种**节点 / 边 / 轴 | 世界上有哪些**种**上下文载体 / ref / 收割去向 |
| 词表住哪 | `core/vocabulary.yaml` · `core/axes.yaml` | **`domain.yaml` 里** ⚠️ |
| `domain.yaml` 里有注册表吗 | **没有**(只有 truth/ops/manager/disclosure) | **有**(15+3+6+2) ⚠️ |
| mutations | 0 | 5(且全是 memory 正文,见 §五) |
| 是公民吗 | ✅ 公认是 | ❓ 本 ADR 要答的 |

**同一个角色,相反的放法。** 一个模块与它的同类只差「词表放在哪个文件」时,
结论应当是「放错了」,不是「它本质不同」。

而 `domain/` 高一层:**它描述的是公民自身**(什么算一个一级公民),
所以它没有 as-code 声明源、`core/` 是借来的名字(ADR 0103 ②)。
`context` 与 `architecture` 描述的都是**世界里的东西**。这才是分野。

> **反证**:摸排用「没有实例」当降级判据。可 `architecture` 同样没有实例、同样零 mutation、
> 同样只持词表 —— 那条判据会把 architecture 一起判成非公民。
> **一条会误伤公认公民的判据,不能用来给 context 定性。**

### 三、硬到不能拖的后果:声明数据住在一个即将被生成器覆盖的文件里

ADR 0103 ⑧:`<citizen>/domain.yaml` 由 `gen-citizen-manifest.py` **反射生成**。

context 的 15 条 carrier + 3 条 slot + 6 个 scheme **正住在那个文件里**。于是:

1. **context 迁不动** —— 生成器要从类反射出 manifest,可这些数据在类里没有源。
2. **更危险的是顺手迁**:哪天有人对 context 跑一次「manifest 降派生」,
   生成器会按它知道的字段重写整个文件 —— **15 条 carrier 声明静默消失**,
   而它们是 `carriers[]` 的唯一真相源(旧 `context-registry.yaml` 已随 M6 删除)。

`goal` 迁移当天已经演示过同型事故的味道:manifest 从手写降派生的第一天,
就发现它此前**在撒谎**(`validate_after` 只登记一道闸、实际跑两道)。
那次是「少写了一条」,这次会是「多抹掉十五条」。

> **这一条独立于「是不是公民」的结论成立。** 就算最终真把 context 降级,
> 声明数据也必须先搬出 `domain.yaml` —— 所以 §六的落地第 1 步**没有争议**,可以先做。

### 四、按 ADR 0101 的三条判据重跑一遍(修正摸排 §0 的那一格)

| 判据 | context 今天 | 搬完之后 |
|---|---|---|
| as-code 声明源 `core/` | ⚠️ 数据在 `domain.yaml`(**有,但放错**) | ✅ `core/carriers.yaml` 等 |
| 自己的 manager | ✅ `context-manager`,`status: implemented` | ✅ |
| 自己的 `*-ops/` | ✅ `context/ops/`(四个校验器) | ✅ |

**三条本来就都满足**,第一条的「不满足」是文件位置造成的假象。

### 五、B1(先拆 Memory)随之退化成一个小问题

摸排的 B1 建立在「context 不该拥有 memory 正文」上,出处是
`domain-resource-protocol.md` §4.6 的 `does_not_own: [memory bodies]`。
**那句话已被证明是 ADR 0101 漏改的残留**(`f1543fed` 同一个提交做了迁入、改了设计文档、
却没碰 §4.6;考据与更正见 `4b582950`)。

前提没了,B1 就不再是「必须先做的前置拆解」,而是 context 迁移时顺带回答的一格:
`memory-body-write-surface` 留在 context,还是随 5 条 mutation 的实现一起归到
`brain-mcp/domains/memory/` 这个运行期域。**那一格不该阻塞任何人。**

> 顺带记一条 §4.6 修正时发现的:carrier 的 `truth_owner` 被 schema 锁死为
> 「== 所在 `domain.yaml` 的 `truth.owner`,或字面 `federated`」——
> 所以这套词汇**根本表达不了**「归某个非公民的运行期域」。
> 若要把 memory 正文的归属如实记下来,得先给 `truth_owner` 开第三种值。

## 明确不做

| 不做 | 为什么 / 什么时候 |
|---|---|
| 把 context 降为非公民元规范模块 | 本 ADR 的裁决本身 |
| 本轮迁移 context | 摸排 §5.1 已定它不在本轮;搬声明数据是**前置重构**,不是迁移 |
| 重开 `memory/` 顶层 | ADR 0101 的判据没变:正文根在仓外、由环境变量定位,`core/` 按构造填不满 |
| 给 `truth_owner` 开第三种值 | 只有在决定「memory 正文归运行期域」时才需要,单独裁 |
| 动 `carrier.schema.json` 的字段闭集 | ADR 0100 的活,与本 ADR 正交 |

## 落地(建议;lane-a 终审后再动手)

**第 1 步没有争议,可与终审并行**(理由见 §三末):

1. **把声明数据搬回 `core/`** —— 纯搬运,零语义变化:
   `carriers[]` → `context/core/carriers.yaml` · `context_slots[]` → `core/context-slots.yaml` ·
   `refs.schemes` 与 `harvest_specials[]` → `core/vocabulary.yaml`(照 `architecture` 的放法)。
   `truth.paths` 随之指向它们。**必须有一道字节级对等证明**:搬完后
   `.gen` 的 context 切片与 `context://index` 的输出零漂移。
2. 之后 context 才具备走 ADR 0103 八步的前提(与 `architecture` 同档:0 写口的那条捷径不适用,
   它有 5 个 mutation)。
3. `memory-body-write-surface` 的归属在第 2 步里回答,不单独开一轮。

## 重开此裁决的判据

若**任一**成立,应回头重新考虑降级:

1. `carriers[]` 被证明不是 context 的声明数据,而是各域各自的(那它就该分散回各域,
   context 只剩 schema —— 那时它确实更像 `domain/`);
2. `context-manager` 被撤(没有 manager 的模块不满足判据②);
3. `architecture` 自己被降为非公民 —— 那说明「词表持有者算不算公民」这条底层判据变了,
   context 应当跟随同一个答案。
