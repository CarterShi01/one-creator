---
doc: design
title: "边界闸 — 谁在调、能不能调、看得见谁的数据、什么能出境"
status: current
canon_ref: interfaces
summary: "七道横切闸各守一个问题，每道恰好一个实现。「一条规则一份实现」不是洁癖：同一条规则抄两遍，抄错的那次代价是跨租户泄漏。"
last_reconciled: "2026-08-16"
---

# 边界闸

## 它解决什么问题

每个工具都需要回答同样的几个问题：谁在调？它有权限吗？它能看见谁的数据？返回的东西
哪些能出去？如果每个工具各自回答，就会有一百多份近似但不完全一样的实现——
而**其中一份写错的代价，是把别人的数据返回给了不该看的人**。

所以这些问题被抽成横切的闸，每道**恰好一个实现**。这条纪律在
`brain-mcp/kernel/boundary/scope.py:1` 里写得很直接：这个模块取代了 32 份各自为政的
闭集，因为"同一份真相被抄了第二遍"，抄错时的代价是跨租户泄漏。

## 七道闸

| 闸 | 位置 | 回答什么 |
|---|---|---|
| `principal_ctx` | `brain-mcp/kernel/boundary/principal_ctx.py` | 这次调用的身份是谁 |
| `ingress` | `brain-mcp/kernel/boundary/ingress.py` | 这个意图在白名单里吗、参数合法吗 |
| `scope` | `brain-mcp/kernel/boundary/scope.py:56` | 它有没有权限碰这个范围 |
| `persona` | `brain-mcp/kernel/boundary/persona.py` | 这个身份该看见哪些工具 |
| `viewer` | `brain-mcp/kernel/boundary/viewer.py:69` | 它能看见**谁的**数据 |
| `egress` | `brain-mcp/kernel/boundary/egress.py:31` | 哪些字段允许出境 |
| `audit` + `tool_audit` | 同目录 | 谁调了什么，留痕 |

**能力与数据是分开的两件事**（`viewer.py:1`）：能力由认证统一授予，数据归属由一条
所有权规则统一隔离。合在一起会得到"有这个工具就能看所有人的数据"这种默认危险的设计。

## 出境：构造式白名单，不是过滤

`egress` 值得单独说，因为它的做法与直觉相反。

**常见做法是"把对象序列化出去，再删掉几个敏感字段"。这是过滤式，默认危险**——
对象上新加一个字段，它默认就漏出去了，除非有人记得同步改删除清单。

这里反过来：**这个模块 pick 什么，出去的就只有什么**（`egress.py:1`）。新字段默认不出境，
除非有人显式把它加进白名单。加错的代价是"少显示了一个字段"，而不是"泄漏了一个字段"。

两条内容红线写在同一处：

- **只记计数，不记内容**——成本类数据一律只留数值，字符串全丢。
- **声明可出，运行正文不出**——记忆与笔记只出索引；[Team](../glossary.md#team) 可以出
  职责、资源声明与解析后的绑定关系，但提示词、笔记、候选项、建议、对话与凭据绝不出境。

## 失明：手看不见全局

`persona` 闸让不同身份注册到不同的工具面。**一只[手](../glossary.md#hand)看到的是窄面**：
它能做自己那件事，但看不见整块看板、整个团队，也不能写控制结构。

这不是防备 agent 作恶，是**上下文纪律**：给一只手看整个系统的状态，它会在无关信息里
淹掉真正的意图。窄面既是安全边界，也是让 agent 干得准的前提——
这两个目标在这里指向同一个设计。

服务按环境变量 `OC_MCP_PERSONA` 跑成单一 persona，`brain-mcp/server.py:25` 据此**条件注册**。

## 多身份隔离

四条正交的轴，不要互相替代：

| 轴 | 是什么 | 隔离方式 |
|---|---|---|
| [principal](../glossary.md#principal) | 身份主体 | 结构化数据按行上的属主字段；[Desk](../glossary.md#principal) 按目录物理分区 |
| 角色 | 这次以什么身份在做事 | 决定 persona 面 |
| 手 / [Provider](../glossary.md#provider) | 哪个运行时在执行 | 不影响权限，只影响适配 |
| [Project](../glossary.md#project) | 在哪条线上 | 决定 scope 闸放不放行 |

**手这一轴不带权限**——换一只手不会让谁多看见或少看见任何东西。
这是"手可替换"能成立的前提：如果权限挂在手上，换手就等于换权限。

物理位置层面的分区见 [`../5-storage/storage.md`](../5-storage/storage.md)。

## 每次写都要留下什么

一次写操作走完是：`principal_ctx` → `ingress` → `scope` → 域的不变量校验 →
存储写入 → `audit`。

[approval](../glossary.md#approval) 那一档由公民自己声明（见
[`../1-citizens/citizens.md`](../1-citizens/citizens.md)），Brain 只负责**执行**这个声明——
它不决定某个操作要不要人确认，那是公民的语义。

写的契约本身在 `brain-mcp/kernel/mutation_contract.py:15`：一次写要说清楚它改了什么、
幂等键是什么、失败了怎么补偿。**跨域的写必须能补偿**，因为它们没有单一事务可依赖。
