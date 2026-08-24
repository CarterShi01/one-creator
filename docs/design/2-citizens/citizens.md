---
doc: design
title: "一级公民 — 谁拥有业务事实，以及它怎么把事实公开出来"
status: current
domains: [architecture, desk, goal, infra, memory, notebook, project, project-intent, team, workitem]
canon: citizens
owns: [oc-app-domains]
summary: "九个一级公民各自拥有一类业务事实。每个公民用两种方式之一声明自己：typed Manager 或 domain.yaml；两者都编译成同一份 DomainSurface，成为系统里唯一的对外面。"
acceptance_questions:
  - "系统里有哪些一级公民，凭什么说某个目录是公民而另一个不是？"
  - "一个公民怎么把自己的操作公开出去，编译产物是哪个文件？"
  - "typed Manager 和 domain.yaml 两种声明方式的区别是什么，各有哪些公民用？"
  - "一次写操作要不要人确认，这件事声明在哪里、有哪几档？"
  - "WorkItem 和 Project、Goal 之间是什么关系？"
last_reconciled: "2026-08-17"
---

# 一级公民

## 这一枝解决什么问题

一个系统长大以后，最先烂掉的不是功能，是**"这件事归谁管"没有答案**：同一个事实两处各存
一份、改时只改了一处；或者某个模块顺手保存别人的数据，长成谁都绕不开的中心。
两种病同源：所有权没有被明确声明过。

这一枝的做法是：把系统里的业务事实切成九块，每块指定唯一的所有者，并且**强制所有者用一种
统一的格式把"我拥有什么、能对它做什么"公开出来**。这份公开声明由代码编译得到，不是手写的
文档，所以它不会和代码说的不一样。

## 九个公民

