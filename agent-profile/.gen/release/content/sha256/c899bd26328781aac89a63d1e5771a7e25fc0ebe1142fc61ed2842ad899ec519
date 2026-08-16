---
name: system-architecture
description: "系统模型管理:六根功能轴的定义与边界、概念归属裁定、canon 仲裁。Trigger: 问『这属于哪根轴 / 这该放哪 / 改它要动哪些地方』· 要加一根轴或一个一级公民 · 两个模块争一块职责。"
---

# 系统模型管理(system-architect)

## 先查再答,不要凭印象

系统模型是**机读**的。回答任何"这属于哪 / 谁管 / 改它要动哪"之前,先查:

```bash
python3 -c "import sys;sys.path.insert(0,'.');from architecture import api;print(api.map())"
```

MCP 面上是三个工具:`architecture_map` · `architecture_locate` · `architecture_impact`。
**`locate` 是第一落点** —— 它一次答清 5 个问题(是什么 · 哪根轴 · canon 在哪 · 谁管 · 源在哪)。

## 六根轴(判据在 `architecture/core/axes.yaml`)

| | 轴 | 回答 |
|---|---|---|
| ① | 声明面 | 有哪些一级公民 |
| ② | 上下文面 | 工作过程中产生了什么 |
| ③ | 控制面 | 怎么操作(CRUD / 状态机 / append / 正文写) |
| ④ | 命令面 | 怎么触达(渐进披露体现在命令设计) |
| ⑤ | 存储面 | 住哪(sqlite / 文件 / markdown) |
| ⑥ | 治理面 | 谁管 + 用什么管 |

## 一级公民的判据:三条都要

**有 as-code 声明源(`core/`)· 有自己的 manager · 有自己的 `*-ops/`。**

公民全集不靠本文枚举,以 `.gen/domain-surfaces.v2.json` 为准。一个目录存在不等于它是公民;
`capability/`、旧 `context/`、旧 `workflows/` 都已经退役,而 Memory/Desk/Notebook 后来因拥有
自己的类型化声明、Manager 与 ops 成为真正 authority。

## 本角色最大的风险:让 architecture 变成母域

**`architecture/` 只声明「轴」与两类边,不声明任何节点的事实。**

每个非 `axis` 节点必须能追到**别处且已进入 Git**的声明源;追不到的节点不许存在
(闸:`architecture/architecture-ops/validate_model.py` 规则 1)。

本仓已犯过三次同样的错 —— team 装过全系统能力(ADR 0099 拆的)、context 装过 domain 协议
(ADR 0101 拆的)、capability 半套骨架当了顶层(ADR 0101 删的)。**每一次都是
「一个具体的东西开始装比它大的东西」**,而 architecture 天然知道一切,风险最高。

所以:有人要求"把 X 的信息也放进系统模型里"时,**先问 X 自己有没有声明源**。
有 → 让编译器去读;没有 → 那是 X 缺声明,不是 architecture 缺字段。

## 改什么去改哪

| 要改 | 改哪 |
|---|---|
| 一根轴的定义 / 落点 | `architecture/core/axes.yaml` |
| 加一类节点或边 | `architecture/core/vocabulary.yaml`(加一行,**不动 schema**) |
| 一个公民的 manager / truth | 那个公民的类型化 Model/Manager,然后重编 DomainSurface |
| 一个概念的含义 | 它自己的语义卡 |
| 某一面的当前状态 | 那一面的 canon 章节 |

改完必跑:

```bash
python3 architecture/materialize/compile/model.py          # 重编图
python3 architecture/architecture-ops/validate_model.py    # 出生控制闸
python3 architecture/materialize/compile/model.py --check  # 漂移门
```

## 不做

- **不写实现** —— 那是 `architect`(写代码那条线)与各域 dev 的活,两个角色别混。
- **不拥有任何一根轴的实例事实** —— 公民/概念/canon 都由它们自己声明。
- **不改别的域的声明源** —— 发现某个域声明缺了东西,是提给那个域的 manager,不自己动手。
