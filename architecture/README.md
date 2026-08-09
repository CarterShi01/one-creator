# `architecture/` — 系统全景模型

<!-- design-ref: system-model -->
> 🧭 架构/现状见 [`docs/design/system-model.md`](../docs/design/system-model.md)(canon `system-axes`)。
> 本文只答"这个目录里有什么、怎么跑"。

## 它答哪个问题

**"这个系统怎么组织的、这东西归哪、改它要动哪些地方"** —— 一个可查询的全景模型,
让 `/brain` 与座舱行动窗口有**第一落点**,不必每次都去读 68 篇设计文档。

```bash
python3 -c "import sys;sys.path.insert(0,'.');from architecture import api
print(api.map())                       # 这个系统由什么组成
print(api.locate('carrier'))           # X 是什么/归哪根轴/canon 在哪/谁管/源在哪
print(api.impact('context'))           # 改 X 要动哪些地方"
```

MCP 面上是三个只读工具:`architecture_map` · `architecture_locate` · `architecture_impact`,
**三面都给**(手/座舱/公网 panel)。

## ★ 出生控制:它为什么不会变成母域

> **只声明「轴」与两类边,不声明任何节点的事实。**
> 每个非 `axis` 节点必须能追到**别处**的声明源;追不到的节点不许存在。

闸:`architecture-ops/validate_model.py` 规则 1。这条是本模块存在的**前提**,不是装饰 ——
本仓已经犯过三次同一个错:team 装过全系统能力(ADR 0099 拆的)· context 装过 domain 协议
(ADR 0101 拆的)· capability 半套骨架当了顶层(ADR 0101 删的)。**每一次都是「一个具体的
东西开始装比它大的东西」**,而 architecture 天然知道一切,风险最高。

推论:有人说"把 X 的信息也放进系统模型里"时,**先问 X 自己有没有声明源**。
有 → 让编译器去读;没有 → 那是 X 缺声明,不是 architecture 缺字段。

## 目录

```
architecture/
├── core/
│   ├── axes.yaml          ★ 六根轴 —— 本模块**唯一**手写的事实
│   ├── vocabulary.yaml    node.kind 与 edge.rel 的**开放词汇表**
│   └── model.schema.json  节点/边的字段闭集(kind/rel 刻意不设 enum)
├── api.py                 唯一读门:map() · locate() · impact()
├── domain.yaml            它自己也是一级公民(三条判据齐)
├── materialize/compile/model.py    join 五份声明 → 图
├── architecture-ops/validate_model.py   出生控制闸 + 红绿例
└── .gen/system-model.v1.json       派生全图,--check 守漂移
```

## 扩展性从哪来:开放词汇,不是 enum

加一类节点或一类边 = **在 `core/vocabulary.yaml` 加一行**,`model.schema.json` 不动。

这不是理论 —— 闸第一次跑就抓到:语义卡的 `kind` 有 4 个值(`concept`/`surface`/`action`/`trace`),
而我建词汇表时只登了 `concept`。补两行就好了,**没动 schema**。

## 图从哪来:五份已有声明的 join

```
architecture/core/axes.yaml          6 根轴          ← 唯一新增
<citizen>/domain.yaml                7 个一级公民    ← 公民自己声明的
brain-mcp/app/semantic/cards/*       29 张语义卡     ← 概念自己声明的
docs/design/*.md 的 frontmatter      35 篇 canon     ← 章节自己声明的
        ↓ join(不重抄一条)
architecture/.gen/system-model.v1.json    94 节点 · 100 边
```

**大部分边是推出来的**:`concept→axis` 经卡的 `domain` 推 · `meta-role→citizen` 经
`domain.yaml` 的 `manager` 推 · `canon→concept` 经卡自己 `source_refs` 里指的设计章推 ·
`part_of`/`contains` 直接来自卡的 `relations`。
只有 `axis` 与 `module→axis` 是声明的。**改一个公民的 manager,改它自己的 `domain.yaml`,
图自动跟着变 —— 不要来这里改第二遍。**

## 怎么跑

```bash
python3 architecture/materialize/compile/model.py            # 重编图
python3 architecture/materialize/compile/model.py --check    # 漂移门
python3 architecture/architecture-ops/validate_model.py      # 出生控制闸
python3 architecture/architecture-ops/validate_model.py --selftest   # 红绿例(8 条)
```

## 谁管

`system-architect`(meta role,`team/core/roster.yaml`)。

⚠️ **与 roster 里的 `architect` 是两回事,别混**:那个是写代码那条线的系统架构师
(选型 · 接口契约 · 技术路线 · 架构评审);这个管的是**系统模型本身**(六轴 · 概念图 · 边界)。
前者产出一次具体设计,后者产出「系统怎么组织」的真相。

## 已知缺口(模型自己报出来的)

- **10 张语义卡没有 canon 章节** —— 它们的 `source_refs` 里没有任何 `docs/design/*.md`。
  这不是模型的缺陷,是**卡的声明缺口**,修法是给那些卡补 `source_refs`。
- **33 篇设计章没有 `canon:` 字段**,进不了图。要不要补是 `system-architect` 的判断。
