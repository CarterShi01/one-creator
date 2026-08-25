---
doc: design
title: "上下文编译 — 把无界的现场裁成刚好够用的一份"
status: current
canon_ref: control
summary: "每个宿主内部的 context 是它的一个 child Role：一个统一的编译引擎按接收者与预算把宿主声明的现场编成一份有界的 ContextPack。上下文没有全局表，也没有第二份正文——它永远是即时编译的产物。"
last_reconciled: "2026-08-25"
---

# 上下文编译

术语：[Host](../glossary.md#host) · [Capability](../glossary.md#capability) ·
[Module](../glossary.md#module) · [Application](../glossary.md#application)

## 它解决什么问题

一只 agent 开始干活前需要知道现场：这件事要什么、之前发生过什么、相关的记忆和文件在哪。
**这份现场天然无界**，而接收者的吸收能力有界：给多了捞不到真正的意图，给少了会跑偏。

所以上下文不能是"把相关的都塞进去"，必须是**一次编译**：给定接收者和预算，产出刚好够用的那份。

## 上下文不是一个公民

这是这一节最容易搞错的地方：**没有一个叫 Context 的东西拥有上下文正文**。

正文一直住在各自的所有者那里——Memory 的记忆、
[Work Unit](../glossary.md#work-unit) 里这一期的文档、[Project](../glossary.md#project) 仓里的代码。
上下文编译**引用**它们，不复制它们。

建一个 Context 公民去保存上下文，立刻就有第二份正文，然后就要回答哪份是对的。
**引用而不吞并**，这个问题就不存在。ref 必须是稳定 URI、不许是物理路径，这条纪律在
`ContextSource` 值对象的构造处焊死（`oc_app/platform/invocation/context_pack.py`）——一条越界的 ref
根本进不了 pack。

## context 是宿主内部的一个 child Role

能作为上下文宿主的是 [Goal](../glossary.md#goal)、Project、[WorkItem](../glossary.md#workitem)。
**每个宿主 Capability 内的 context 是自己的 child Role**（`goal/context`、
`project/context`、`workitem/context`），声明放在对应的 `capabilities/<domain>/context_role.py`；
它自成一簇工具，与宿主的业务工具分簇。

这个 child Role 里最多两样工具：

| 工具 | 是什么 |
|---|---|
| 读（`<domain>-context`，`read_only`） | 把这个宿主实例的现场编成一份有界 pack |
| 写（`update-<domain>-context`） | 在**宿主 revision** 的 CAS 下改这份 context 配置 |

**为什么是 child Role 而不是 Tool 或 Skill。** 一簇需要与兄弟工具隔离的方法，按 Contexture 的
判据就是一个 child Role；而"编一份 pack"是框架能确定性执行并返回结果的动作，所以读侧是
`read_only` Tool 而不是 Skill（Skill 是模型照做、不返回结果的）。整簇合起来是"管理这个宿主
内部现场"这一个责任边界。

**每个 owner Module 各自声明自己的现场。** “一个工作项的现场”和“一个目标的现场”根本不是同一批东西
（WorkItem 是自己 + work-unit + project + goals + cards；Goal 是 area + projects + workitems +
memory），所以每个域在自己的 use case 里声明（`compile_goal_context`
`oc_app/modules/goal/application/context.py`），压成一张全局表只会让两边都不准。

## 三层：配置、声明、编译

一个宿主内部的 context 分三层，各归各位：

```text
A 实例配置   <Host>.context: ContextConfig    落盘，只存这个实例的差异（策略档 + bindings）
                                             无独立 revision，CAS 寄生宿主
B 类型声明   compile_<domain>_context(...)     这一种宿主的现场由哪些 source/sink/channel 构成
                                             各公民各自实现
C 编译机械   compile_pack + validate_host        budget 裁剪 · host 继承 · 一份稳定 kernel/platform 实现
```

- **A 落盘的只有 `ContextConfig`**（`oc_app/kernel/context.py`）——一份配置，不是编译好的结果；
  本次接收者和预算是 Application query 参数，**不落盘**。
- **C 只有一份机械规则**：预算裁剪在 `platform/invocation/context_pack.py`，继承闭集在
  `kernel/context.py`；每个 Module Application 只声明自己的 inventory。

## 编译

读工具把三样东西合成一份 pack：

```
ContextConfig（宿主持久化的配置）
      +
receiver / budget（本次读取参数）
      ↓  compile_<domain>_context → compile_pack
ContextPack（一份有界的、纯 JSON 的包：guide + inventory + instructions）
      ↓  会话装配时包一层
SessionEnvelope（与 provider 无关的会话边界）
```

两处收口，各只有一份实现：

- **预算上限**：`compile_pack`（`oc_app/platform/invocation/context_pack.py`）把预算硬夹到
  `CONTEXT_BUDGET_CEILING`（默认上限 64，默认预算 12）——
  **调用方给多大都不作数**。这是"有界"的收口：如果预算能由调用方随便设，"有界"就只是个说法。
- **继承边界**：`validate_host`（`oc_app/kernel/context.py`）按一张中央表
  `HOST_INHERITANCE` 判定——Goal 只能继承 `project`、
  Project 只能继承 `goals`、WorkItem 能继承 `project` 与 `goals`。规则住一处，不在各域各写一遍。

## 渐进披露：入口 push，正文 pull

pack 是**入口**，不是正文（见 [`../5-surfaces/progressive-disclosure.md`](../5-surfaces/progressive-disclosure.md)）：

- **push**：读工具一次编出有界的 `inventory`（每条 source 带 `purpose` 与 `when_to_read`），随
  SessionEnvelope 注入——"这件事你能读这几样，先读必读的"。
- **pull**：agent 真要看正文时，拿 inventory 里的 ref（如 `work://…`、`memory://…`）经 MCP
  Resource 按需拉回。字节层面的预算与读面共用同一套，"一次给多少"在两处是同一个答案。

## 会话边界与 provider 无关

`SessionEnvelope`（`session_envelope`，`oc_app/platform/invocation/context_pack.py`）里只有三样：主体的投影、
编译好的 pack、运行策略。**没有任何一只[手](../glossary.md#hand)的痕迹**——同一个 envelope 给三只手
都成立，这正是手可替换的落点。

## 沉淀

一次工作结束时，编译时引用过的东西不会自动变成长期记忆。**沉淀是显式的**：
项目/全局长期结论调用 `memory/append`，单期正文调用 `memory/doc-write` 并走 WorkItem/Project 作用域
（见 [`../2-citizens/memory.md`](../2-citizens/memory.md)）。

**编译是读，沉淀是写，两者不共用通道。** 如果编译顺手就把看过的东西存下来，
长期记忆会被过程噪音淹掉——而它恰恰是最需要精选的那一层。
