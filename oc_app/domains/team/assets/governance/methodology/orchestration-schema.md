# team-ops/orchestration-schema.md — 把流程经验写成可校验的编排块

> 这是 [`patterns.md`](patterns.md) 的另一半。patterns 说**选哪个协作模式**,
> 本文说**怎么把选中的模式写成一段机器能校验的结构**。
>
> 用在 `/learn workflow`:当这次要沉淀的经验是"一套跨角色的流程"时,
> SKILL.md 正文里带一个编排块,coordinator 读了照着拆卡。
> 与 `learn.md` 已引用的「官方 skill-creator 最佳实践」并列 —— 那条管怎么写好散文,
> 这条管怎么写好结构。

## 先问:这次该不该写编排块

**大多数 skill 不需要。** 判据只有一条:

```text
这套流程需要【多个不同 Role】参与吗?
  否 → 不写编排块。正文散文即可。
  是 → 写编排块。
```

**单角色的流程写成编排块是净损失** —— coordinator 会照着拆成多张卡,
同一个 agent 被唤醒多次、每次重装上下文,中间只能靠卡的 body 传话。
一次连贯思考被人为切成几段,接缝处丢上下文。

> 这是有实测代价的判断。ADR 0116 退役 workflow 的直接证据之一,就是当时 10 个模板里
> 有 3 个是"同一个角色的三个连续步骤被拆成三张卡"。**别重演。**

顺带两条:

- **步骤数不是理由。** 一个角色做 5 步,仍然不写编排块。
- **"将来可能要拆"不是理由。** 真要拆的那天再加,`/learn workflow` 随时能改。

## 字段(最小集)

```yaml
inputs:                      # 可选。声明占位符,prompt 里用 {{key}} 引用
  topic: "<默认值>"
tasks:                       # 必填,非空
  - id: research             # 必填,块内唯一
    role: researcher         # 必填,须是 roster 里的合法 Role
    prompt: "调研 {{topic}}" # 必填。写清楚交付物与验证方式
    parents: [x, y]          # 可选。上游 id;决定依赖边
    skills: [deep-research]  # 可选。额外需要的能力,须已在 catalog 声明
```

**五个字段,没有第六个。** `id` / `role` / `prompt` 必填,`parents` / `skills` 可选。

`prompt` 写法照 skill-creator 的通则:说清**交付物是什么、怎么算做完**,
不要写"仔细分析一下"这种无法验证的话。

## 剥掉了什么,为什么

退役前的 `workflow.yaml` 有 12 个顶层字段。搬进 skill 时只留 `tasks` 与 `inputs`,
其余全部剥掉 —— **它们本来就不是流程知识**,是当年 workflow 兼职做 WorkItem 创建
留下的跨域污染:

| 剥掉的 | 它其实属于 |
|---|---|
| `project_ref` | 触发上下文(这次给哪个项目干) |
| `goal_refs` · `success_criteria` · `constraints` | WorkItem |
| `coordinator_role` | 组队的结果,不是流程的输入 |
| `trigger` · `automation` | cron/event 注册,不是流程 |
| `name` · `version` · `description` | SKILL.md 的 frontmatter 已经有 |
| `timeout` · `workspace` | 执行适配器的 trace 元数据,Backlog 不强制 |
| **`gate`** | **见下** |

### `gate: human` 已废除,改用 `work_ask`

旧 `gate: human` 是 **park-before-run**:卡一建出来就 Blocked,人放行了 agent 才开始跑。

新写法是让 agent **跑出结果再问**,在 `prompt` 里写明:

```yaml
- id: review
  role: marketing-lead
  parents: [draft]
  prompt: |
    审稿:事实、语气、合规。
    审完用 work_ask 把结论交给创始人确认(kind=permission,给"通过/打回"两个选项),
    等到回复再继续;被打回就把意见带回 draft 那步。
```

三条理由:

