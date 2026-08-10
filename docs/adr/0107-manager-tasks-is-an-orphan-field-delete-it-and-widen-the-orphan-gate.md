---
id: "0107"
title: "`manager.tasks` 是孤儿字段:删掉它,并把孤儿闸扩到 `domain-manifest.schema.json`"
status: accepted
date: 2026-08-10
deciders: [founder]
tags: [manifest, declaration, orphan-field, citizen-migration, disclosure]
decision: "①【删字段】从 `domain/core/domain-manifest.schema.json` 的 `manager` 块删掉 `tasks`,并从七份 `domain.yaml`(现在是六份 `manager.py` 的 `manifest={}` 残留槽 + 一份手写)删掉对应声明 —— 它**全仓零消费者**。②【不定闭集】编排 §3 欠账 #5 原本要求「给 `tasks` 定一个闭集」,本裁决**否掉那个方向**:给一个没人读的字段定闭集,只是把一句假话说得更精确。③【留住那个真的】活的消费者是 `manager.profile_ask.tasks`(`disclosure_catalog._management_profile_specs()` → `profile_ask.MANAGEMENT_TASKS`),它**只在 infra 启用**、值是 `[\"manage\"]` —— 那个不动。④【补闸】`selftest_orphan_fields` 的 `SCHEMAS` 加上 `domain/core/domain-manifest.schema.json`;它此前只扫 infra 三份 + project 一份,所以七份 manifest 里最中心的那份 schema **从来没被孤儿闸看过**。⑤【分车道落地】lane-a 删自己的三个(project/workitem/architecture)+ schema + 闸;team/infra/context/goal 四个的 `manifest={}` 残留槽归 lane-b,经交接槽转达。"
why: "第一性:ADR 0103 之后 manifest 是**派生真相源** —— 它流进 `.gen/domain-capabilities.v1.json`,再流进 disclosure / persona / 座舱。一条没有消费者的字段在这条链上不是无害的冗余,它是**一句等着被下游当真的话**:goal 迁移当天抓到过 `validate_after` 只登记一道闸而实际跑两道,ADR 0104 抓到过 infra 声称 `mutate` 而 `mutations: []` —— 两次都是同一个形状,而 `manager.tasks` 是它的极端版本(不是某一处说错,是整个字段没有对照物)。机械证据三条:①【零消费者】全仓搜 `tasks` 排除 workflow 的 `tasks:` 与 `profile_ask.tasks` 之后,只剩七份 manifest 的**声明**与 `gen-domain-capabilities.py:67` 的**转录**,没有任何一处读它做判断;活的那条链是 `disclosure_catalog.py:97` 的 `ask.get(\"tasks\")` —— 读的是 `profile_ask` 子块,不是顶层。②【五种词汇】七个域用了两套互不相交的词汇:六个用 `review/propose/mutate/validate/materialize`(+infra 的 `doctor`),workitem 用 `intake/update/accept/abandon/audit`。后者根本不是「manager 能做什么」,是**它自己 mutation 的名字**,而那份名单 ADR 0103 之后已经由 `mutations[]` 从类反射出来 —— 同一个事实两处声明,其中一处是手抄。③【六份是复制粘贴】六个域的四个动词逐字相同,而它们的能力显然不同(architecture 零写口、goal 有两个 typed 写、team 有门面 + 两个 internal 写)。一个对六个不同对象给出相同答案的字段,不承载信息。第二,为什么不改成派生:能推的只有 `mutate`(有没有写族方法)与 `materialize`(`ops.materialize` 在不在),而 `review`/`propose` 对应的是**人对这个 profile 的期待**,不是代码里的任何东西 —— 硬推会造一个「看起来是事实、其实是猜」的字段,比删掉更糟。真需要「这个 manager 能做什么」时,`mutations[]` + `resources.read` + `ops` 三样已经把它说完了,而且都是反射出来的。第三,为什么孤儿闸没抓到:`selftest_orphan_fields.SCHEMAS` 只列了 `infra/core/{hands,machines,components}.schema.json` 与 `project/core/project.schema.json` —— **七份 manifest 共用的那份中心 schema 从来不在扫描范围里**。也就是说本仓最容易长出孤儿字段的地方,恰恰是唯一没被那道闸覆盖的地方。补上它比删这一个字段更重要:删的是一次,闸管的是以后。第四,为什么不顺手把 `skills` 也一起删:`skills` 有真消费者(`disclosure_catalog` 与 `profile_ask` 都读它),它不是孤儿 —— 本裁决只处理被证明零消费者的那一个,不做连坐。"
design_refs: ["domain-resource-protocol", "citizen-object-model"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0103"]
related_to: ["0104", "0057"]
---

# 0107. `manager.tasks` 是孤儿字段

> **一句话(Y-statement)**:在「编排欠账 #5 要求给 `manager.tasks` 定一个闭集」的背景下,
> 面对「七个域用了两套互不相交的词汇」,我们决定**先问它有没有消费者,
> 发现没有,于是删掉它并把孤儿闸扩到 manifest 的中心 schema**,
> 而不是**给一个没人读的字段定闭集**,以此获得「manifest 里少一句等着被当真的话」,
> 代价是**七份声明各删一行**,我们接受它因为
> **那一行对六个不同的域给出了相同的答案 —— 它不承载信息**。

---

## 1. 欠账 #5 问错了问题

编排 §3 的原文:

> `manager.tasks` **不是闭集**:workitem 用 `intake/accept/abandon/update/audit`,
> 其余五个用 `review/propose/mutate/validate/materialize`

那是准确的观察,但由它推出的动作(「要改 manifest schema」定一个 enum)
**建立在一个没验过的前提上:这个字段有人读**。

它没有。

## 2. 三条机械证据

### 2.1 零消费者

全仓搜 `tasks`,排除 workflow 的 `tasks:`(完全不同的东西)与 `profile_ask.tasks`:

    七份 domain.yaml            —— 声明
    gen-domain-capabilities:67  —— 转录进 .gen
    (完)

**活的那条链读的是别的东西**:

    disclosure_catalog.py:97   ask.get("tasks")      ← manager.profile_ask.tasks
    profile_ask.py:93          spec.get("tasks")     ← 同上,只在 infra 启用,值是 ["manage"]

### 2.2 两套互不相交的词汇

| 域 | tasks |
|---|---|
| architecture / context | `review propose validate materialize` |
| goal | `review propose mutate validate` |
| project / team | `review propose mutate validate materialize` |
| infra | 同上 + `doctor` |
| **workitem** | **`intake update accept abandon audit`** |

最后一行根本不是「manager 能做什么」,是**它自己 mutation 的名字**。
而那份名单 ADR 0103 之后已经由 `mutations[]` **从类反射**出来 ——
同一个事实两处声明,其中一处是手抄的。

### 2.3 六份是复制粘贴

六个域的四个动词**逐字相同**,而它们的能力显然不同:
architecture 零写口、goal 两个 typed 写、team 一个门面 + 两个 internal 写。

**一个对六个不同对象给出相同答案的字段,不承载信息。**

## 3. 为什么不改成派生

能推的只有两个:`mutate`(有没有写族方法)、`materialize`(`ops.materialize` 在不在)。
而 `review` / `propose` 对应的是**人对这个 profile 的期待**,不是代码里的任何东西。

硬推会造一个「看起来是事实、其实是猜」的字段 —— 比删掉更糟。

真需要「这个 manager 能做什么」时,`mutations[]` + `resources.read` + `ops`
三样已经把它说完了,而且**都是反射出来的**。

## 4. 更重要的一半:孤儿闸没覆盖 manifest 的中心 schema

`selftest_orphan_fields.SCHEMAS` 此前只列:

    infra/core/{hands,machines,components}.schema.json
    project/core/project.schema.json          ← 已随 ADR 0103 A-3 改为从类反射

**七份 manifest 共用的 `domain/core/domain-manifest.schema.json` 从来不在扫描范围里。**

也就是说本仓最容易长出孤儿字段的地方 —— 一份被七个域共同填写、由生成器
无条件转录进 `.gen`、再流进 disclosure/persona 的中心 schema —— 恰恰是
唯一没被那道闸覆盖的地方。

**补上它比删这一个字段更重要:删的是一次,闸管的是以后。**

### 4.1 ⚠️ 但这道闸**抓不到 `tasks` 本身** —— 说清楚,不夸大

补完扫描项、并把「填写侧」(`*/domain.yaml` 与 `*/manager.py`)也排除出消费者之后,
`tasks` 仍然判成「有消费者」。原因不是闸没写好,是**它的判据看不穿同名**:

    workflow 的 `tasks:`   一条 workflow 的步骤表(11 份 workflows/*.yaml + 7 个脚本)
    kanban 的 `tasks`      Hermes 卡片(kanban_tools / plan_tools / dispatch)
    manager.tasks          本 ADR 要删的这个

三个无关概念共用一个 token。`git grep --fixed-strings tasks` 判不出哪一处在读哪一个。

**所以本裁决的两半是独立的**:删字段靠的是人工逐处读(§2.1),不是闸报的;
扩闸解决的是**下一个字段**,而且只对名字足够独特的那些有效。
把这条限制写在这里,而不是让下一个人以为「闸绿了就没有孤儿」——
那正是本仓反复在治的那种**看起来在守、其实守不住**的东西。

## 5. 不做什么

- **不删 `skills`** —— 它有真消费者(`disclosure_catalog` 与 `profile_ask` 都读)。
  本裁决只处理被证明零消费者的那一个,**不做连坐**。
- **不动 `profile_ask.tasks`** —— 那个是活的。
- **不给 workitem 的五个动词找新家** —— 它们本来就在 `mutations[]` 里,
  删掉手抄的那份就是全部。

## 6. 落地按车道分

| 谁 | 改什么 |
|---|---|
| lane-a | schema 删字段 · 孤儿闸加扫描项 · project/workitem/architecture 三个 manager.py |
| lane-b | team/infra/context/goal 四个 manager.py 的 `manifest={}` 残留槽 |

`domain/ops/gen-citizen-manifest.py` 那一行(`"tasks": list(extra.get("tasks")…)`)
归 lane-b 的面,一并转达。
