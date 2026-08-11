---
doc: design
title: "project 治理闭环 — project-learner · 四层传感器 · 三层失配诊断 · cron 哨兵 · 三入口一份逻辑"
status: draft
summary: "project 的定期+按需治理:S1-S4 零 LLM 传感器(纯派生器,不新建采集)· D1-D3 诊断维度 · 只产建议是能力闸 · cron 静默为默认 · 输出三层分辨率与上浮规则"
adrs: ["0074", "0073", "0075", "0069", "0065"]
last_reconciled: "2026-08-12"
---

# project 治理闭环(project-governance-loop)

> 当前状态:**设计已定稿,代码未落地**(ADR-0074 accepted;实施见
> `docs/briefs/project-checkup-spec-and-plan.md` 与 `docs/briefs/project-learner-spec-and-plan.md`)。
>
> 一句话:**发现靠机械(零 LLM、秒级、免费、确定性),解释靠 LLM(贵,只花在真需要判断的地方)。**
>
> 对标:team 侧的同位文档是 [`team-suggestions.md`](team-suggestions.md)。
> **两者形态相似、内脏不同** —— 见 §2 的差异表,照抄会做错。

## 1. 为什么这个位置必须有人

ADR-0065 裁决 A:**实例归项目**。cron / 手 / token 消耗全落在项目频道。
于是项目频道是全系统唯一一个"成本 × 产出 × 注意力"三者交汇的位置 ——
**"我该停什么"这个问题只能在这里被回答。**

而此前这里没有任何运行态治理:`validate_projects.py` 的 8 条不变式只管声明层,
其中第 8 条(未声明项目)是软门；有已激活 Storage `project.registry` 时检查真实物化集合，
裸 CI 没有该运行态输入时明确跳过。

## 2. 与 team 治理环的差异(⚠️ 实现时最容易犯的错)

| | `team-ops/checkup.py` | `project-ops/checkup.py` |
|---|---|---|
| 治理对象 | **一个名册**:23+ 同质角色 | **一个组合**:N 个异质项目 |
| 核心问句 | 队形对不对(重叠/冗余/边界) | **注意力配得对不对** |
| 变化速率 | 慢变量(季度级才动) | 周变量 |
| **信号从哪来** | **必须自建采集器**(`score_native --repeat N` 打 LLM probe 造混淆矩阵——那种信号没有现成数据源) | **纯派生器**:信号已在 `dumper/snapshot.py` 的九源里,零新采集 |
| 是否打 LLM 做测量 | 是(混淆矩阵) | **否**(S1-S4 全部零 LLM) |
| 产建议者 | `team-builder` 的 LLM 判断 | `project-learner` 的 LLM 判断 |

> **实现纪律:不要照抄 `team-ops/checkup.py` 的采集方式。**
> 它自建采集器是被迫的;project 侧再建一套采集器 = 造第二份口径,必然漂移。

## 3. 角色:`project-learner`

```yaml
- name: project-learner
  labels: {hand: hermes, project: "*", division: leadership}
  description: "组合层主理:定期+按需梳理全部项目,算『目标↔项目↔消息』三层失配
    (注意力错配/异常淤积/配额冲突),出停哪个·补哪个·改哪个的建议;
    【交付物】错配诊断 / 优化建议台账 / 组合层结论;
    【不做】执行 / 建卡 / 派活 / 改任何声明 / 项目内部技术债与代码质量"
  # bind: 不绑任何写工具 —— 能力闸,见 §7
```

### 3.1 为什么新增而不是扩既有角色

| 角色 | 为什么不能扩 |
|---|---|
| `pm` | **单项目内**的需求/优先级(`hand: claude-code`, `division: product`),不是组合层 |
| `cto` | 它负责规划/协调；learner 只产建议，不直接写 Card 或派活 |
| `team-builder` | SOUL 全是名册语义;塞进项目维度会长成磁铁角色 —— **它自己的 D2 会抓到自己** |

### 3.2 `hand: hermes` 的硬含义

`hand: hermes` 只表示由 Hermes 这只平级 Hand 执行该 Role。它因 Resident Agent Provider 生命周期
可以被 cron/Gateway 显式唤醒并无人值守运行，但这不使 Hermes 成为 Brain 或业务 orchestrator；
建议、Memory、WorkItem/Card 的持久写入与 CC/Codex 一样必须经 Brain MCP。