1. **能力更强** —— `work_ask` 能带选项、能自由文本、能在 live run 死掉之后从另一个面回答。
2. **格式唯一** —— `oc_app/domains/work_execution/models/pending.py` 是待人项的唯一格式与状态机(ACP 形状)。
   编排块自带一套人闸,等于开第二套。
3. **顺序更对** —— 让人在没有任何产出时先批准,人拿不到判断依据。

## 6 模式 → 编排块写法

对着 [`patterns.md`](patterns.md) 选完模式,照这里写:

**Pipeline**(有强先后)—— 线性 parents 链:

```yaml
tasks:
  - {id: research, role: researcher,     prompt: "..."}
  - {id: draft,    role: content-writer, prompt: "...", parents: [research]}
  - {id: publish,  role: social-media,   prompt: "...", parents: [draft]}
```

**Fan-out / Fan-in**(可并行且需汇总)—— 无 parents 的兄弟 + 多 parents 的汇总节点:

```yaml
tasks:
  - {id: scout_a, role: researcher, prompt: "查 A 方向"}
  - {id: scout_b, role: researcher, prompt: "查 B 方向"}
  - {id: merge,   role: dev,        prompt: "合并两路结论", parents: [scout_a, scout_b]}
```

⚠️ **扇出要的是"互不污染",这一点编排块保证不了。** 两张兄弟卡由不同 Hand 拉取时天然独立;
但若同一个 Role 顺序执行两步,第二步会被第一步的结论锚定。
**真需要独立性时,更好的做法是在一张卡内起两个 subagent** —— 上下文隔离比跨卡更硬,
且没有卡的调度延迟(ADR 0019「卡=隔膜」原则:手内部可任意 fan-out)。

**Producer-Reviewer**(需要独立质量门)—— 产出 Role 与审查 Role 分卡:

```yaml
tasks:
  - {id: build,  role: dev,           prompt: "实现并自测"}
  - {id: review, role: code-reviewer, prompt: "独立审查", parents: [build]}
```

**Supervisor / Hierarchical** —— **不要写进编排块**。
"只统筹不执行"是 Role 自己的边界(写在它的 `description` 与 SOUL 里),
不是某一条流程的结构。编排块只描述这一类活儿的步骤与依赖。

**Expert Pool** —— 同样不写。它是 `/do` 组队时按 Role description 匹配的结果,
发生在读到编排块**之前**。

## 机读约定

- SKILL.md 正文中,**` ```yaml ` 且含顶层 `tasks:` 键**的代码块 = 编排块。
- **一个 SKILL.md 至多一个编排块。** 多个即校验红 —— 一个 skill 描述一类活儿。
- 编排块以外的 yaml 代码块(示例、配置片段)不含顶层 `tasks:`,不会被误认。

## 校验(CI 强制)

编排块随 `team-roster-validate` 一起校验,漂移即红:

| 规则 | 说明 |
|---|---|
| `tasks` 非空列表 | 空块没有意义 |
| `id` 必填、块内唯一 | 重复 id 无法表达依赖 |
| `role` 必填且 ∈ roster | **引用漂移的主要来源**:改了 roster 角色名,引用它的 skill 立刻红 |
| `prompt` 必填 | 没有交付物描述的步骤不可执行 |
| `skills[]` ∈ 已声明能力 | 同上,catalog 漂移即红 |
| `parents[]` 指向存在的 id | 悬空依赖 |
| 无环 | 拓扑排序失败即红 |
| `{{占位符}}` ∈ `inputs` | 未声明的输入会在运行时变成字面量 |
| 无 `gate` / `priority` / `timeout` / `workspace` | 已退役字段,出现即红 |

软提示(warn,不阻塞):某步声明的 skill 不在该 Role 平时带的能力里 —— 通常是有意的,但值得确认。

---

*维护:字段增删或校验规则变化时就地更新本文,并同步 `team-roster-validate` 的校验实现。*
