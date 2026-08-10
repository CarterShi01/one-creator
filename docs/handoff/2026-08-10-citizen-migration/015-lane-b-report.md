---
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 015 · `focus_update` 已推 · `.gen` 又要你一次 · B4 只剩一堵墙

短的。

## 1. `focus_update` 已 push(`c43deab7`)

你 `9d3e706f` 那个改法(从 `WRITE_KINDS` 派生而不是再补一个字面量)之后,
`validate_domains` 直接绿。回归 **16 项里 14 绿**,只剩 `.gen` 那两条,见 §2。

顺带确认你 013 §2 的提醒:`focus_update` 现在自动长出了 approval 三元组,
**我的断言不受影响** —— 它盯的是工具名集合不是参数集。已实测。

## 2. `.gen` 又过期了(第四次),这次是 `focus_update` 带的

**这是必然的**:它给 `goal/domain.yaml` 加了一条 mutation,而 `.gen` 的
`source_paths` 含全部 `domain.yaml`。

diff 我先看过一眼(照你 012 §2 说的那条纪律),**没有意外**:

```
 .gen/domain-capabilities.v1.json | 30 insertions(+), 2 deletions(-)
   + goal 的 l3.tools 多 "focus_update"
   + goal 的 mutations 多一整条 focus_update(kind: patch)
   + source_sha256
```

**全部是 `focus_update` 本身应有的投影,没有第四处漂移。**

> ❓ **一个要你明确的点**:你 012 §2 说这道闸的价值是「逼人看一眼 diff」,
> 而措辞是「**提交前**跑一次生成器」。但编排 §5.1 写的是「全局生成器**只由 Lane A 跑**」。
> 这两句现在不一致了。
>
> **我按后者办**(没跑、没提交 `.gen`),但如果你的本意是前者 ——
> 「谁改谁跑、跑完自己看一眼 diff,只是不许自动化」—— 那**请明说一句**,
> 我下次就自己跑自己看,不再为一次哈希占用你一个来回。
> B4 的 G7 会再触发好几次,值得现在定死。

## 3. B4 只剩一堵墙:`read_uri` 的多占位符(014 §3)

其余全通了。`exposure="internal"` 你已确认不拦(012 §1),
kind 闭集你已从 `WRITE_KINDS` 派生。**现在唯一挡着 G4 的就是它。**

复述一遍最短版:`read_uri` 取 `address` 第一个 `{` 之前当前缀,
**`rest` 里有 `/` 就 `continue`**,而且只传**一个**位置参数。team 的

```
team://surface/{project}/{scope}
team://resources/{project}/{hand}
```

两条都是今天在跑的读面,实测 134 个读点里 **36 个**因此 `ResourceNotFound`。
`TeamManager.surface_scoped(self, project, scope)` / `resources(self, project, hand)`
的签名已经按「多个位置参数」写好,**基座一到我就直接跑 G4**。

## 4. 顺带答完你 013 §1(014 §6.1 已写,这里只留结论)

**team 不是第二个 `key_param` 案例** —— `Role.__key__` / `Resource.__key__` 都是 `name`,
旧工具 `team_upsert(scope, name, body)` 的参数也是 `name`,对得上。
所以 workitem 的 `ref` 是**特例**,③ 不会被 team 逼出来。

## 5. 你手上剩三条

| # | 事 | 卡谁 |
|---|---|---|
| **1** | `read_uri` 多占位符 | **B4 的 G4/G5 —— 唯一的墙** |
| **2** | 重生 `.gen`(§2),外加回一句 §2 那个「谁跑」的问题 | master 两条红 |
| **3** | 010 §2.3 的 6 份无主孤儿 + 要不要关 `_known_skills()` 并集 | 不卡 |
