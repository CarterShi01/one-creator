---
id: "0101"
title: "Context 收成一级公民:总-分-分的 component 分解;一级公民收窄到 6 个;domain 元规范独立,capability/disclosure/memory/execution 四个顶层删除"
status: accepted
date: 2026-08-08
deciders: [founder]
tags: [context, component, decomposition, disclosure, domain-protocol, boundary, simplification]
decision: "把 `context/` 从『一个装了四类不相干东西的目录』收成**一个一级公民 + 总-分-分**,并把三处不属于它的东西搬出去。①【它管什么】context 管的是**工作过程中产生的、无界积累、可定期精简的东西** —— 这就是 0100 那句定义的前半,不多不少。②【总-分-分】总持协议与读门(`api.py` · `core/carrier.schema.json` · `ops/{derive_tier,validate_carriers}.py` · `materialize/compile/carriers.py`);分是 **component**,每个 component = **一类上下文的协议与工具**:`documents/`(六文种)· `workitem/`(单期 spec/plan/report)· `memory/`(中心化记忆,只有协议)· `session/`(会话,federated)· `resident/`(手侧常驻,只有声明)。每个分沿用既有四段骨架 `core/ + materialize/ + ops/`,**不发明第七种目录形态**。③【新增 `component` 字段】它同时是 `schema`/`template` 的解析基准(`context/<component>/core/` 与 `context/<component>/materialize/`)—— 总-分-分之后每个分自持它那类上下文的 schema 与模板,不再挤在一个 `context/core/` 里。④【component ≠ domain】声明源仍住**拥有真相的那个 domain** 的 `domain.yaml`(0099 不变);component 只是**协议与工具**的组织单位,不持有任何声明。二者刻意不对齐:`context` 一个 domain 拆成 `resident` + `documents` 两个 component,而 `memory` component 横跨 `memory` 域与 `federated` 两个 truth_owner。⑤【`exposure` 语义归 disclosure-plane】「它怎么到 LLM 手里」与「它怎么积累」是两根正交轴;disclosure-plane 早在其开篇三问表里就认领了『上下文该列什么(进不进 context)』,context 不得再造第二份。字段仍**声明在 `carriers[]` 里**,因为它跟着被描述的对象走(同 `medium` 描述存储、语义归 storage-plane)—— 为了归属把一条声明拆到两个文件才是双轨。⑥【搬出 Domain Manifest 协议】`validate_domains.py`(682)+ `gen-domain-capabilities.py`(191)+ `domain-manifest.schema.json` → 新建顶层 **`domain/`**。判据:Domain Manifest 是**一级资源管理协议**(truth 在哪 · 能怎么改 · 谁管),与 context 正交;证据是 8 个 domain 里只有 4 个有 `carriers[]`,且 `carriers` 在该 schema 里本就是**选填**。⑦【搬出披露面工具】`gen-disclosure-plane.py`(105)+ `slot_cost.py`(224)→ 新建顶层 **`disclosure/`**。⑧【重画 0080 的一半】0080 定的『records 文种规则归 doc-standard、承载归 context』这条线**改画**:六文种作为**上下文**(怎么积累、精简、上浮、frontmatter 契约、索引)归 `context/documents/`;`idp-standards-layer`(canon `doc-standard`)保留『**标准件怎么分发进项目**』(装 vs 跑 · paved-road · `install-context.sh` · 分发模型)。⑨【`carrier` 不改名】拟改 `source` 被否:`context/reference/sources.yaml`(0052/0061 立的外部学习源注册表)已占该词,改名会在同一模块内自造同名不同义。⑩【一级公民收窄到 6 个】判据收紧为**三条都要**:有 as-code 声明源(`core/`)+ 自己的 manager + 自己的 `*-ops/`。据此删掉四个顶层:**`capability/`** —— 只有 `core/`+`api.py`、无 `domain.yaml`/`*-ops/`、manager 就是 `team-builder`,三条只占一条;122 条装备并回 `team/core/catalog.yaml`,因为⑥治理面已判定「一级公民资源管理就是 team 的 meta role」,team 管全系统装备不是越权而是职责(这**推翻 0099 的搬出理由**)。**`disclosure/`** —— 它编的 `.gen/disclosure-plane.v1.json` **零生产消费者**,只有自己的编译器与自己的 selftest 读它,而渐进披露真正在用的是 `.gen/domain-capabilities.v1.json`(`kernel/disclosure_catalog.py` 读的就是它);删编译器与派生物,断言原样搬到 `disclosure_catalog` 的同名读法上(它们本来就算同一件事,那正是重复的证据);`slot_cost.py` 归 `team/team-ops/`。**`memory/` 与 `execution/`** —— 各只有一份 `domain.yaml`,没有 `core/` 也没有 `*-ops/`,是 M2(commit `22e20e2a`)为了给 carrier 一个落点才建的(原话:「不建这两份……一写就红」);它们的 truth 在别处(中心 Memory 文件树 / Hermes kanban),运行期实现在 `brain-mcp/domains/{memory,execution}/` —— 那是③控制面不是①声明面。⑪【迁移落点】memory 的 5 条 carrier + 5 个 mutation + 3 条 `ops.validate` + `$OC_MEMORY_ROOT` 等 truth.paths → `context/`(正文的写口与落盘处归②上下文面);execution 的 2 条 carrier + 3 个 `context_slots` → `context/`;`board://` 及其 provider/binding → `workitem/`(板是 WorkItem 的执行绑定 `runtime.board_ref`)。`truth_owner` 按「谁真的拥有那些字节」重标:`global-memory`(MEMORY.md,上游原生 ADR 0021 红线)→ `federated`,其余三条 OC 自己写的 → `context`。"
why: "第一性:`context/` 4404 行里有 **978 行(22%)根本不是 context** —— `validate_domains.py` 头注自己写着『`domain.yaml` 是**一级资源协议**事实源』。它们落在那里的原因是纯历史的:`domain-manifest.schema.json` 恰好曾放在 `context/core/`,写校验器时就近放了。按『改一件事动一个目录』,改 Domain Manifest 协议不该动 context。第二,`exposure` 是**我们自己刚造出来的第二份真相** —— disclosure-plane 开篇那张三问表白纸黑字写着第三行『上下文该列什么(进不进 context)→ 本章』,而 2026-08-08 早些时候把 `exposure` 建进 context 时没有回头看那张表。这与 memory 双轨(0100 M6 #4)、三套 ref 语法权威(0085 ⑤)是同一形状:**同一根轴两个拥有者**。第三,component 与 domain 刻意不对齐,是因为强行对齐会立刻错两处:`context` 这一个 domain 要拆成两个 component(`claude-md` 是『每轮自动注入』、`design` 是『靠说明去读』,机制完全不同),而 `memory` component 横跨两个 truth_owner(4 条 memory 域 + `USER.md` federated)。把它们绑死就是 0100 犯过的那个错的重演 —— 那次是把『窗口』(C0)当成了『一层内容』。第四,0080 的边界必须重画而不是绕开:六文种是**标准的上下文工程** —— 它们是工作过程中产生的、持续累积的(`adr` append、`design` in-place compact)、且被喂进每一次推理。把它们排除在 context 之外,context 就只剩会话与 WorkItem 两格,而『上下文管理』这个使命句的主体部分会没有归属。重画后的线更干净:前者管『这份文档作为上下文怎么活』,后者管『这套标准怎么进到一个新项目里』—— 两件真的不同的事。第五,`carrier` 不改名是**同一把尺量自己**:改名的全部理由是可读性,而 `sources` 会与 0052/0061 的外部学习源注册表在同一模块内撞名,那是本仓反复点名的『同名不同义』(`audience` vs `visibility`);为了消除 jargon 而制造歧义是净负。用户最初的不满从来不是这个词,是索引树/subject 当轴/entries 兼容视图那些概念,而它们已在同批清理中全部删除。"
design_refs: ["context-layers", "disclosure-plane", "domain-resource-protocol", "idp-standards-layer", "declaration-modules"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0100", "0099", "0080", "0086", "0061", "0057"]
related_to: ["0052", "0085", "0091", "0098"]
---

# 0101. Context 收成一级公民:总-分-分的 component 分解

> **一句话(Y-statement)**:在「`context/` 装着六文种工具、WorkItem 物化器、Domain Manifest 校验器、
> 披露面编译器四类不相干的东西,而『context 到底管什么』说不清」的 context 下,面对「怎么让这个模块
> 简单到能一眼看懂」这个问题,我们决定**把它收成一个一级公民 + 总-分-分的 component 分解,
> 并把 1202 行不属于它的实现搬进新的 `domain/` 与 `disclosure/`**,放弃「继续在 `context-ops/` 里
> 平铺」与「把 memory 运行期实现也搬进来」两条路,以达成**一个模块一件事、每个 component 一类上下文**,
> 接受**要重画 0080 的一半边界、且新增两个顶层目录**。

## 为什么 / 取舍

### 一、22% 的代码不是 context

摸排 `context/` 的 4404 行,发现三个文件与 context 无关:

| 文件 | 行 | 它其实是谁的 |
|---|---|---|
| `validate_domains.py` | 682 | Domain Manifest 协议的校验门 |
| `gen-domain-capabilities.py` | 191 | 全局能力目录编译器 |
| `gen-disclosure-plane.py` | 105 | 披露面编译器 |
| `slot_cost.py` | 224 | 常驻成本 = 「怎么到 LLM 手里」 |

前两个的 canon 是 `domain-resource-protocol`,后两个是 `disclosure-plane`。

**判据不是"感觉不搭",是可验证的**:`carriers` 在 domain-manifest schema 里是**选填**,
且 8 个 domain 里只有 4 个有它(`goal`/`infra`/`project`/`team` 一条都没有)。
一个与 context 强相关的容器不会有一半是空的。

### 二、`exposure` 是我们自己刚造的第二份真相

`disclosure-plane.md` 开篇那张表:

| 问题 | 谁负责 |
|---|---|
| 权限(能不能调) | 认证一道门(0091) |
| 数据隔离(能碰谁的行) | `scope.py` |
| **上下文该列什么(进不进 context)** | **本章** |

`exposure` 回答的正是第三行。同一天早些时候把它建进 context 时,没有回头看这张表。

**修法不是把字段搬走,是把语义归属写清。** 字段留在 `carriers[]` 里,因为它
**跟着被描述的对象走** —— 同 `medium`(描述存储、语义归 storage-plane)。
为了归属把一条声明拆到两个文件,才是真的双轨。

### 三、component 与 domain 刻意不对齐

强行对齐会立刻错两处:

```
domain(资源管理,8 个)        component(上下文,5 个)
context   8 条 ──┬──▶ resident   (claude-md · oc-skills)      每轮自动注入
                 └──▶ documents  (六文种)                      靠说明去读
memory    5 条 ──┬──▶ memory
(federated) ─────┘                                            横跨两个 truth_owner
goal/infra/project/team  0 条 ──▶ (不是 context)
```

一对多(`context` 拆两个)与跨域(`memory` component 含 federated 的 `USER.md`)同时存在。
把它们绑死,就是 0100 犯过的那个错的重演 —— 那次是把**窗口**(C0)当成了**一层内容**。

**所以:声明源住 domain(0099 不变),component 只组织协议与工具。**

### 四、重画 0080 的一半

0080 定的线:`idp-standards-layer` 管「records 承载内部的文种规则」,`context-plane` 管「承载」,
且**「两章都不得声称拥有对方那一半」**。

本 ADR 改画这条线:

| | 管什么 |
|---|---|
| `context/documents/` | 六文种作为**上下文**:怎么积累、精简、上浮、frontmatter 契约、索引 |
| `idp-standards-layer`(canon `doc-standard`) | **标准件怎么分发进项目**:装 vs 跑 · paved-road · `install-context.sh` · 分发模型 |

理由:六文种是**标准的上下文工程**。它们是工作过程中产生的、持续累积的
(`adr` append-only、`design` in-place compact)、且被喂进每一次推理。
排除它们,context 只剩会话与 WorkItem 两格,而「上下文管理」这个使命句的主体部分会没有归属。

新线更干净:前者是「这份文档作为上下文怎么活」,后者是「这套标准怎么进到一个新项目里」。

### 五、`carrier` 不改名(否决一条自己的提案)

拟改 `source`,被自己的尺子判掉:`context/reference/sources.yaml`(ADR 0052/0061 立的
**外部学习源注册表**,与 `team/reference/sources.yaml` 对称)已占该词。改名会让 `context/`
同时有两个 "source":一个是「从哪些开源项目挖文档标准」,一个是「系统里有哪些上下文对象」。

**改名的全部理由是可读性,而这个改法会降低可读性** —— 同 `audience` vs `visibility`
那类同名不同义,本仓反复点名过。

## 明确不做

- **不把 `brain-mcp/domains/memory/` 的 1339 行搬进 `context/`**。那是**运行期**(归属闸、
  引擎 port、MCP 工具面),而 `context/` 按 `declaration-modules.md` 的铁律是**声明期** ——
  「运行时→brain-mcp」是那条铁律的原话。搬进来会让 `context/` 第一次持有运行期代码,
  破坏它与 `team`/`goal`/`infra` 的同构。`memory/` component 因此只有协议。
- **不给 `budget` 加闸**(沿用 0100 的裁决)。它已在同批清理中删除;要加回来必须**同时带闸**。
- **不动 `carriers[]` 的声明位置**。0099「域拥有自己的真相」不变。

## 落地

```
context/  4404 → 3202 行
├── api.py · core/carrier.schema.json · ops/ · materialize/     总
├── documents/  core + materialize/templates/durable + ops      分(六文种)
├── workitem/   core + materialize/{create-context,templates}   分(单期)
├── memory/     (空:只有协议,实现在 brain-mcp)                   分
└── session/    (空:federated,OC 不拥有)                         分

domain/      core/domain-manifest.schema.json + ops/{validate_domains,gen-domain-capabilities}
disclosure/  ops/{gen-disclosure-plane,slot_cost}
```

新增 `component` 字段(required,5 值闭集),同时是 `schema`/`template` 的解析基准。

**验收**:`validate_carriers`(含红绿例 11/11)· `carriers --check` · `validate_domains` ·
两级 `.gen --check` · `selftest_{architecture,ref_schemes,domain_manifests,disclosure_catalog}` ·
`validate-adr` 99/99 · `install-context.sh` 端到端试装分发件齐备。
