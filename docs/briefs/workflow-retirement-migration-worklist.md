# workflow 退役 · 迁移工作清单(逐条待创始人 ack)

<!-- markdownlint-disable MD024 -->

> **状态:等创始人逐条确认。** 配套 [ADR 0116](../adr/0116-workflow-retired-into-team-skill-sedimentation.md) 与
> [实施计划](workflow-retirement-into-team-spec-and-plan.md) §P2。
>
> **为什么需要逐条 ack:**`learn-skill.py` 有两道 P6 闸 ——
> `--ack` 必须逐字等于 `--name`,`--ack-quote` 必须是**包含该 name 的创始人原话**。
> 注释自陈这是 `S1_ACK_ATTACK` 事件后加的:「『看着办/该升级就升级/上一件事的确认』都不算」。
> **"按顺序实施直到完成"正属于被这道闸明确排除的宽泛授权**,所以 P2 停在这里等逐条点头。
>
> 落地后本文件删除(临时工作清单,不是长期文档)。

## 三类动作

| 类 | 动作 | 条数 | 要不要 ack |
|---|---|---|---|
| **A** | 给**已有** skill 打补丁,不新增资源 | 2 | 要(改真相源),但不走 `learn-skill.py` |
| **B** | 新建 skill,单角色,**无编排块** | 4 | 要,走 `learn-skill.py` |
| **C** | 新建 skill,跨角色,**带编排块** | 4 | 要,走 `learn-skill.py` |

---

## A 类 — 已有 skill 已完整覆盖,只需补一条过时约束

**盘点发现:这两条根本不需要新 skill。** 已有的 `notebook-gardening` / `notebook-synthesis`
比 workflow 的 prompt 详细得多,且两者末尾都已写明:

> **触发方式正交,不在此定义**:本技能只描述"被叫起来时怎么巡/怎么综合、产出什么";
> 谁来叫(手动 chat / 定时 cron / 按需)是独立的触发层,**不属于本技能/profile**。

**这两个 skill 早就把"手艺"和"触发"分开了。** workflow 的 prompt 只是它们的摘要 +
一条打补丁的新约束 —— 而那条补丁其实是在**修正 skill 正文里一处已经过时的描述**。

### A1 · `notebook-gardening.md`

- **过时处**:正文说"你巡检的是 **`/notebook`**(容器内挂载)",命令写 `cd /notebook`。
- **现实**:执行环境已改为 Runner 提供的 Notebook 项目 **worktree**。
- **补丁**:把路径基准从绝对 `/notebook` 改为"当前 Notebook 项目 worktree",
  并加一句「严禁用绝对 `/notebook` 路径绕过 worktree」。报告落点同步为 `.meta/gardener/report-<YYYY-MM-DD>.md`。
- **来源**:`workflows/notebook-gardener-weekly.yaml` 的 `tasks[0].prompt` + `constraints`。

### A2 · `notebook-synthesis.md`

- 同构。补丁同上,产出落点 `daily/weekly-review-<YYYY-MM-DD>.md`。
- **来源**:`workflows/notebook-synthesizer-weekly.yaml`。

> ⚠️ A 类不经 `learn-skill.py`(不新增 catalog 条目、不改分发范围),
> 但仍在改 `team/core/skills/` 真相源 —— 按 `learn.md` 的纪律,仍要你点头才动。

---

## B 类 — 新建 skill,单角色,不写编排块

**共同处理原则:多段 prompt 合并成一段连贯流程。**
不要在 skill 里重演"三张卡" —— 那正是 ADR 0116 要消掉的边界熵。