## 4. 机械脊柱:四层传感器(全部零 LLM)

`project/project-ops/checkup.py` = 读快照 + 读声明层 + 读物化落点的**纯派生器**。

| 层 | 信号 | 数据源 | 现状 |
|---|---|---|---|
| **S1 声明健康** | 占位描述(`TODO(...)`)· board 冲突 · 孤儿 division · 未声明项目 | 复用 `validate_projects.py` | 已有,只是没人定期跑 |
| **S2 三层漂移** | 声明 ↔ Storage `project.registry` ↔ `<workdir>/.oc/` 不一致 | `apply.py --drift` | 运行落点已经 Catalog 寻址 |
| **S3 运行态** | 实例死活 · 看板停滞天数 · 最后活动时间 | `snapshot.work_pipeline` · `projects[].instances` | **待接线**(被 §10 阻塞) |
| **S4 组合层** | per-project 成本 · 注意力份额 · **错配度** | `snapshot.cost` · goals.yaml 的 `budget` | **待接线**(被 §10 阻塞) |

**S4 是 team 完全没有对应物的一层,也是 insight 的主要来源。**

### 4.1 切片参数(ADR-0075 的落地前提)

```
checkup.py                                   # 全组合(cron 用)
checkup.py --goal venture --since 2026-07-01 # 单目标 + 时间窗
checkup.py --project one-creator             # 单项目
checkup.py --no-snapshot                     # 只跑 S1+S2(快照不可达也能跑)
```

**bot 把自然语言编译成的就是这三个参数**(ADR-0075 铁律③)。设计在此闭环。

## 5. 判断层:三个诊断维度

内嵌进 workflow prompt,照 `team-builder-checkup-weekly` 的自包含惯例 ——
**不写进通用 skill**(治理 prompt 是本环特有的,污染 skill 会让它被别的角色误用)。

### D1 停滞 / 僵尸
N 天(默认 30)零实例、零卡动、零记忆写入 → `archive` / 降 `substrate` 候选。
判据:不是"没动就该杀",而是"**没动 + 它挂的目标 budget 不低**" = 真问题;
"没动 + 它挂的目标已 paused" = 正常,不报。

### D2 失焦(★ 唯一能捞到"我在不该干的事上烧钱"的维度)
错配度越阈值(design/goal-attention-layer §5.1)。两个方向都要报:

- **欠投**:`budget` 高 / 实际份额低 → "你说要创业,可这个季度几乎没碰它"
- **过投**:`budget` 低 / 实际份额高 → "学习只给了 20%,却吃掉 45%"

外加 `horizon` 到期:**不是"你做得不好",而是"这个目标到期了,续 / 改配额 / 归档,三选一"。**

### D3 漂移 / 债
声明↔物化不一致(S2)· 描述占位(= 派发器看不见这个项目,**活根本派不进来**)· `exposure` 越界。

### 刻意不做
**项目内部的技术债 / 代码质量** —— 那归 `architect` / `code-reviewer`。

> 边界一开始就划死,才不会长成第二个磁铁角色。
> 这正是 team 侧 D2「边界清晰」反复抓到的那种病。

## 6. cron 哨兵:静默是默认

创始人原话:**"至于定期 cron,是提醒我。"**

```
每周五 09:00(0 9 * * 5)
  ① 跑 checkup.py --json               零 LLM,秒级,几乎零成本
  ② 全部信号在阈值内 → 静默,不写不推   ← 大多数周应该走这条
  ③ 越阈值 → 唤醒 project-learner 判断
       ├─ 经 Brain 写 Storage project.suggestions
       ├─ 目标层结论上浮 Storage memory.global(一句 + 指针)
       └─ 仅当有 high → 推一条飞书
```

**为什么不产周报**:team 侧已能观察到疲劳 —— 每周一份没人读的报告等于零。
exception-first 是 CLAUDE.md 的核心(「人:带宽固定,要少」),
把它字面执行就是:**静默是默认,打扰要付出越阈值的代价**,顺带省掉每周一次的 LLM 开销。

**为什么周五**:不是避让周一的 `team-builder-checkup-weekly`,而是周期语义不同 ——
队形是慢变量,组合注意力是周变量,周五复盘 → 直接影响下周 focus → 闭环。

## 7. 只产建议 —— 是**能力闸**,不是 prompt 纪律

