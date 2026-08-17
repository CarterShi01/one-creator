---
doc: design
title: "Architecture — 系统全景只读索引"
status: current
canon_ref: control
owns: [architecture]
summary: "architecture/ 把六根功能轴与四类既有声明(轴本身、DomainSurface、语义卡、设计章 frontmatter)join 成一张只读图，只声明轴和分类边，其余全部推导；零写口是硬约束，写口会让它变成第二个真相源。"
last_reconciled: "2026-08-17"
---

# Architecture

## 它解决什么问题

"这个系统怎么组织的、这东西归哪、改它要动哪些地方"——这类问题如果每次都靠人扫一遍全部
设计文档去拼答案，成本随系统变大而线性上升。`architecture/` 是一个**可查询的全景模型**，
让 `/brain` 与座舱行动窗口有第一落点，不必每次扫描全部设计文档。

## 只读，且这是硬约束不是当前状态

architecture 用 [Manager](../glossary.md#manager) 协议发布查询操作，但**零写口**——`manager.py`
只挂 `@read`，没有 `@write`。这不是还没做，是**故意不做**：一个可写的全系统模型立刻变成一个
真相源，而真相源一旦存在就会开始被塞进比它自己更大的东西——这是这个系统里反复出现的失败
模式，architecture 天然知道一切，风险最高，所以它连口子都不开。

判据写死在 `architecture-ops/validate_model.py` 规则 1：**每个非 `axis` 节点必须能追到
别处且已进入 Git 的声明源；追不到的节点不许存在。** 有人提议"把 X 的信息也放进系统模型里"时，
先问 X 自己有没有声明源——有，让编译器去读；没有，那是 X 缺声明，不是 architecture 缺字段。

## 六根轴，图从四类既有声明 join 而来

`architecture/core/axes.yaml:16` 声明六根功能轴，每根轴自带一个 [canon](../glossary.md#canon)
指针指向它在 `docs/design/` 里的真相章节：

| 轴 | 问的是 | canon |
|---|---|---|
| declaration（声明面） | 系统里**有哪些**[一级公民](../glossary.md#一级公民) | [`citizens.md`](../2-citizens/citizens.md) |
| context（上下文面） | 工作过程中**产生了什么** | [`brain-mcp.md`](brain-mcp.md) |
| control（控制面） | **怎么操作** | [`brain-mcp.md`](brain-mcp.md) |
| command（命令面） | 人与手**怎么触达** | [`../5-surfaces/cockpit.md`](../5-surfaces/cockpit.md) |
| storage（存储面） | 真相**住在哪** | [`../1-storage/storage.md`](../1-storage/storage.md) |
| governance（治理面） | **谁来管 + 用什么管** | [`../7-selfcheck/selfcheck.md`](../7-selfcheck/selfcheck.md) |

`architecture/core/axes.yaml` 只手写轴本身与两类分类边（`citizen→axis`、`module→axis`）；
其余节点全部从各自的声明源 join 进来，不重抄事实：

```
architecture/core/axes.yaml          轴与归属边       ← 本模块自己的分类决策
.gen/domain-surfaces.v2.json         一级公民         ← 各 Manager 编译的公共面
brain-mcp/app/semantic/cards/*       语义概念         ← 当前语义卡声明
docs/design/*.md 的 frontmatter      canon 章节       ← 章节自己声明
        ↓ join(不重抄节点事实)  architecture/views/gen_system_model.py:172
architecture/.gen/views/system-model.v1.json  当前 68 节点 · 106 边
```

**大部分边是推出来的**：`concept→axis` 经语义卡的 `domain` 推、`canon→concept` 经卡自己
`source_refs` 里指的设计章推、`part_of`/`contains` 直接来自卡的 `relations`。
只有 `axis` 与两类分类边是本目录声明的——改一个公民的 Manager/[truth](../glossary.md#truth)，
改它自己的类型化声明
后重编 [DomainSurface](../glossary.md#domainsurface)，图自动跟着变，不要来这里改第二遍。

## 扩展性从哪来：开放词汇，不是 enum

加一类节点或一类边 = 在 `architecture/core/vocabulary.yaml` 加一行，
`architecture/core/model.schema.json` 不动。语义卡的 `kind` 字段最初只登记了 `concept`
一个值，闸第一次跑就抓到实际用了 4 个值（`concept`/`surface`/`action`/`trace`）——
补词汇行即可，不需要改 schema。

## 三个只读查询动词

`architecture/api.py:24` 是唯一读门：

| 动词 | 回答 |
|---|---|
| `map()` | 这个系统由什么组成：六轴，以及挂在每根轴下的公民、模块、概念、canon |
| `locate(query)` | X 是什么、归哪根轴、canon 在哪、谁管、源在哪——一次回答五个问题 |
| `impact(query)` | 改 X 要动哪些地方：同轴邻居、要更新的 canon 章节、治理者、依赖 |

`query` 可以是概念名、别名、一个路径（如 `brain-mcp/kernel/oc_store.py`）或节点 id
（如 `axis.storage`）。**找不到就说找不到，不猜**——一个错误的节点比没有节点更糟。

MCP 面上是三个只读工具：`architecture_map` · `architecture_locate` · `architecture_impact`。

## 谁来管

`system-architect`（System Profile，`agent-profile/system/policies/system-architect.md`）。

**与 [Team](../glossary.md#team) Business Role 里的 `architect` 是两回事，别混**：那个是写代码那条线的系统架构师
（选型、接口契约、技术路线、架构评审），产出一次具体设计；这个管的是**系统模型本身**
（六轴、概念图、边界），维护"系统怎么组织"的索引决策。

## 自检

```bash
python3 architecture/views/gen_system_model.py            # 重编图
python3 architecture/views/gen_system_model.py --check    # 漂移门
python3 architecture/architecture-ops/validate_model.py      # 出生控制闸
python3 architecture/architecture-ops/validate_model.py --selftest   # 出生控制红绿例
```

## 已知边界

语义概念当前仍从 `brain-mcp/app/semantic/cards/` 读取，这是迁移后尚未完全公共化的上游边界；
终态应消费发布后的语义目录，而不是让本模块理解 Brain 内部实现。没有 canon 引用的语义卡、
没有 `canon:` frontmatter 的设计章不会被猜测关联——缺口应回到各自声明源补齐，不能在这里
手抄映射。
