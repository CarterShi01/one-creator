---
doc: design
title: "/result — agent→人 的编译后端:按人当初的关注点为轴 · 四态闭集 · 词汇约束换黑盒授权"
status: current
summary: "链路上每一份摘要的接收者都是 agent,人是在偷听;/result 是唯一一份写给人的:以人当初写下的关注点为轴逐条给 met/shifted/broken/new 四态判定,其余黑盒;听得懂靠词汇约束(主语必须是用户原词)而非祈使;broken 上浮成 /next 第 5 类,是问错问题在执行期唯一的现形机会"
canon: result-command
adrs: ["0095", "0093", "0094"]
last_reconciled: "2026-08-08"
---

# `/result`

> **本章 = `/result` 这条命令的单一真相源。** 命令面里的位置见
> [`command-surface.md`](command-surface.md);台账字段见
> [`workitem-execution.md`](workitem-execution.md) §2.5;决策档在
> [ADR 0095](../adr/0095-context-compiler-ask-result-front-and-back-end.md)。

## 0. 它解决什么

治的是四个问题里的 **2.2:人的理解力/知识面有限。**

⚠️ **这不是 2.1(带宽)的延伸。** 两者是不同的病:

> **带宽问题 =「我该看哪几条」(筛选)。理解问题 =「我看了,但我心里那张图没变」(翻译 + 累积)。**

筛选做到极致,输出仍然是**一串互不相关的原子事实**:读完 20 条 done,你知道发生了 20 件事,
但对这个系统的理解没有前进一格。

## 1. 病灶:链路上没有一份摘要是写给人的

| 摘要 | 接收者 |
|---|---|
| `work_signal(done, result)` | bridge / 下游卡 |
| Hermes `handoff_summary` | 下一张卡的 worker(原话:*"what a fresh worker will read with no other context"*) |
| `work_report(discovery)` | 看板 / 别的活 |
| board-feedback hook | **模型的下一轮 prompt** |

**一份都不是写给人的。** 人现在读到的一切,都是从 agent-to-agent 信道上**偷听**来的 ——
听不懂是结构性的,不是摘要写得不好。

MCP `annotations.audience: ["user" | "assistant"]` 早已登记在 `context-plane.md` §5 的
「不自造清单」里,但**从没用在回写上**。`/result` 是那一栏第一次被使用。

## 2. 核心:理解靠同一张表被反复更新

> **理解不是靠更好的摘要产生的,是靠同一张表被反复更新产生的。**

人脑理解一个系统靠的是**同一个模型被增量修正**,不是读 N 篇独立的好报告。
现在跟不上的根因是:**每张卡都在讲一个新故事,而不是在更新同一个故事。**

所以 `/result` 的本体不是"更好的完成通知",是**一份常驻的、只被增量修改的对象** ——
`workitem.ledger[]`。

## 3. 关注点从哪来 —— `/ask` 与 `/result` 是同一根管子的两端

工程上最难的一问:agent 怎么知道人关注什么?三个错答案:让模型猜(每张卡猜得不一样,
不可累积)、让人每次填(摩擦,不会填)、用全局偏好档(太粗)。

**正确答案:开工时人已经说过了。**

```
/ask 列出的关注点  →  /do 写进 WorkItem  →  /result 逐条汇报的就是那张表
     ask.premises / ask.not_this / success_criteria / constraints
```

没有 `/ask`,`/result` 只能猜;有了 `/ask`,它是免费的。粗一点也能跑 —— 关注点先从既有
`success_criteria`/`constraints` 来。

## 4. 四态闭集

| | 含义 | 去向 |
|---|---|---|
| `met` | 这条成立了(一句人话 + 证据指针) | 静默累积 |
| `shifted` | 还成立,但**代价/形状变了** | **信息量最高**;`/next` 时展开 |
| `broken` | 被现实推翻了 | **`/next` 第 5 类,必须打断人** |
| `new` | 干活中冒出来、当初没想到的关注点 | 静默累积;收单时重点看 |

其余一切 = **黑盒**,不汇报(要看去 cockpit / Hermes WebUI)。

- **闭集**与座舱放行四动作同纪律:**读第二次就不必再读格式**,全部认知带宽留给内容。
  这是"理解带宽"的直接优化,不是修辞。
- **`shifted` 不许被压成 `met`** ——「做到了,但比预想的贵/绕/慢」是最需要知道的一档,
  归进 `met` 等于把唯一有信息量的部分丢掉。
- **`new` 与 `/ask` 的前提清单成对**:事前列前提必然列漏,漏的那些在这里浮上来
  (unknown unknowns 的**事后**捕获口)。

