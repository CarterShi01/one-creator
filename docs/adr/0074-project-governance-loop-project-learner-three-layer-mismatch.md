---
id: "0074"
title: "project 治理闭环:project-learner 与三层失配诊断 · 机械发现+LLM解释 · cron 降级为哨兵 · 只产建议是能力闸"
status: accepted
date: 2026-07-26
deciders: [founder, architect]
tags: [project, governance, roster, checkup, cron, attention, capability-gate, hitl]
decision: "给 project 补上 team 早就有、而它一直没有的治理闭环,五条裁决:①【新增角色而非扩既有】新增 `project-learner`(`hand: hermes`,`division: leadership`),不扩 `pm`(单项目内的需求/优先级,`hand: claude-code`)、不扩 `cto`(派活的 orchestrator)、不扩 `team-builder`(SOUL 全是队形语义,塞进项目维度会被它自己的 D2 诊断抓成磁铁角色)。②【机械发现 + LLM 解释】新建 `project/project-ops/checkup.py` 作机械脊柱,但**不照抄** `team/team-ops/checkup.py` 的采集方式 —— team 必须自建采集器是因为路由混淆矩阵没有现成数据,而 project 的信号已经全在 `dumper/snapshot.py::build()` 的 9 个源里,所以 project 侧的 checkup 是**纯派生器**(读快照 + 读声明层 + 读物化落点),零新采集器。③【诊断对象是三层失配】learner 的本质工作不是『检查项目』而是**算 ADR-0073 三层模型之间的失配**:目标↔项目(注意力错配,尺子是 `budget` 硬数字,不再是 `focus.week_top` 那个周变量软标)· 项目↔消息(异常淤积)· 目标↔目标(配额冲突)。④【cron 降级为哨兵】周期任务不再产周报,改三段式:跑零 LLM 传感器 → 全在阈值内则**静默**(大多数周)→ 越阈值才唤醒 learner 做判断 → 只有 high 结论才推飞书。静默是默认,打扰要付出越阈值的代价。⑤【只产建议不自改,且是能力闸不是 prompt 纪律】learner 在 roster 的 `bind` 里**不给任何写工具**,`project_upsert`/`goal_upsert`/`team_upsert` 一律不绑 —— 因为它会被 ADR-0075 的公网通道同步调用,prompt 纪律挡不住提示注入,能力闸能。"
why: "第一性:按 ADR-0065 裁决 A,项目频道是**实例归属层** —— cron / 手 / token 消耗全在这里,于是它是全系统唯一一个『成本 × 产出 × 注意力』三者交汇的位置,也就是唯一能回答『我该停什么』的位置。而这个位置此前**完全没有治理**:team 有 `team-ops/checkup.py` + `team-builder-checkup-weekly` 的周期体检环,project 只有声明层 CI(`validate_projects.py` 的 8 条不变式),运行态零巡检 —— `hermes-home/projects/` 里存在而声明层没有的项目,那条软门在 CI 环境根本不工作。补这个缺口时最容易犯的错是照抄 team:但两者的治理对象根本不同 —— team 治理的是**一个名册**(23 个同质角色,问题是重叠/冗余/边界),project 治理的是**一个组合**(N 个异质项目,每个自带实例/成本/看板/记忆),诊断维度不可通约,照抄会造出一个抓不到要害的体检器。第二个易犯的错是让 LLM 去『发现』:team 侧上一版写过 `recommend.py` 把信号机械映射成建议,后来判定为过度工程删掉;这次反过来的错误同样存在 —— 让 LLM 去数 token、算份额、比日期,既贵又不准。正确分工是把**可判定的**留给零 LLM 传感器(它秒级、免费、确定性),把**需要判断的**(哪条是真结构债、哪些同根因该合成一条、该先处理哪个)留给 profile。第三,cron 产周报这件事在 team 侧已经能观察到疲劳:每周一份没人读的报告等于零。exception-first 是 CLAUDE.md 的核心(『人:带宽固定,要少』),把它字面执行就是 —— 静默是默认,越阈值才出声,顺带省掉每周一次的 LLM 开销。最后,『只产建议』这条在 team 侧靠 workflow prompt 里那句『本轮绝不 team_apply』就够了,因为触发者全在私域;而 learner 会被公网 bot 同步调用(ADR-0075),输入不再全可信,纪律必须升级成闸。"
design_refs: ["project-governance-loop", "project-declaration-layer"]
supersedes: null
superseded_by: null
depends_on: ["0073", "0069"]
related_to: ["0019", "0025", "0034", "0059", "0065", "0075"]
---

