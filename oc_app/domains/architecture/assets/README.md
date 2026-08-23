# `architecture/` — 系统全景只读索引

<!-- design-ref: architecture -->
> 🧭 架构/现状见 [`docs/design/3-control/architecture.md`](../docs/design/3-control/architecture.md)。
> 本文只答"这个目录里有什么、怎么跑"。

## 它答哪个问题

**"这个系统怎么组织的、这东西归哪、改它要动哪些地方"** —— 一个可查询的全景模型,
让 `/brain` 与座舱行动窗口有**第一落点**,不必每次都扫描全部设计文档。

它使用 Domain/Manager 协议发布查询操作,但不是业务 authority:**只拥有六轴、开放词汇与
归属关系这些系统级分类决策**,不拥有任何业务对象或运行事实。更准确的定位是
"跨 authority 的只读 meta-index",不是 Brain 的子模块,也不是第二份系统真相。

```bash
python3 -c "import sys;sys.path.insert(0,'.');from architecture import api
print(api.map())                       # 这个系统由什么组成
print(api.locate('carrier'))           # X 是什么/归哪根轴/canon 在哪/谁管/源在哪
print(api.impact('context'))           # 改 X 要动哪些地方"
```

MCP 面上是三个只读工具:`architecture_map` · `architecture_locate` · `architecture_impact`。
当前 Brain 发布面是**三面都给**(手/座舱/公网 panel);各端最终是否常驻展示,由
Agent Profile requirement 与 Distribution 安装适配决定,不在本目录复制三套行为。

## ★ 出生控制:它为什么不会变成母域

> **只声明轴、开放词汇与分类边,不声明任何被索引节点的事实。**
> 每个非 `axis` 节点必须能追到**别处且已进入 Git**的声明源;追不到的节点不许存在。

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
│   ├── axes.yaml          ★ 六根轴 + 公民/模块归属边
│   ├── vocabulary.yaml    node.kind 与 edge.rel 的开放词汇表
│   └── model.schema.json  节点/边的字段闭集(kind/rel 刻意不设 enum)
├── model.py               Axis/NodeKind/EdgeRel 类型化声明
├── manager.py             三个只读 operation 的 Domain Manager
├── api.py                 唯一读门:map() · locate() · impact()
├── views/gen_system_model.py       join 四类声明 → 只读图
├── architecture-ops/validate_model.py   出生控制闸 + 红绿例
└── .gen/views/system-model.v1.json 派生全图,--check 守漂移
```

## 扩展性从哪来:开放词汇,不是 enum

加一类节点或一类边 = **在 `core/vocabulary.yaml` 加一行**,`model.schema.json` 不动。

这不是理论 —— 闸第一次跑就抓到:语义卡的 `kind` 有 4 个值(`concept`/`surface`/`action`/`trace`),
而最初词汇表只登了 `concept`。补词汇行即可,不需要改 schema。

## 图从哪来:四类已有声明的 join

```
architecture/.../core/axes.yaml      轴与归属边       ← 本模块自己的分类决策
.gen/oc-app-capability-manifest.v2.json 一级公民      ← Contexture Role 编译的公共面
cockpit/panel/resources/semantic/core.v1.json 语义概念 ← 发布后的语义目录
docs/design/*.md 的 frontmatter      canon 章节       ← 章节自己声明
        ↓ join(不重抄节点事实)
architecture/.../views/system-model.v1.json  节点数/边数由生成器报告
```

**大部分边是推出来的**:`concept→axis` 经卡的 `domain` 推 · `citizen` 经 capability
manifest 中 operation 的 Contexture Role 前缀推 · `canon→concept` 经卡自己 `source_refs` 里指的设计章推 ·
`part_of`/`contains` 直接来自卡的 `relations`。
只有 `axis` 与分类边是本目录声明的。**改一个公民的 manager/truth,改它自己的类型化
Controller/Role 后重编 capability manifest,图自动跟着变 —— 不要来这里改第二遍。**

## 怎么跑

```bash
uv run python oc_app/domains/architecture/assets/views/gen_system_model.py
uv run python oc_app/domains/architecture/assets/views/gen_system_model.py --check
uv run python oc_app/domains/architecture/assets/architecture-ops/validate_model.py
uv run python oc_app/domains/architecture/assets/architecture-ops/validate_model.py --selftest
```

## 谁管

`system-architect`(System Profile,`agent-profile/system/policies/system-architect.md`)。

⚠️ **与 Team Business Role 里的 `architect` 是两回事,别混**:那个是写代码那条线的系统架构师
(选型 · 接口契约 · 技术路线 · 架构评审);这个管的是**系统模型本身**(六轴 · 概念图 · 边界)。
前者产出一次具体设计,后者维护「系统怎么组织」的索引决策。

## 边界与已知缺口

- 语义概念消费 Cockpit 发布的只读语义目录；Architecture 不读取任何业务域的内部实现。
- 没有 canon 引用的语义卡、没有 `canon:` frontmatter 的设计章不会被猜测关联。缺口应回到
  各自声明源补齐,不能在 architecture 里手抄映射。
- 本模块永远不提供写口或运行存储;改变系统要改变对应 authority 的声明源,再重编索引。
