---
id: "0100"
title: "上下文分层改按主体(subject)组织:C0–C3 四层 + 根/枝索引树 + harvest 拆成 compact/promote;tier 降为 (subject, medium) 的派生值"
status: accepted
date: 2026-08-08
deciders: [founder]
tags: [context, layers, subject, index-tree, compaction, promotion, registry, disclosure]
decision: "把上下文的组织轴从**持久度 tier** 换成**主体 subject**,并补上三样旧模型从未表达过的东西。①【定义换根】context 的本体不再是『Hermes 卡内承载能力之外的溢出』(残差定义),而是『**喂给某个用户逻辑计算主体的输入,它无界增长、不断积累、可定期清理或精简**』(主动定义)。本 ADR 全部字段都从这句话的四个子句推出;推不出来的字段仍是死字段(沿用 0086 那把尺)。②【主体四层】`C0 hand-session`(手的一次会话,含 turn 与 card run,**合并**)· `C1 workitem` · `C2 project` · `C3 principal`。主体同时承担两件事 —— 它**消费**这份上下文,且它的**生死界定**这份上下文的生死;`node`(只说消费)与 `anchor`(只说挂靠)各只盖住一半,故取名 `subject`(`宿主` 已被 infra 用作宿主机,`holder` 已被 `work_lease.holder` 占用)。③【C0 是装配点,不是一层】C0 的 payload 由 harness 组装,`truth_owner: federated`;**OC 在 C0 里一个字节都不存**,只有三个投影槽:`slot.catalog`(MCP 工具名 + Skill 名录)· `slot.resident`(`CLAUDE.md` 全文 + `MEMORY.md` 全文)· `slot.recall`(检索命中的 memory 正文)。这推翻了 `context-registry.yaml` 头注那条『tier 0 刻意不入表』—— 不入表 ⟹ 那条上浮边不存在 ⟹ session 的结论永远上不来。④【根/枝索引树】每一层的 context 不是一篇文档,是一棵树:**根**常驻、有 `budget`、只放结论与指针;**枝**按需、无预算、装正文。这是『无界增长』与『固定常驻成本』能同时成立的唯一机制,且它已经在跑三处而从未被命名(harness 对 Skill 就是名字+description、正文不加载;`CLAUDE.md` 四个常驻段刚搬进 `oc-*` skills 只留指针;CLAUDE.md 自己写着『大脑记忆是索引不是仓库……只放指针』)。⑤【`harvest` 一个 token 拆成两个动作】`compact`(层内就地精简,不跨主体)+ `promote`(枝的结论提炼进上一层的根,跨主体)。二者失败模式不同 —— `compact` 失败 = 根变胖(可见、可回滚),`promote` 失败 = 结论**静默丢失**(不可见)—— 混在一个词里就没法分别设闸。`trigger` 收成闭集四值:`budget` · `subject_end` · `periodic` · `manual`,repo 里四种都已真实存在。⑥【`tier` 降为派生值,不再声明】`tier = f(subject, medium)`。这同时解掉旧 tier 3 的歧义 —— 它今天挤着『项目长期记忆』与『跨项目全局记忆』两个不同主体,而 `(project, git-repo) → 2` 与 `(project, memory-center) → 3` 把它们干净分开且数字不变。⑦【`archive`/`curated` 降为推论】`append + compact:never ≡ archive`;`upsert + compact:in-place ≡ curated`。旧词汇全部活下来,依赖它们的既有断言零改动。⑧【`injection` 不引入】它是 `root`/`root_ref` 的推论(根常驻、枝按需),留着就是第二套词汇。⑨【落点归 domain manifest】`carriers[]` 声明在各 domain 的 `domain.yaml`,`context/` 只拥有 schema + 编译器 + ref 语法 + 生命周期规则,产出 `carrier-catalog.yaml`(派生物);`context/core/context-registry.yaml` 从『真相』降为『编译产物』。这与 `team/core/resources.yaml` → `capability-catalog.yaml` 是**同一个模式的第二个实例**,并满足 domain-resource-protocol §9 不变量 10。⑩【兼容红绿门承重】迁移期派生出的 `tier` 必须与存量 `context-registry.yaml` 13 条**逐条相等**,新旧模型同时为真才允许下一步 —— 同 0097『authority ≠ 存储形态』的老套路,零行为变更。"
why: "第一性:0086 的组织轴是从**溢出**推出来的,而溢出是个**残差定义** —— 先有 Hermes 的承载,剩下的才叫 context。这个推导路径本身会漏掉整类东西,而且漏得**系统性、不报错**:(a) 手侧会话那一层被明文『刻意不入表』,可它恰是增长最快、最需要精简的一层,OC 对它零可观测;(b) `CLAUDE.md` / `AGENTS.md` **根本不在册**,因为它们没有溢出来源(是直接声明的输入),而它们是**常驻成本最大的一份 context**,于是这份成本从来没有任何东西看着它;(c) 存储位置被编进了层号(tier2=项目 repo、tier3=脑侧机器),导致同一个主体的两种上下文被劈到两层 —— 0086 的 why 里那句『tier 2/3 差的是 scope 不是持久度,故同属长期』其实已经记下了这个不适,只是当时选择容忍。第二,0086 自己那把尺(『从溢出推不出来的字段就是死字段』)在换根之后**判得更准而不是更松**:本 ADR 的每个字段都能追到定义四子句之一,而 `injection` 这个看似必要的字段正是被这把尺判掉的(它是 root/branch 的推论)。第三,`harvest` 必须拆是**可考证的**,不是审美:`memory-plane.md` §0 明写『关单收割一次都没跑通过』,而 `brain-mcp/usecases/harvest_work.py` 今天只做 metadata summary、**不执行搬运**。一个词同时要求『搬正文』和『改索引』却没说清次序与失败处置,是它跑不通的机械成因之一。第四,根/枝不是新发明而是**追认既成事实**:harness 对 Skill 的处理、`CLAUDE.md` 刚做过的那次瘦身、以及 CLAUDE.md 记忆分层那段『索引不是仓库』,是同一个形态的三次独立出现 —— 一个形态被独立发现三次还没有名字,就是缺一层抽象。第五,把 `carriers[]` 放进 domain manifest 而不是继续长在 `context-registry.yaml` 里,是**照着 team 的前车之鉴走**:`team/core/resources.yaml` 以自己域的资源表起步、最后登记了全系统的能力,domain-resource-protocol §1.3 刺 #1 正在花一轮拆它;而 context registry 今天已经在替 memory/workitem/semantic/hermes 登记别人的东西,走在同一条路上,该协议 §1.3 刺 #6 也已明文预警『context 容易被误当第六个管理域』。第六,`tier` 保留为派生而非删除,是因为 `api.doc_ids(tier=…)` 与 `plane == \"work\" ≡ tier == 1 ∧ form == \"doc\"` 这类断言被 0061/0086 这些 **append-only 的 ADR 正文**引着,改不了;派生 + 红绿门让新模型可以在**零行为变更**的前提下先成立。"
design_refs: ["context-layers", "context-plane"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0086", "0085", "0080", "0095", "0098", "0099", "0069", "0062", "0061", "0021"]
related_to: ["0057", "0081", "0091", "0096", "0097"]
---

# 0100. 上下文分层改按主体(subject)组织

> **一句话(Y-statement)**:在「上下文散在 CLAUDE.md / session / memory / workitem-context / 多文种文档
> 五处、彼此关系说不清」的 context 下,面对「按什么排序才能同时管住无界增长与固定常驻成本」这个问题,
> 我们决定**把组织轴从持久度 tier 换成主体 subject,并补上根/枝索引树与 compact/promote 两个动作**,
> 放弃「继续在 tier 上加档」与「为 CLAUDE.md 单开一套」两条路,以达成**四层四种东西一套模型、
> 常驻成本可算、收割可设闸**,接受**要立一章新 canon、且 0086 的第 ① 条被改写**。

## 为什么 / 取舍

### 换根:从残差定义到主动定义

0086 的轴来自 `context-plane.md` §2.3:**文档 = Hermes 卡内承载能力之外的溢出**。
这句话是对的,但它是**残差**——先有承载,剩下的才叫 context。残差定义的失败模式是
**系统性漏项且不报错**:

| 漏了什么 | 为什么漏 | 后果 |
|---|---|---|
| 手侧会话那一层 | 归 Hermes,判为「不是溢出」 | 明文「刻意不入表」;增长最快的一层零可观测 |
| `CLAUDE.md` / `AGENTS.md` | **没有溢出来源**(是直接声明的输入) | 常驻成本最大的一份 context 不在任何册子里 |
| 主体与介质被混编 | tier2 = 项目 repo、tier3 = 脑侧机器 | 同一主体(project)的两种上下文被劈到两层 |

新的根是**主动定义**:

> context = 喂给某个用户逻辑计算**主体**的输入,它**无界增长**、不断积累、**可定期清理或精简**。

四个子句各推出一组字段,详见 [`context-layers.md`](../design/context-layers.md) §1。
**0086 那把尺没有放松,只是量的东西变了** —— 它反而判掉了看似必要的 `injection`。

### 考虑过的三条路

| 选项 | 为什么不 |
|---|---|
| **在 tier 上加第四档** | 0086 的 why 已经拒过一次同型提案(「差的是 scope 不是持久度」)。加档解决不了 `CLAUDE.md` 不在册,因为那不是档位问题 |
| **为常驻上下文单开一套(CLAUDE.md 治理)** | 会产生第二套词汇,且 `MEMORY.md` 立刻横跨两套 —— 它既是常驻又是跨任务累积 |
| **改按主体组织(选中)** | 一套模型盖住四层;`tier` 作为 `(subject, medium)` 的派生值保持兼容;根/枝是既成事实的追认 |

### 溢出没有作废,它降为一条边

`context-plane.md` §2.2 那四条 Hermes 边界,现在正确的读法是 **C0 的 budget 说明书**;
溢出 ≡ C0 撞 budget 时向 C1 的 `promote`。这是**吸收**,不是推翻。

### `harvest` 必须拆,是可考证的

`memory-plane.md` §0 明写「关单收割**一次都没跑通过**」;
`brain-mcp/usecases/harvest_work.py` 今天只做 metadata summary,**不执行搬运**。
一个 token 同时要求「搬正文」与「改索引」,却没有任何地方说清次序与失败处置。拆开之后:

```
compact  层内就地精简   失败 = 根变胖        可见 · 可回滚
promote  跨层上浮结论   失败 = 结论静默丢失   不可见 ← 这个才需要闸
```

### 根/枝是追认,不是发明

同一形态在三处独立出现过而始终没有名字:harness 对 Skill 只给「名字 + description、正文不加载」;
`CLAUDE.md` 四个常驻段刚搬进 `.claude/skills/oc-*/` 只留四行指针;CLAUDE.md 记忆分层那段自己写着
「大脑记忆是索引不是仓库……只放……以及**指针**」。**一个形态被独立发现三次还没有名字,就是缺一层抽象。**

## 后果

### 好

- **四层四种东西一套模型**:`CLAUDE.md` / session 临时上下文 / `MEMORY.md` / workitem-context / 多文种文档,零例外字段(登记表见 `context-layers.md` §6)。
- **常驻成本第一次可算**:= C0 三个槽的字节和。今天这个数算不出来。
- **收割可设闸**:主体终结 ⟹ 必须命中一条 `promote_to` 或 `evict`,否则判孤儿。这把「关单即汇总」从纪律变成机器闸。
- **旧 tier 3 的歧义消失**,而 tier 数字不变。
- **顺带一条纪律**:harness 已在 payload 里投 `gitStatus`,OC 不得在 `slot.resident` 里重复投 repo 状态 —— 今天没有任何东西在看这件事。

### 坏 / 代价

- **新增一章 canon**(`context-layers`),`docs/design/` 里 context 这一面从此有两章。边界由新章 §9 明写,`context-plane.md` 加了交接 banner。
- **0086 第 ① 条被改写**(持久度三档 → 主体四层 + tier 派生),`context-registry.yaml` 头注那条「tier 0 刻意不入表」被推翻。0086 的 ②⑤⑥⑦⑧⑨⑩ **不受影响**,故不整体 supersede。
- **C0 登记后,OC 要为一层自己不拥有的东西维护声明**(`truth_owner: federated`)。这是为了让跨界的上浮边可表达,代价是接受一份「登记了但管不着」的条目。

### 明确不做

- **不给 `area` / `goal` 设 subject** —— 它们只有注意力声明(`goal/core/*.yaml`),不积累正文,不满足定义里「无界增长」那一句。要加必须先证明它有无界积累的正文(出生控制)。
- **不给 `budget` 设 CI 门**(创始人裁决 2026-08-08):可读出、可审计,但不拦每一次改 `CLAUDE.md`。
- **不把 `record` / `session` / `usage` 收进 carrier 名册** —— `record` 是指向 carrier 的 metadata 索引(正文在别处,domain-resource-protocol §4.10),后两者是控制面与观测派生。
- **不在本轮切分 C3 的「人 / agent」两带**(创始人裁决:先按 principal)。`USER.md` 与 agent 记忆的写权相反(ADR 0021 红线),这条迟早要回来。

### 章节改动(= `design_refs`)

- **新增** [`docs/design/context-layers.md`](../design/context-layers.md)(canon `context-layers`)。
- **改** [`docs/design/context-plane.md`](../design/context-plane.md):加交接 banner,声明 §2.3 / §2.4 / §3 移交;
  **§1 / §4 / §5 继续有效且与之正交,未被取代**。章节号一律不动 —— 它们被
  `context-registry.yaml` 头注、`memory-plane.md`、`storage-plane.md` 与若干 append-only 的 ADR 按号引用,
  搬动 = 成批锚点失效(同 `context-plane.md` §7 对 `idp-standards-layer.md` 的处置)。

### 后续动作

落地路径见 [`docs/briefs/context-layers-spec-and-plan.md`](../briefs/context-layers-spec-and-plan.md)。
**M1 的红绿门(派生 `tier` 逐条等于存量值)不过,后续一步都不许开工。**

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`;本文过期会被加历史 banner。
