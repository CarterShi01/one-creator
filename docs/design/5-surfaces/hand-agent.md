---
doc: design
title: "命令面 — 给交互中的手那条路"
status: current
canon_ref: surfaces
owns: ["distribution/entrypoints"]
summary: "一只手在会话里的入口是十个命令，按方向切分：/ask /result 编译，/do /next 收敛；换一只手只需要加一个 Runner 驱动，因为手的痕迹在上游全被挡住了。"
last_reconciled: "2026-08-17"
---

# 命令面

## 它解决什么问题

一只交互中的手（Claude Code、Codex……）需要一组稳定的入口来触达系统，而这些入口不能
each 各自定义——不然每个 agent 生态都要重新学一遍怎么跟系统打交道。命令面把入口收敛成
一组声明，[分发](../4-distribution/distribution.md)负责把它装进各个生态。

## 十个命令，按方向切分

一只手在会话里的入口是十个命令，声明在 `distribution/entrypoints/specs/`，加载器在
`distribution/entrypoints/loader.py`，形状由 `distribution/entrypoints/entrypoint.schema.json`
约束：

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

常驻成本怎么随命令数增长而不失控，见 [`progressive-disclosure.md`](progressive-disclosure.md)。

## 换一只手要改什么

**加一个驱动，别的都不动。** [Runner](../glossary.md#runner)（见 [`runner.md`](runner.md)）的
`runner/oc_runner/drivers/hermes_acp.py` 是现有驱动之一，另有 `gateway_acp.py`、
`process_json.py`；本地命令行的手另有各自的通道，**默认关闭，直到那台机器显式打开**。

之所以只改一处，是因为手的痕迹在上游全被挡住了：公民不知道自己会被谁调用
（[`../2-citizens/`](../2-citizens/)），接口层不许携带 endpoint 与路径
（[`../3-control/`](../3-control/)），会话包与 provider 无关。
**可替换性不是某一层的功能，是每一层都拒绝知道下游是谁的结果。**

## 它不拥有什么

命令面不持任何业务真相，也不做批准判断——一个命令弹出的选项、要不要人确认，
全部来自控制中心的发布物（同 [Cockpit](../glossary.md#cockpit)，见 [`cockpit.md`](cockpit.md)，
的边界）。它也不管命令背后
具体由哪只手执行：那是 [Runner](runner.md) 或交互式手自己的事，命令面只声明入口的形状。
