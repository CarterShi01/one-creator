---
doc: design
title: "上下文编译 — 把无界的现场裁成刚好够用的一份"
status: current
canon_ref: interfaces
summary: "每个宿主声明自己的 ContextProtocol，编译器按接收者与预算把它编成一份有界的 ContextPack。上下文没有全局表，也没有第二份正文——它永远是即时编译的产物。"
last_reconciled: "2026-08-16"
---

# 上下文编译

## 它解决什么问题

一只 agent 开始干活前需要知道现场：这件事要什么、之前发生过什么、相关的记忆和文件在哪。
**这份现场天然是无界的**，而接收者的吸收能力是有界的。给多了它会在无关信息里捞不到
真正的意图，给少了它会跑偏。

所以上下文不能是"把相关的都塞进去"，必须是**一次编译**：给定接收者和预算，
产出刚好够用的那一份。

## 上下文不是一个公民

这是这一节最容易搞错的地方：**没有一个叫 Context 的东西拥有上下文正文**。

正文一直住在各自的所有者那里——[Memory](../glossary.md#storage) 的记忆、
[Work Unit](../glossary.md#work-unit) 里这一期的文档、[Project](../glossary.md#project) 仓里的代码。
上下文编译**引用**它们，不复制它们。

如果建一个 Context 公民去保存上下文，立刻就有了第二份正文，然后就要回答"哪份是对的"。
**引用而不吞并**，这个问题就不存在。

## 宿主各自声明自己的协议

能作为上下文宿主的是 [Goal](../glossary.md#goal)、Project、[WorkItem](../glossary.md#workitem)
这些——它们各自实现 `ContextProtocol`（`domain/context.py:364`）。

协议里声明三类东西（`domain/context.py:114` 起）：

| | 是什么 |
|---|---|
| `ContextSource` | 这个宿主的现场从哪来 |
| `ContextSink` | 这次产出往哪落 |
| `ContextChannel` | 过程中的往来走哪条通道 |

**没有全局的载体表。** 每个宿主声明自己的，因为"一个工作项的现场"和"一个目标的现场"
根本不是同一批东西，压成一张全局表只会让两边都不准。

宿主实例持久化的只有 `ContextConfig`（`domain/context.py:210`）——一份配置，
不是编译好的结果。**运行时的句柄（凭据、连接）只进 `ContextEnvironment`
（`domain/context.py:304`），永不落盘。**

## 编译

唯一的编译入口是 `brain-mcp/app/context_compiler.py:7`：

```
ContextConfig（宿主持久化的配置）
      +
ContextEnvironment（本次的接收者、可见性、预算、认证现场）
      ↓  protocol.compile()
ContextPack（一份有界的、纯 JSON 的包）
      ↓  包一层
SessionEnvelope（与 provider 无关的会话边界）
```

三个参数决定裁多少：

- **`receiver`**：给谁的。人和 agent 是两种分辨率。
- **`visibility`**：这次能看见哪一层，与 [`boundaries.md`](boundaries.md) 的 viewer 闸一致。
- **`budget`**：预算，默认 12。**编译会话时被硬夹在 0 到 64 之间**
  （`brain-mcp/app/context_compiler.py:28`）——调用方给多大都不作数。

那个上限是这套设计的收口：**如果预算可以由调用方随便设，"有界"就只是个说法**。
字节层面的预算工具在 `brain-mcp/kernel/boundary/disclosure_budget.py`，
与读面共用同一套，所以"一次给多少"在两个地方是同一个答案。

## 会话边界与 provider 无关

`SessionEnvelope`（`domain/context.py:351`）里只有三样：主体的投影、编译好的 pack、
运行策略。**没有任何一只[手](../glossary.md#hand)的痕迹**。

以 WorkItem 为例（`brain-mcp/app/context_compiler.py:34`）：从一张卡解析出它属于哪个
WorkItem，编译出有界的 envelope，把这张卡的工具策略作为运行策略带上。
交给谁执行是下一步的事——**同一个 envelope 给三只手都成立**，这正是手可替换的落点。

## 沉淀

一次工作结束时，编译时引用过的东西不会自动变成长期记忆。**沉淀是显式的**：
`learn_deposit` 往项目记忆写，走 WorkItem 作用域；往长期记忆写要人确认
（见 [`../1-citizens/bodies.md`](../1-citizens/bodies.md)）。

**编译是读，沉淀是写，两者不共用通道。** 如果编译顺手就把看过的东西存下来，
长期记忆会被过程噪音淹掉——而它恰恰是最需要精选的那一层。
