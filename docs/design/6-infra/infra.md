---
doc: design
title: "基础设施 — 系统跑在什么之上，以及怎么知道它还好着"
status: current
domains: [infra]
canon: infra
owns: [infra]
summary: "机器、组件、手三张声明表描述系统跑在什么之上；断言与规程是独立的一级对象，所以一个东西可以挂多条检查，而「没人看着」的表达是没有断言。关系全部从声明派生，一处也不手抄。"
acceptance_questions:
  - "系统跑在哪些机器、哪些容器上，这件事声明在哪？"
  - "怎么表达「这个东西坏了要能发现」，一个东西能挂几条检查？"
  - "系统里各个东西之间的关系（谁跑在谁上、谁备份谁）是怎么来的？"
  - "为什么这一枝只有一个查询接口，没有写口？"
  - "怎么体检、发现漂移了怎么办？"
last_reconciled: "2026-08-24"
---

# 基础设施

## 这一枝解决什么问题

系统真正跑起来靠的是一堆异构的东西：几台机器、十几个容器、宿主上的定时任务、
几个第三方账号。它们的期望状态天然散在各处——compose 文件里、crontab 里、某个人脑子里。

**散着的后果不是"记不住"，是"坏了没人发现"**——一个备份任务停了三个月，
直到需要恢复的那天才知道。

做法是：**把期望状态显式声明成一张图，并让"怎么知道它还好着"成为图上的一等对象。**
各层保留原生管理机制（compose 还是 compose，crontab 还是 crontab），声明里只存指针——**不吞并**。

## 三张节点表

| 表 | 声明源 | 条数 | 装什么 |
|---|---|---|---|
| 机器 | `oc_app/domains/infra/infrastructure/declaration_data/core/machines.yaml` | 5 | 物理与虚拟主机 |
| 组件 | `oc_app/domains/infra/infrastructure/declaration_data/core/components.yaml` | 41 | 机制、硬件、账号 |
| 手 | `oc_app/domains/infra/infrastructure/declaration_data/core/hands.yaml` | 5 | 某个运行时在某台机器上的席位 |

**入选判据只有一条：换机必重建，或者坏了会疼。** 纯派生物不列——它们能重算，
列进来只会让这张表变成"所有东西的清单"，那就没有筛选价值了。

真实的地址与端口用符号占位，实值走不进仓的本地文件。

## 断言是独立对象，不是节点上的一个字段

这是这一枝最关键的一处结构。

断言住在自己的表里（`oc_app/domains/infra/infrastructure/declaration_data/core/expectations.yaml:1`），不是节点上的一个字段。
所以**一个节点可以挂零到多条断言，而"没人看着"的表达就是没有断言**——
不需要写一条内容为空的检查来占位。

字段式的写法会把这两种情况压成同一个：一个"有检查但检查内容是空"的节点在报表里是绿的，
而"没有断言"的节点一眼就能数出来。**缺口要能被计数，才会被补。**

探针有七种（闭集，由 `oc_app/domains/infra/infrastructure/declaration_data/core/components.schema.json` 校验）：容器在不在、定时任务命中没有、
某个 profile 跑着没有、备份的最近提交有多久了、端口连不连得上、路径存不存在，
以及"只声明不检"。

**"备份的最近提交有多久了"这一种最有价值**：它把"备份还在跑吗"变成一次时间戳比较。

## 规程写终态，不写步骤

`oc_app/domains/infra/infrastructure/declaration_data/core/procedures.yaml:1` 里一条规程声明两样东西：

- **`produces`**：跑完之后图上该有什么 ⇒ **`produces` 减去现状 = 你还差什么**
- **`exemplars`**：这条路径已完成的实例 ⇒ 直接展开它们的当前子图当模板

**为什么不写步骤散文：散文会烂。** 一份接入说明可以自称已上线，而它描述的文件在仓里
根本不存在。**从活声明算出来的实例烂不掉**，因为它每次都是重算的。

`produces` 有一条硬约束：只写**可验证**的东西。写不可验证的东西，差集就永远算不准。

## 关系全部派生

`oc_app/domains/infra/infrastructure/declarations.py:1` 的 `edges()` 把所有关系投影成一张统一的图。**真相仍在各张表里，
边是算出来的**：

| 关系 | 从哪推出来 |
|---|---|
| 谁跑在谁上 | 手的机器引用、组件的层次 |
| 谁检查谁 | 备份检查里被引用的那个目录——**一条否则完全不可见的包含关系** |
| 谁支撑谁 | 一个工具端点指回它背后的基础设施对象——**同样此前不可见** |

**手抄一份关系表，第二天就会跟声明对不上。** 派生的边不会——改了声明，边跟着变。

## 零写口

这一枝对 agent 只有**一个查询操作**（`oc_app/domains/infra/controllers/role.py:1` 的 `infra/query`），没有写口。

理由是这里的东西**都有别的权威**：容器归 compose，定时任务归 crontab，账号归服务商。
开写口等于凭空造出第二个权威。**改基础设施要去改它原生的地方，再重新体检。**

一个操作而不是一堆类型化操作，也是为了守住常驻成本：这一枝有 41 个组件、五类对象，
按类型各出一套工具会让清单爆炸，而 [渐进披露](../5-surfaces/progressive-disclosure.md)
的成本模型是按入口数算的；这个操作经 [Brain MCP](../glossary.md#brain-mcp) 出面。

## 体检

```bash
python3 oc_app/domains/infra/assets/infra-ops/validate.py     # 声明合不合法(机械契约,红绿分明)
python3 oc_app/domains/infra/assets/views/gen_system_view.py  # 生成全景一页(纯派生)
python3 ops/observe/doctor.py           # 跑全部断言,报漂移(要判断)
bash    ops/deploy/up.sh                   # 起服务(目标端)
```

前两个跑在声明上，后两个跑在宿主上，这也是这一枝分成两处的那条线：
「系统应该长什么样」是声明，住 `oc_app/domains/infra/`；「它现在实际什么样」是一次探测的结果，
落在 `ops/.state/`，因为只有宿主答得出 `docker ps`。领域 Infra 只描述期望态；
`ops/` 作为跨模块运行面负责探测和部署，但不拥有业务对象。

`oc_app/domains/infra/assets/infra-ops/` 下另有三份红绿例，分别守边的派生、断言的合成和规程的差集。
**规程那一份的自校验很漂亮：已完成实例的差集必须恒为空**——
如果一个被标记为"已完成"的实例算出来还缺东西，那说明规程写错了或者实例其实没完成。

创始人物理世界的声明（`founder-ambient/`）不在这一枝——它既不是这个系统跑在什么之上，
也不是任何[一级公民](../glossary.md#一级公民)，独立成枝，见
[`../0-founder/founder-ambient.md`](../0-founder/founder-ambient.md)。