一个模块要成为[一级公民](../glossary.md#一级公民)，判据只有一条：**它向外发布了一份
[DomainSurface](../glossary.md#domainsurface)**。发布名单在
`domain/compiler/discover.py:9`，编译产物是仓根的 `.gen/domain-surfaces.v2.json`。

| 公民 | 它拥有的事实 | [truth](../glossary.md#truth) 介质 | 操作数 | 读面数 |
|---|---|---|---|---|
| [`workitem`](../glossary.md#workitem) | 一次完整业务改变：目标、验收、台账 | `sqlite-store` | 8 | 5 |
| [`project`](../glossary.md#project) | 一条持续工作线及其成员边界 | `sqlite-store` | 6 | 5 |
| [`goal`](../glossary.md#goal) | 有终点的业务目标与永续领域 | `sqlite-store` | 5 | 7 |
| [`project-intent`](../glossary.md#project-intent) | 项目内部的规范图（节点 + 带类型的连边） | `adapter-external` | 12 | 2 |
| `team` | 角色与它们的装备 | `declaration-yaml` | 2 | 5 |
| `memory` | 项目记忆、全局记忆与单期正文（[Work Unit](../glossary.md#work-unit)） | `file-tree` | 5 | 2 |
| `notebook` | 个人知识库正文 | `external-system` | 1 | 1 |
| `desk` | [principal](../glossary.md#principal) 私有的文件树 | `file-tree` | 5 | 1 |
| `infra` | 机器、组件、期望与规程的声明 | `declaration-yaml` | 1 | 0 |

`infra` 的形态与其余八个差别较大（只读、图结构、零写口），单独成枝：见
[`../6-infra/infra.md`](../6-infra/infra.md)。

**不是公民的：** [Brain MCP](../glossary.md#brain-mcp)（`brain-mcp`）与 [Agent Profile](../glossary.md#agent-profile)（`agent-profile`）是公民的两个投影（[`../3-control/`](../3-control/)），
[Cockpit](../glossary.md#cockpit)（`cockpit`）与 [Runner](../glossary.md#runner)（`runner`）是触达面（[`../5-surfaces/`](../5-surfaces/)），
[Storage](../glossary.md#storage)（`storage`）只管字节住哪、不懂业务（[`../1-storage/`](../1-storage/)）。
它们都不拥有业务事实，所以都不发布 DomainSurface。

## 一个公民怎么声明自己

两种方式，按事实的形态选，不按偏好选。

### 一、typed Manager（六个公民用）

`workitem` `project` `goal` `project-intent` `team` `infra` 在自己的 `manager.py` 里写一个
[Manager](../glossary.md#manager) 类（基类 `domain/manager.py:265`），方法上挂装饰器。
**装饰器就是声明**——它同时说明了这次操作改什么、怎么改、要不要人确认：

| 装饰器 | 定义位置 | 语义 |
|---|---|---|
| `@read` | `domain/manager.py:63` | 只读，给出一个稳定地址（如 `workitem://{project}/{workitem}`） |
| `@write` | `domain/manager.py:94` | 建或改一组字段；可要求 CAS（比较版本再写） |
| `@transition` | `domain/manager.py:131` | 状态迁移，并允许把"这次迁移的证据"同一次落盘 |
| `@append` | `domain/manager.py:172` | 只增不改，按 identity 去重 |
| `@document` | `domain/manager.py:197` | 写一份正文文档 |
| `@amend` | `domain/manager.py:222` | 修订已追加过的条目中的有限字段 |

对象本身继承 `Citizen`（`domain/citizen.py:49` 起的模块），字段约束与不变量写在类上，
由基类统一校验。运行时的统一入口是 `Manager.invoke()`（`domain/manager.py:444`）。

### 二、`domain.yaml`（三个公民用）

`memory` `notebook` `desk` 拥有的是**无界正文**——文件树或外部系统里的 markdown。
给正文写一套 typed 对象模型没有意义（字段是什么？），所以它们改为在 `<公民>/domain.yaml`
里直接声明 truth 与读写面。

这份声明最有价值的部分是它显式写出了**边界的两侧**：

```yaml
# memory/domain.yaml
truth:
  kind: file-tree
  owner: memory
  paths: [storage://project.memory, storage://memory.global, storage://work.unit]
  owns: [memory-body-write-surface]
  does_not_own: [context compilation, provider session memory]
```

`does_not_own` 不是注释，是给下一个想往这里加东西的人的拦路石：想加的东西如果在这张单子上，
说明它该去别处。

## 编译出来的公开面

两条路都收敛到同一个结构 `DomainSurface`（`domain/surface.py:55`）：

```
manager.py 的装饰器  ┐
                     ├→ .gen/domain-surfaces.v2.json ┬→ Brain MCP  的可调用工具
domain.yaml 的声明   ┘                               └→ Agent Profile 的身份面
```

一份 Surface 只携带六样东西：**ref**（公民身份）、**title/summary**、
**[truth](../glossary.md#truth)**、**objects**（对象 schema）、**operations**（操作及其
input/result schema、[approval](../glossary.md#approval)）、**resources**（读面及其 URI 模板）、
以及可选的 **[operator](../glossary.md#operator)**。

**不能进 Surface 的：** 具体是哪只[手](../glossary.md#hand)、endpoint、安装路径、插件与钩子、
任何密钥——公民不知道自己会被谁调用，这正是它可以被换掉的前提。
类型定义见 `domain/definition.py:11`、`:24`、`:42`。

## 一次操作要不要人确认

每个操作在 Surface 里带一档 [approval](../glossary.md#approval)。这是公民自己的声明，
不是调用方的选择：

| 档位 | 含义 | 典型操作 |
|---|---|---|
| `none` | 纯读或纯推理，无副作用 | `goal/review` `project-intent/dream` `infra/query` |
| `authenticated-principal` | 认证过的身份即可 | `desk/write` `notebook/capture` |
| `writer-has-workitem-scope` | 写入者须持有该 WorkItem 的作用域 | `workitem/ledger-append` `memory/doc-write` |
| `explicit-human-confirmation` | 必须由人明确确认 | 所有 `upsert` / `accept` / `cancel` / `archive` |

判据是**这次写会不会改变系统对"该做什么"的判断**：台账追加只记录已发生的事，
而创建一个 WorkItem 凭空多出一件要做的事。

## 公民之间怎么串起来

```
[Goal](../glossary.md#goal)  为什么要做          有终点
 └─ Project   在哪条线上做        持续，划定成员与可见性
     ├─ Project Intent  这条线内部什么该是什么样    规范图，不新增层级
     └─ WorkItem        一次完整的业务改变          有验收，做完即闭
          └─ Work Unit  这一期的上下文、产出与卡片   住 Storage
```

**只有 [WorkItem](../glossary.md#workitem) 是"做完了没有"的答案所在**——上面三层都没有完成态。
[Team](../glossary.md#team) 与这条线正交：它回答"谁来做"，挂在 WorkItem 的执行上，
不拥有任何工作事实。

各公民的细节：
[`workitem.md`](workitem.md) · [`goal.md`](goal.md) · [`project.md`](project.md) · [`project-intent.md`](project-intent.md) ·
[`team.md`](team.md) · [`memory.md`](memory.md) · [`notebook.md`](notebook.md) · [`desk.md`](desk.md)

## 加一个新公民

1. 想清楚它拥有什么、**明确不拥有什么**——后者写不出来就说明边界还没想清楚，不要往下走。
2. 选声明方式：有结构化对象用 typed Manager，是无界正文用 `domain.yaml`。
3. 登记进 `domain/compiler/discover.py:9`；用 typed Manager 的还要登记
   `discover.py:14` 的类路径。
4. 按职责建目录——**`<公民>-ops/` 装机械契约（确定性校验），`governance/` 装需要判断的
   治理，`views/` 装生成的投影**。目标端安装不归公民，归
   [Distribution](../glossary.md#distribution)。布局由 `tools/verification/check_domain_layout.py:19` 守。
   目录**不必**叫域名——不同名就在 `discover.py:31` 的 `DOMAIN_PATHS` 里登记落点
   （`project-intent` 住 `project/intent/`，ops 目录相应是 `intent-ops/`：
   限定词是相对公民的家，不是相对仓根），见
   [`domain-surface.md`](domain-surface.md) §域名不是目录名。
5. 重编 Surface 并跑校验：

```bash
python3 domain/compiler/build_surfaces.py --check
python3 domain/tests/selftest_surface_v2.py
python3 tools/verification/check_domain_layout.py
```

**最容易犯的错是让一个公民开始拥有比它自己大的东西。** 判断方法：想往公民 X 里加的那个
事实，X 自己有声明源吗？有 → 让编译器去读；没有 → 那是别人缺声明，不是 X 缺字段。

实现锚点：`oc_app/app.py`、`oc_app/tests/check_application_root.py`、
`tools/verification/check_domain_layout.py`。