# 0074. project 治理闭环(project-learner · 三层失配诊断)

> **一句话(Y-statement)**:在"team 早有 `team-ops/checkup.py` + 周体检环、而 project 只有
> 声明层 CI、运行态零巡检"的 context 下,面对"谁来定期回答『我该停什么』"的题,
> 我们决定**新增 `project-learner` 角色 + 一个吃快照的纯派生型机械脊柱,诊断对象是
> ADR-0073 三层模型之间的失配**,放弃"照抄 team 的 checkup"与"让 LLM 去发现",
> 以达成**发现可判定且免费、判断集中在真正需要判断的地方、cron 不再产没人读的周报**,
> 接受**多一个角色与一条机械管线的维护成本**,且 **glue-only**(信号全部来自既有的
> `dumper/snapshot.py` 九源,零新采集器)。

## 一、为什么这个位置必须有人

ADR-0065 裁决 A:**实例归项目** —— 正在跑的 cron、正在干活的手、token 消耗,全部落在项目频道。

于是项目频道是全系统**唯一**一个"成本 × 产出 × 注意力"三者交汇的位置。
"我该停什么"这个问题只能在这里被回答。

而此前这里**完全没有治理**:

| | team | project(此前) |
|---|---|---|
| 声明层 CI | ✅ `validate_roster.py` | ✅ `validate_projects.py`(8 条) |
| 派生视图 | ✅ | ✅ |
| **定期运行态体检** | ✅ `team-ops/checkup.py` + 周体检环 | ❌ **无** |
| **三层漂移检测** | ✅ | ❌ 无(ADR-0069 提了 `--drift`,没实现) |
| **Lifecycle 自检** | ✅ `selftest_lifecycle.sh` | ❌ 无 |

`validate_projects.py` 的第 8 条(`hermes-home/projects/` 里存在而声明层没有的项目)是**软门**,
且在 CI 环境里因为没有 `hermes-home` 而**直接跳过** —— 等于不存在。

## 二、五条裁决

### 裁决 A:新增角色,不扩既有的三个

查过 [`team/core/roster.yaml`](../../team/core/roster.yaml),没有角色覆盖组合层:

| 角色 | 是什么 | 为什么不能扩 |
|---|---|---|
| `pm` | 需求澄清 / 优先级 / 写清票,`hand: claude-code`,`division: product` | **单项目内**的产品经理,不是组合层 |
| `cto` | 路由型总指挥,拆目标→建卡派活 | 它是**派活**的,learner 是**只产建议不派活** |
| `team-builder` | 队形治理,SOUL 全是名册语义 | 塞进项目维度会长成磁铁角色 —— **它自己的 D2 诊断会抓到自己** |

新增:

```yaml
- name: project-learner
  labels: {hand: hermes, project: "*", division: leadership}
  description: "..."   # 见 design/project-governance-loop
  # bind: 不绑任何写工具(裁决 E)
```

`hand: hermes` 有硬含义:按 [`dispatch.py`](../../brain-mcp/intent/control/dispatch.py) 的路由,
`hand != none` 的卡会路由到人驱动 bridge(执行时人在 CC);`hand: hermes` 则**大脑自己跑**,
无人值守。这是 cron 哨兵与 ADR-0075 同步调用都能成立的前提。

**名字为什么叫 learner**(创始人定,"通俗一点"):它读项目跑出来的实况 → 提炼 insight →
上浮进记忆,**字面就是学习**。站得住。

