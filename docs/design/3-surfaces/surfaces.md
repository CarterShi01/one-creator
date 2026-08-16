---
doc: design
title: "触达面 — 人、手、执行器三条进来的路"
status: current
canon: surfaces
summary: "同一份业务真相有三个入口：座舱给人，命令面给交互中的手，Runner 给自动执行。三者共用同一个控制中心与同一套边界闸，各自只做自己那种接收者需要的裁剪。"
acceptance_questions:
  - "人和 agent 分别通过什么方式操作这个系统，各有几条路？"
  - "座舱由哪几个进程组成，公网那一端为什么不许有业务逻辑？"
  - "一只手在会话里能用哪些命令，它们是按什么切分的？"
  - "自动执行的任务是怎么被领走并跑起来的，谁保证不会被两个人同时领？"
  - "换一只手需要改哪些地方？"
last_reconciled: "2026-08-16"
---

# 触达面

## 这一枝解决什么问题

同一份真相有三类接收者，它们要的东西完全不同：**人**要少到能一眼决策；
**交互中的 agent** 要恰好保真的现场；**自动执行器**要一份明确的任务和一个隔离的工作区。

如果只做一个入口去伺候三者，结果一定是三边都别扭。所以有三条路——
但它们共用同一个 [Brain MCP](../glossary.md#brain-mcp) 与同一套[边界闸](../2-interfaces/boundaries.md)，
**不同的只有裁剪方式**。

## 一、座舱：给人的那条路

[Cockpit](../glossary.md#cockpit) 是四个部分：

| 部分 | 是什么 |
|---|---|
| `cockpit/contract/` | 公共契约，其中三份由编译生成 |
| `cockpit/panel/` | 面向创始人浏览器的服务进程 |
| `cockpit/gateway/` | 公网侧网关，隧道的另一端 |
| `cockpit/web/` | 一次性构建产物，由静态服务器发 |

**panel 和 gateway 是两个独立进程，按受众分**，不是按技术分层分：
panel 服务创始人的浏览器，gateway 服务任意机器上的[手](../glossary.md#hand)。

### 网关只转发，不理解

`cockpit/gateway/` 是唯一被允许经隧道触碰私域核心机的进程，它的纪律写在自己的说明里：
**纯转发——验准入、透传身份、把请求原样送到隧道另一端。不解析载荷、不做投影、
不落盘、不缓存正文。**

理由是攻陷面：公网机上一旦有私域数据的持久副本，拿下这台机器就等于拿下那份副本。
**转发式的攻陷只能拿到当时正穿过去的那些，而且每一次都在私域留下审计。**

它零运行时依赖，只用语言内置模块（`cockpit/gateway/src/proxy.ts`，182 行）。
**公网机上少一个包就少一片供应链攻击面**——这条纪律 panel 也遵守。

### 三份编译生成的契约

`cockpit/contract/` 下 `brain-surface.gen.ts` · `board-actions.gen.ts` ·
`mutation-approvals.gen.ts` 三份是从控制中心编译来的，不手写。
**座舱不持任何业务真相**：它显示什么、能点什么、点了要不要确认，
全部来自 [`../2-interfaces/`](../2-interfaces/) 的发布物。

## 二、命令面：给交互中的手那条路

一只手在会话里的入口是十个命令，声明在 `distribution/entrypoints/specs/`：

| 命令 | 干什么 |
|---|---|
| `/ask` | 落地之前先推敲：这个要求合不合理、时机对不对 |
| `/do` | 把一句意图放大成结构：要不要建活、怎么拆 |
| `/next` | 把当前需要人的事压缩成可决项 |
| `/result` | 用人自己的话讲清一件事到底发生了什么 |
| `/learn` | 把这次值得复利的东西分流沉淀 |
| `/work` `/team` `/project` `/ocgoal` | 四个域的前门 |
| `/brain` | 把自然语言问题交给常驻 agent |

**切分方式是按方向，不是按域**：`/ask` 与 `/result` 是**编译**方向（把模糊的想法或
已发生的事编译成人能判断的东西），`/do` 与 `/next` 是**收敛**方向（把意图变成结构、
把一堆状态压成一个可决项）。四个域前门是这两列之外的直接入口。

`/result` 有一条特别的约束：**链路上其余每一份摘要的接收者都是 agent，只有它是写给人的**。
所以它按人当初写下的关注点逐条给判定，用词必须用人自己的原词。

## 三、Runner：给自动执行那条路

[Runner](../glossary.md#runner)（`runner/`）是**不绑定具体手**的执行器（`runner/README.md`）。它是控制中心的拉取式消费者，
**不拥有任何业务真相**，装完默认关闭。

一次自动执行：

```
Brain MCP（有待办）
   │  supervisor 轮询并领租约        runner/oc_runner/supervisor.py:17
   ▼
work_lease 表裁决谁拿到              brain-mcp/kernel/oc_store.py:103
   │  为这张卡开一个隔离工作区        runner/oc_runner/workspace.py:17
   ▼
按驱动跑一只手                        runner/oc_runner/driver.py:10
   │  需要人点头时挂起                runner/oc_runner/hitl.py:27
   ▼
结果经 Brain 写回
```

四条纪律，每条对应一类真实故障：

- **只有 supervisor 轮询和领取**，worker 线程不碰——否则多线程会抢同一张卡。
- **每张卡一个隔离的工作区**，默认是独立的 git 工作树——否则两件并行的活会互相污染。
- **工具策略按卡下发**（`runner/oc_runner/tool_policy.py:15`）——一张卡能用什么工具，
  由派卡时决定，不由执行时的手自己决定。
- **需要 [approval](../glossary.md#approval) 时挂起并可冷恢复**——机器重启不该让一件等确认的活消失。

## 换一只手要改什么

**加一个驱动，别的都不动。** `runner/oc_runner/drivers/` 下现有 `hermes_acp.py`、
`gateway_acp.py`、`process_json.py`；本地命令行的手另有各自的通道，
**默认关闭，直到那台机器显式打开**。

之所以只改一处，是因为手的痕迹在上游全被挡住了：公民不知道自己会被谁调用
（[`../1-citizens/`](../1-citizens/)），接口层不许携带 endpoint 与路径
（[`../2-interfaces/`](../2-interfaces/)），会话包与 provider 无关。
**可替换性不是某一层的功能，是每一层都拒绝知道下游是谁的结果。**