### 4.1 `broken` 是 `/next` 完全没有的第 5 类注意力

现有四类(HITL / 验收打回 / 健康异常 / 人工 ready 卡)**都是「要你动手」**。
`broken` 是 **「你当初的一条判断被现实推翻了」** —— 它不要你动手,**它要你改主意**。

这是「一开始就问错了问题」在执行期**唯一的现形机会**,也是 `/ask` 与 `/result` 真正闭环的地方。
它排在 HITL 之后、健康异常之前:不阻塞执行,但会让后面的活白做。

人的三条路(`/next` 里给,不替他选):ack(`workitem_ledger(ack=[…])`,**只是"我看过了",
不是"问题解决了"**)/ 改活(`workitem_update`)/ 不做了(`workitem_abandon`/`cancel`)。

## 5. "听得懂"靠词汇约束,不靠祈使

「请用人话」是祈使,没有牙齿。结构解只有一条:

> **每一条的主语必须是人当初写下的那条的原词;agent 只能在后面补"因为 / 代价是"。**

```
✗  重构了 auth middleware,抽出 TokenVerifier,新增 3 个测试
✓  「登录不能变慢」 ✓ 仍成立 — 实测多 4ms(你给的上限 50ms)
```

第二种不需要知道 TokenVerifier 是什么。**黑盒授权是靠"只准用你的词"实现的,
不是靠"讲简单点"。** 实现层名词(类名/文件名/库名)**只允许出现在 `evidence_ref` 里**。

**部分可机检**:台账条目必须 `ref` 锚定意图里的既有条目
(`success:<i>` / `constraint:<i>` / `premise:<i>` / `not_this:<i>`,或字面量 `new`);
**孤儿条目会被拒** —— 那正是本命令要消灭的东西:一段讲 agent 干了什么、
而不是讲人在意什么的流水。

## 6. 写路与派生读

| | |
|---|---|
| 写 | `workitem_ledger(workitem_ref, expected_revision, entries=…, card_ref=…)`;**只追加**,同条重放幂等 |
| ack | 同一个工具的 `ack=[…]`;**只有 `broken` 能 ack**,其余报错而不是静默跳过 |
| 读 | `workitem_get` 返回的 `concerns`(关注点 × **最新**判定)与 `open_broken` |

**台账只追加、不改既有条目**:同一条关注点可以先 `shifted` 后 `broken`,两条都留着 ——
"它是怎么一步步变坏的"正是人补上理解的那部分。要"当前怎样"取 `concern_table()`
(按 `at` 取每个 ref 的末条)。**表是视图,台账是真相。**

`ledger` 刻意**不在 `UPDATE_FIELDS`** —— 让它走 patch 等于允许一次 patch 覆盖整段历史,
与 `planner_ref` 同一条判据。

## 7. 顺带补上的缺口

`context-plane.md` §3.2 第⑤步「关单汇总」此前**没有输入源**,模型只能重读全部卡。
现在读 `shifted` 与 `new` 两档 —— 前者是"做到了但代价变了",后者是"干活才冒出来的",
**恰好是最可能值得留长期的那两类**。`met` 不必问(如期发生的事没有增量),
`broken` 已经在执行期被 `/next` 处理过了。

## 8. 已接受的限制

- **`not_this` / `premises` 会被敷衍**(填成"不做无关的事")。无结构解 —— 与 `context-plane`
  §3.3 已承认的同类问题一致(硬门必然逼出敷衍的 `none`)。校验只能查**存在性**,查不了质量。
  唯一便宜的探测是「反例不得逐字复述正例」(已入形检)。缓解:**反例比正例更容易被人一眼
  看出不对**,这正是它有效的原因。
- **v1 是查询命令,不随 `work_signal` 自动写台账。** 先证明四态闭集真的让人跟得上。
  轴已经定死(按关注点组织),所以即使是重算,每次也对着同一张表算。

## 关键不变量

- **按人当初的关注点为轴组织,不按 agent 做了什么为轴。**
- **每条的主语必须是用户原词**;实现层名词只许进 `evidence_ref`。
- **四态是闭集**,不发明第五种;`shifted` 不许压成 `met`。
- **`ref` 必须锚定**,`verdict=new` ⟺ `ref=new`,孤儿即拒。
- **台账只追加**;`ledger` 不进业务 patch 面。
- **ack 只对 `broken`**,且只表示"我看过了"。
- **这张卡没碰到的条目就不写** —— 勉强攀附的判定比留空更糟。

---
*维护:`/result` 有新取舍就**就地更新本章 + 刷 `last_reconciled`**;命令 prompt 本体在
`distribution/entrypoints/specs/result.md`，本章是它的设计依据，两者不许各说各的。*