### 裁决 B:机械发现 + LLM 解释 —— 且 project 侧的机械层是纯派生器

**不照抄 team 的采集方式。** team 的 `checkup.py` 必须自建采集器(`score_native --repeat N`
打 LLM probe 造混淆矩阵),是因为那种信号没有现成数据源。

project 不一样:信号**已经全在** [`dumper/snapshot.py`](../../dumper/snapshot.py) 的九个源里
(`focus` / `health` / `infra` / `kanban` / `memory` / `notebook` / `projects` / `team` / `usage`)。

故 `project/project-ops/checkup.py` = **读快照 + 读声明层 + 读物化落点**的纯派生器,零新采集器。
这既是 glue-only 的直接推论,也堵死了"两份口径漂移"这个必然会发生的问题。

四层传感器(全部零 LLM、确定性,细节见 design):

| 层 | 信号 | 来源 |
|---|---|---|
| **S1 声明健康** | 占位描述 / board 冲突 / 孤儿 division | 复用 `validate_projects.py` |
| **S2 三层漂移** | 声明 ↔ `hermes-home/projects/` ↔ `.oc/` | `apply.py --drift`(本 ADR 要求实现) |
| **S3 运行态** | 实例死活 / 看板停滞天数 / 最后活动时间 | `snapshot.work_pipeline` · `projects[].instances` |
| **S4 组合层** | per-project 成本 · 注意力份额 · **错配度** | `snapshot.cost` · ADR-0073 的 `budget` |

### 裁决 C:诊断对象是三层失配,不是"检查项目"

learner 的本质工作 = 算 ADR-0073 三层模型之间的失配:

| 失配 | 含义 | 尺子 |
|---|---|---|
| **目标 ↔ 项目** | 注意力错配:嘴上说创业,80% token 烧在基础设施上 | `|实际份额 − budget|`(**硬数字**) |
| **项目 ↔ 消息** | 异常淤积:项目在跑,但它的消息全是红灯 | severity 聚合 |
| **目标 ↔ 目标** | 配额冲突:三个目标都是 high = 没有优先级 | budget 分布 |

第一条以前只能靠 LLM 猜(参照系是 `focus.week_top` 这个周变量软标),
**ADR-0073 之后它是可计算的**。这是本 ADR 能成立的直接原因。

三个诊断维度(内嵌进 workflow prompt,照 `team-builder-checkup-weekly` 的自包含惯例,
**不污染通用 skill**):

- **D1 停滞 / 僵尸** —— N 天零实例、零卡动、零记忆写入 → archive / 降 substrate 候选
- **D2 失焦** —— 错配度越阈值 → 唯一能捞到"我在不该干的事上烧钱"的维度
- **D3 漂移 / 债** —— 声明↔物化不一致;描述占位(= 派发器看不见这个项目,活派不进来);exposure 越界

**刻意不做:项目内部的技术债 / 代码质量。** 那归 `architect` / `code-reviewer`。
边界一开始就划死,才不会长成第二个磁铁角色 —— 这正是 team 侧 D2 反复抓到的那种病。

### 裁决 D:cron 降级为哨兵

创始人原话:**"至于定期 cron,是提醒我。"**

原设计(照 team)是每周产一份周报。**那会变成没人读的报告。** 改三段式:

```
每周五 09:00
  ① 跑 checkup.py(零 LLM,秒级,几乎零成本)
  ② 所有信号都在阈值内 → 静默,什么都不做           ← 大多数周
  ③ 越阈值 → 才唤醒 project-learner 做判断
       → 只有 high 结论 → 推一条飞书
```

**静默是默认,打扰要付出越阈值的代价。** 这是 CLAUDE.md「人:带宽固定,要少」的字面执行,
顺带省掉每周一次的 LLM 开销。

**周五而不是周一** —— 不是为了避让 `team-builder-checkup-weekly`(周一 09:00),
而是周期语义不同:队形是慢变量(季度级才动),组合注意力是周变量,
周五复盘 → 直接影响下周 focus → 闭环。