team 侧靠 workflow prompt 那句"本轮绝不 `team_apply`"就够了,因为触发者全在私域、全可信。

**learner 会被公网 bot 同步调用(ADR-0075),输入不再全可信。**

故:learner 的 roster `bind` 里**不绑任何写工具** ——
`project_upsert` / `goal_upsert` / `team_upsert` / `team_commit` 一律不给。
无论怎么注入,最坏后果是**输出一段错的建议文本**。

叠加 ADR-0073 裁决 D(`budget`/`status` 任何工具不可写),形成双保险:
**learner 既改不了项目声明,也改不了自己被考核的分母。**

## 8. 三个入口,一份逻辑

```
                    ┌── cron 哨兵(周五)         §6
project-learner ←───┼── hermes -p project-learner chat   创始人直接问
                    └── 座舱 bot profile_ask     ADR-0075
```

**判断逻辑只有一份,入口只是触发方式不同。绝不为 bot 另写一套。**

差异只有作用域:cron 全扫,另两个带切片参数(§4.1)。

## 9. 输出:三层分辨率

| 层 | 去处 | 规则 |
|---|---|---|
| **目标层结论** | Storage `memory.global` 一句 + 指针 | 跨项目、最稀缺 → **上浮**。Provider 私有 MEMORY.md 只作联邦输入，不是 OC authority |
| **项目层建议** | Storage `project.suggestions` | **每项目一份**；Team 建议另住 `team.operations`，不混 Provider Home |
| **给人的红点** | high 条目进 messages 流 → 频道徽标 | 白送的杠杆,见 §9.2 |

### 9.1 建议条目 schema(沿用 team 的,不新造)

```json
{
  "id": "sug-NN",
  "type": "archive|refocus|rebudget|describe|drift|split|merge",
  "priority": "high|medium|low",
  "title": "<一句话>",
  "targets": ["<project slug 或 goal slug>"],
  "reason": "<你的判断:为什么>",
  "handoff": "<复制给谁、说什么,才能处理这条>"
}
```

`type` 闭集与 team 的不同(team 是 merge/disable/sharpen/scope/describe/add,
针对角色;这里针对项目与目标),但**字段名与渲染器完全复用**。

### 9.2 那个白送的杠杆

[`panel/src/project.ts`](../../../oc-cockpit/panel/src/project.ts) 里 `ProjectCard.attention`
现在就是**从 messages 反推**的(`worst = related.reduce(...)`),
而 [`web/src/attention.ts`](../../../oc-cockpit/web/src/attention.ts) 的 `deriveDomainAttention`
已把它汇成频道徽标。

→ **learner 的 high 建议只要进 messages 流,前端一行都不用改就能浮红点。**

### 9.3 上浮规则(什么进 MEMORY,什么留原地)

按 CLAUDE.md 记忆分层:

| 结论 | 去哪 |
|---|---|
| "某个项目该归档" | 留 `.oc-suggestions.json` —— per-project 细节 |
| "venture 类三个项目全停滞" | **上浮 MEMORY.md** —— 跨项目模式,会改变未来决策 |
| "创业目标连续两季度欠投" | **上浮 MEMORY.md** —— 关于创始人自己的事实 |
| "one-creator 的 description 是占位" | 留原地 —— 修一下就没了,不值得占大脑 |

判据一句话:**会改变未来跨任务决策的才上浮,其余留原地用指针引用。**

## 10. ⚠️ 硬阻塞:S3/S4 现在拿不到真数字

[`panel/src/project.ts`](../../../oc-cockpit/panel/src/project.ts):

```ts
const mine = pipeline?.board && rec.board === pipeline.board;
```

看板是**整板快照、未按项目切**(oc-cockpit `PLAN.md` §7 未决 5),board 对不上计数就是 0;
`ProjectCard.instances` 在 dumper 未接线时是 `undefined`。

**不先解决,learner 拿到的运行态信号全是 0,会开出错误的方子。**

解法见 `docs/briefs/project-instance-attribution-spec-and-plan.md`(B5),**它零依赖、可最先动**。

## 11. 明确不做

- 不新建采集器(§2)
- 不产周报(§6)
- 不诊断项目内部技术债 / 代码质量(§5)
- 不给 learner 任何写工具(§7)
- 不为 goal 单独建治理角色 —— 目标↔项目失配本来就是 learner 算的
- 不做"自动执行建议" —— 每条建议都要创始人手动处理,这是刻意的
