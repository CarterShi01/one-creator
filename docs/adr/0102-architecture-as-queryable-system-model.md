---
id: "0102"
title: "系统全景模型立成一级公民 architecture/:六轴机读化 + 图 schema(开放词汇)+ 三个查询动词;system-architect 是第 7 个 meta role"
status: accepted
date: 2026-08-09
deciders: [founder]
tags: [architecture, system-model, meta-role, query, graph, extensibility, birth-control]
decision: "把「系统怎么组织的」从**只存在于散文里**变成**可查询的机读模型**,立为第 7 个一级公民 `architecture/`。①【六轴机读化】`core/axes.yaml` 声明六根功能轴(声明面 · 上下文面 · 控制面 · 命令面 · 存储面 · 治理面),每根轴带 `question`(它回答什么)· `canon`(真相源章节)· `citizens[]` · `modules[]`(落点目录)。这是本模块**唯一手写的事实**。②【schema 是图,不是表】节点 + 边,`kind` 与 `rel` **刻意不设 enum** —— 开放词汇登记在 `core/vocabulary.yaml`,加一类东西是**加一行**不是改 schema。这是全部扩展性的来源;三张固定表(axes[]/concepts[]/modules[])加第四类东西就要动 schema。③【★ 出生控制】**只声明「轴」与两类边(`module→axis` · `citizen→axis`),不声明任何节点的事实**;每个非 `axis` 节点必须有 `source_ref` 指向**别处**的声明源且文件存在,追不到的节点不许存在(闸:`validate_model.py` 规则 1)。④【图由 join 得来,一条不重抄】编译器把五份**已有**声明 join 成 94 节点/100 边:轴(`axes.yaml`)· 7 个一级公民(各自 `domain.yaml`)· 29 张语义卡(概念自己声明的)· 35 篇 canon(设计章 frontmatter)· 模块(`axes.yaml` 的落点)。大部分边是**推**出来的:`concept→axis` 经卡的 `domain` · `meta-role→citizen` 经 `manager` 字段 · `canon→concept` 经卡自己 `source_refs` 里指的设计章 · `part_of`/`contains` 直接来自卡的 `relations`。⑤【三个查询动词】`map()`「这个系统由什么组成」· `locate(x)`「X 是什么/归哪根轴/canon 在哪/谁管/源在哪」· `impact(x)`「改 X 要动哪些地方(沿边走一跳)」。MCP 面 `architecture_map`/`locate`/`impact`**三面都给**(hand 42 · cockpit 97 · panel 59)—— `locate` 是 `/brain` 与座舱行动窗口的**第一落点**。⑥【只读,没有写口】改系统去改对应的声明源;**一个能写的全景模型会立刻变成真相源,那就是母域**。⑦【`system-architect` 是第 7 个 meta role】与 roster 里的 `architect`(写代码那条线的系统架构师:选型/接口契约/技术路线)**是两回事**,前者管系统模型本身、后者产出一次具体设计。⑧【`domain/` 降为子概念】它是①声明面那一根的出生控制(什么算一个一级公民),不做物理嵌套 —— 关系用图里一条边表达,嵌套会改一堆路径却零语义收益。⑨【architecture 自己也是一级公民】三条判据齐:`core/{axes,vocabulary}.yaml`(as-code 声明源)+ `system-architect`(manager)+ `architecture-ops/`(治理工具箱)。"
why: "第一性:六轴、概念图、模块边界这些**只存在于散文里** —— `system-model.md` 是它的 canon,可它没有目录、没有 manager、没有机读形态。后果是 `/brain` 问「这个系统怎么组织的」时**没有第一落点**,只能让 agent 去读 68 篇设计文档;而『改 X 要动哪些地方』这种跨轴问题,今天任何单一文档都答不了。第二,不新建声明而是 join,是因为本仓刚花一整轮拔掉三根「重复真相」的刺(team 装全系统能力 · context 装 domain 协议 · exposure 在 disclosure 头上又造一份)。全景模型是**最容易变成母域的东西** —— 它天然知道一切。所以它的第一条规则不是「能装什么」而是「不能装什么」,并且这条必须是**可机检的**(非 axis 节点必须追得到外部 source_ref),不能是纪律。第三,schema 选图而不是表,是因为需求本身就是「系统会长出新类型的东西」。固定表的扩展代价是改 schema + 改编译器 + 改所有消费者;开放词汇的代价是一行。这不是理论:闸第一次跑就抓到语义卡的 `kind` 有 4 个值而词汇表只登了 1 个 —— **补两行就好了,没动 schema**。第四,`system-architect` 必须与 `architect` 分开,因为两者的产出物类型不同:后者产出**一次具体设计**(可以过时、可以被推翻),前者产出**系统怎么组织的真相**(过时了就是模型坏了)。混成一个角色会让「系统模型」变成某次设计的副产品。第五,只读是刻意的。ADR 0100/0101 两轮的教训是:**任何持有事实的地方都会被当成真相源**,而全景模型一旦能写,它与各域声明源的漂移就不可避免,且漂的那一刻没人会发现 —— 因为大家都在查它。"
design_refs: ["system-model", "declaration-modules", "team-meta-model"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0101", "0099", "0078", "0079"]
related_to: ["0034", "0036", "0057", "0091"]
---

# 0102. 系统全景模型立成一级公民 `architecture/`

> **一句话(Y-statement)**:在「六轴与概念边界只存在于散文里,`/brain` 问『这个系统怎么组织的』
> 没有第一落点」的 context 下,面对「怎么让系统模型可查询、且长期不腐」这个问题,
> 我们决定**立 `architecture/` 为第 7 个一级公民,用『图 + 开放词汇』描述系统,
> 且它只声明轴、其余全部 join**,放弃「继续写散文」与「新建一份集中式模型声明」两条路,
> 以达成**三个查询动词覆盖全景 · 加一类东西只加一行 · 模型不可能与声明源漂移**,
> 接受**新增一个顶层目录与一个 meta role**。

## 为什么 / 取舍

### 一、缺的不是文档,是**落点**

六轴有 canon 章节(`system-model.md`),但:

- 没有目录、没有 manager、没有机读形态
- `/brain` 问「X 属于哪」只能靠 agent 去读 68 篇设计文档
- **「改 X 要动哪些地方」是跨轴的 join,今天任何单一文档都答不了**

前两条是不便,第三条是**结构性缺失** —— 那个答案不在任何一篇文档里,它只存在于文档之间。

### 二、最大的风险不是建不起来,是它会变成母域

全景模型天然知道一切,所以它是**最容易长成母域的东西**。而本仓刚花一整轮拔掉三根同形的刺:

| 谁 | 装了什么不属于它的 | 谁拆的 |
|---|---|---|
| `team` | 全系统能力目录(`resources.yaml`) | ADR 0099 |
| `context` | Domain Manifest 协议(978 行,22%) | ADR 0101 |
| `capability` | 半套骨架当顶层 | ADR 0101 |

所以本模块的第一条规则不是「能装什么」,是**「不能装什么」**,而且必须可机检:

> 每个非 `axis` 节点必须有 `source_ref` 指向**别处**的声明源,且文件存在。

这条落在 `validate_model.py` 规则 1,红绿例第一条就是它。

### 三、图 + 开放词汇 vs 三张固定表

| | 加第四类东西的代价 |
|---|---|
| 表(`axes[]`/`concepts[]`/`modules[]`) | 改 schema + 改编译器 + 改所有消费者 |
| **图 + 开放词汇** | **`vocabulary.yaml` 加一行** |

需求本身就是「系统会长出新类型的东西」,所以只有后者站得住。

**这不是理论**:闸第一次跑就抓到语义卡的 `kind` 闭集有 4 个值(`concept`/`surface`/`action`/`trace`),
而词汇表只登了 `concept`。补两行就好了,**`model.schema.json` 一个字没动**。

### 四、join 而不是新建声明

编译器读五份**已有**声明,一条不重抄:

```
axes.yaml(6 轴)  ← 唯一新增的手写事实
<citizen>/domain.yaml(7)   ← 公民自己声明的
语义卡(29)                  ← 概念自己声明的
设计章 frontmatter(35)      ← 章节自己声明的
axes.yaml 的 modules[]      ← 落点
        ↓ join
94 节点 · 100 边
```

**大部分边是推出来的**,不是写出来的 —— 这是它不会漂的机械原因:

| 边 | 怎么来 |
|---|---|
| `concept → axis` | 卡的 `domain` → `card_domain_axis` 映射 |
| `meta-role → citizen` | `domain.yaml` 的 `manager.profile` |
| `canon → concept` | **卡自己 `source_refs` 里指的设计章**(29 张有 23 张已经指了) |
| `part_of` / `contains` | 卡自带的 `relations` |

改一个公民的 manager?改它自己的 `domain.yaml`,图自动跟着变。

### 五、只读是刻意的

ADR 0100/0101 两轮的教训:**任何持有事实的地方都会被当成真相源**。全景模型一旦能写,
它与各域声明源的漂移就不可避免,而且漂的那一刻**没人会发现** —— 因为大家都在查它。

所以 `architecture/domain.yaml` 的 `mutations: []` 是空的,且这是断言不是省略。

### 六、`system-architect` ≠ `architect`

| | roster 的 `architect` | `system-architect`(meta) |
|---|---|---|
| 管什么 | 一次具体设计:选型 · 接口契约 · 技术路线 | **系统模型本身**:六轴 · 概念图 · 边界 |
| 产出的性质 | 可以过时、可以被推翻 | **过时了就是模型坏了** |

混成一个角色,会让「系统模型」变成某次设计的副产品。

## 明确不做

- **不把 `domain/` 物理嵌进 `architecture/`**。它是①那一根的出生控制,关系用图里一条边表达;
  嵌套会改一堆路径却零语义收益。
- **不搬语义卡**。它们是概念的声明源(像 `domain.yaml` 是公民的声明源),
  architecture 读得到就行。搬它们会波及 semantic 编译器 + handbook + gate_inputs 三道闸,收益为零。
- **不给写口**(见五)。
- **不做模糊匹配打分**。`locate` 认不出就说认不出 —— 猜错一个节点比说「没找到」更坏,
  后者会让人自己去查。

## 落地

```
architecture/  core/{axes,vocabulary,model.schema} · api.py · domain.yaml
               materialize/compile/model.py · architecture-ops/validate_model.py
               .gen/system-model.v1.json(94 节点 · 100 边)
brain-mcp/app/architecture_api.py     三个只读工具,三面都给
team/core/roster.yaml                 +system-architect(45 个角色)
team/core/skills/system-architecture.md + team/core/catalog.yaml 登记
```

面数 39/94/56 → **42/97/59**。

**验收**:`validate_model` 出生控制闸 + 红绿例 8/8 · `model.py --check` 漂移门 ·
`validate_domains` 7 域 · `selftest_persona` 36/36 · `gen-cockpit-artifacts --check` ·
`selftest_architecture`(brain-mcp 结构不变量)全绿。

## 模型上线当天自己报出的两个缺口

不是模型的缺陷,是**它让原本看不见的东西可见了**:

- **10 张语义卡没有 canon 章节** —— 它们的 `source_refs` 里没有任何 `docs/design/*.md`。
- **33 篇设计章没有 `canon:` 字段**,进不了图。

两条都是**声明侧的缺口**,修法是补声明,不是给 architecture 加字段。