### 裁决 E:只产建议不自改,且是**能力闸**不是 prompt 纪律

team 侧这条靠 workflow prompt 里那句"③ 纪律:只产建议、不自改 —— 本轮绝不 `team_apply`"就够了,
因为触发者全在私域、全可信。

**learner 不一样:它会被 ADR-0075 的公网 bot 同步调用**,输入不再全可信。
prompt 纪律挡不住提示注入,能力闸能。

故:learner 的 roster `bind` 里**不绑任何写工具** —— `project_upsert` / `goal_upsert` /
`team_upsert` / `team_commit` 一律不给。无论怎么注入,它能造成的最坏后果是
**输出一段错的建议文本**。

叠加 ADR-0073 裁决 D(`budget` 任何工具不可写),形成双保险:
learner 既改不了项目声明,也改不了自己被考核的分母。

## 三、输出:三层分辨率

| 层 | 去处 | 理由 |
|---|---|---|
| **目标层结论** | 目标卡 `attention` + 上浮 `MEMORY.md` 一句 + 指针 | 跨项目、最稀缺,必须上浮(CLAUDE.md 记忆分层:**联邦引用,不吞并**) |
| **项目层建议** | `$HERMES_HOME/projects/<slug>/.oc-suggestions.json` | 每项目一份,沿用 team 的 schema + `handoff` 字段,渲染器复用 |
| **给人的红点** | high 条目进 messages 流 → 频道徽标 | 白送的杠杆:`ProjectCard.attention` 现在就是从 messages 反推的,前端一行不用改 |

## 四、三个入口,一份逻辑

```
                    ┌── cron 哨兵(周五)     —— 裁决 D
project-learner ←───┼── hermes -p ... chat    —— 创始人直接问
                    └── 座舱 bot(同步)      —— ADR-0075
```

**判断逻辑只有一份,入口只是触发方式不同。绝不为 bot 另写一套。**

差异只有**作用域**:cron 是全组合扫描,另两个带切片参数
(`--goal <slug>` / `--project <slug>` / `--since <date>`)。
所以机械层**必须**支持切片 —— 这是 ADR-0075 能落地的前提。

## 五、后果

- **收益**:project 与 team 治理对等;"我该停什么"第一次有人回答;
  发现层零 LLM(秒级、免费、确定性),判断层集中在真正需要判断的地方;
  cron 不再产没人读的报告;三个入口共用一份逻辑,不会漂移。
- **代价**:
  1. 多一个角色(roster +1)。team-builder 的 D4「编制/scope」下次体检会看到它 —— 可接受,
     它的边界(裁决 C 的"刻意不做")写得足够死
  2. **S3/S4 依赖看板按项目切**([`panel/src/project.ts`](../../../oc-cockpit/panel/src/project.ts)
     的 `mine = pipeline?.board && rec.board === pipeline.board`,看板是整板快照)——
     **这是硬阻塞**,不先解决 learner 拿到的运行态信号全是 0,会开出错误的方子
  3. 阈值需要调:第一版必然要么太吵要么太哑,得跑几周才收敛
  4. learner 不绑写工具意味着**每一条建议都要创始人手动执行** —— 这是刻意的,
     但它把"建议"变成了创始人的待办队列,如果不处理会淤积
- **可逆性**:**高**。roster 删一条 + 删 `project-ops/` + 删 workflow,系统回到现状。
  已产出的 `.oc-suggestions.json` 是纯数据,留着无害。

## 六、后续动作

- 新增 [`docs/design/project-governance-loop.md`](../design/project-governance-loop.md)(本 ADR 的 design_ref)
- ⚠️ 新增 design 章节后跑 `gen-design-index.py docs/design` 刷索引
- 实施规格:[`B2 project-checkup`](../briefs/project-checkup-spec-and-plan.md) →
  [`B3 project-learner`](../briefs/project-learner-spec-and-plan.md);
  硬阻塞见 [`B5 project-instance-attribution`](../briefs/project-instance-attribution-spec-and-plan.md)