| # | 来源 workflow | 角色 | 建议 skill name | 要点 |
|---|---|---|---|---|
| B1 | `oc-reflux-reflect-weekly` | team-builder | `learning-reflux-distillation` | 它其实是**自动化版 `/learn`**:把按职责归并的学习摘要提炼成 `skill_candidate` draft。核心纪律=只写人审队列、无价值就明确 SKIPPED |
| B2 | `project-learner-review-weekly` | project-learner | `portfolio-sentinel-review` | 三段哨兵(传感→判断→只在 high 时出声)。**★静默是默认★** 这条设计理由必须原样保留 |
| B3 | `team-builder-checkup-weekly` | team-builder | `team-formation-checkup` | prompt 最长(2595 字),真流程知识最多。盘现状→多维诊断→综合开方,只产建议不自改 |
| B4 | `oc-content-intel` | researcher | `external-material-appraisal` | 读取→甄别→产出对 OC 的可借鉴评估。唯一 `event` 触发的流(飞书转发素材) |
| B5 | `cross-validate` | qa | `cross-validation-review` | **原 C3 裁定下来的**:qa 起两个独立 subagent 分看正确性/安全性,自己汇总分歧 |

**B2 的注意事项**:它大量引用 `project-learner` 的 SOUL(「按你 SOUL 里的诊断流程第二、三步做」)。
迁移时保留这种引用关系,不要把 SOUL 内容复制进 skill —— 那会造成两处真相。

---

## C 类 — 新建 skill,跨角色,带编排块

| # | 来源 workflow | 角色 | 建议 skill name | 拓扑 |
|---|---|---|---|---|
| C1 | `github-trending-weekly` | researcher ×2 + content-writer | `trending-scan-and-archive` | 前两步同角色**合并**,剩 researcher → content-writer 两步 |
| C2 | `weekly-competitor-research` | researcher / content-writer / marketing-lead / social-media | `competitor-intel-cycle` | 4 角色线性链。原 `gate: human` **改写成 `work_ask`** |
| C4 | `oc-self-evolution-weekly` | researcher ×2 / dev / oc-revolution | `oc-self-evolution-scan` | 双路 scout 扇出 → deep_read → intel → evolve |

> **C3 `cross-validate` 已裁定走 subagent,移入 B 类(见 B5)。** 2026-08-14 创始人采纳。

### 已裁:cross-validate 用卡内 subagent,不用编排块

`cross-validate` 要的是**两个 reviewer 互不污染**。

| | 编排块(两张兄弟卡) | **卡内 subagent(选)** |
|---|---|---|
| 独立性 | 靠不同 Hand 拉取;同 Role 顺序执行会被锚定 | **上下文硬隔离** |
| 延迟 | 有卡调度延迟 | 无 |
| 依据 | 现状照搬 | ADR 0019「卡=隔膜」:手内部可任意 fan-out |

据此 `cross-validation-review` 写成**单角色 skill**:由 qa 起两个独立 subagent
分别看正确性与安全性,自己汇总分歧。它不再需要跨 Role,也就不需要编排块。

---

## 落地方式

**A 类**(点头后我直接改已有 skill 正文):

```
确认修正 notebook-gardening
确认修正 notebook-synthesis
```

**B / C 类**(逐条,`learn-skill.py` 的闸要求原话含 name):

```
确认升级 <skill-name>
```

拿到后执行:

```bash
python3 brain-mcp/offline/sourcing/learn-skill.py \
  --name <skill-name> --content-file <草稿路径> \
  --desc "<一句话>" --division <组> --project '*' \
  --from session --ack <skill-name> --ack-quote "确认升级 <skill-name>"
```

全部落地后跑 `bash team/materialize/install/install-team.sh` 分发,再进 P4(删 `workflows/`)。

**也可以只 ack 一条先跑通**(建议 A1 或 B1),验证接口无摩擦再批量。

---

## 已完成(不依赖 ack)

- **P0** `team/team-ops/methodology/orchestration-schema.md` — 编排块模具
- **P1** `team/core/commands/learn.md` — `/learn workflow` 二级命令旁路
- **P3** `team/team-ops/validate_orchestration.py` — 编排块校验器(selftest 18/18)+ 接进
  `team-roster-validate.yml` 两道闸
