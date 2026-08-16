# workflow 退役并入 team — 详细实施计划

<!-- markdownlint-disable MD024 -->

> **状态:计划完成,尚未实施。** 决策见 [ADR 0116](../adr/0116-workflow-retired-into-team-skill-sedimentation.md);
> 本文件回答怎样安全抵达该终态。
>
> **范围纪律:**本轮只做"把 workflow 从一级目录下掉 + 抽象到 team 下"。
> **cron 触发链本轮不修,允许断掉** —— 修复记入 [`docs/TODO.md`](../TODO.md)。
> 不允许:给 skill 侧新建第二套引擎、保留 `workflows/` 当兼容层、把编排块写成散文绕过校验。
>
> **顺序纪律:**先建模具与校验(P0/P1/P3),再迁内容(P2),最后删(P4/P5)。
> **删除是最后一步** —— 在 10 个模板全部有 SKILL.md 对应物之前,不删 `workflows/`。

---

## 0. 终态

```text
                        /learn workflow
                              │
                              ▼
          team-ops/methodology/orchestration-schema.md   ← 模具(知识层)
                              │  按此结构写
                              ▼
                      SKILL.md(带编排块)
                              │
                    ★停下来等创始人确认★
                              │
              team_draft_create → team_draft_decide(approve)
                              │
                     learn-skill.py --from session
                              │
                              ▼
      team/core/skills/<name>.md + catalog.yaml + label bindings
                              │  install-team 分发
                              ▼
            coordinator 角色带着它,/do 派活时读自己的 skill 去拆卡
```

**消失的东西:**顶层 `workflows/`、`workflow.py` 引擎、`workflow-validate.yml`、
`docs/design/workflow.md`、Card 输入源的第 3 条、`work_workflow_start` 工具面。

**不动的东西:**`/do → team_commit → plan_for_root`、`learn-skill.py`、`promote-learned.py`、
`team_draft_*`、Card/DAG/lease 的一切机械、`pending.py` 的 HITL 链路。

---

## 1. 迁移映射(10 个模板逐个落点)

盘点数据(2026-08-14 实测形状)与各自的迁移方式:

| # | 模板 | 形状 | 角色 | 迁移落点 | 难度 |
|---|---|---|---|---|---|
| 1 | `notebook-gardener-weekly` | 单节点 | notebook-gardener | skill,prompt 直接搬 | ★ |
| 2 | `notebook-synthesizer-weekly` | 单节点 | notebook-synthesizer | skill,prompt 直接搬 | ★ |
| 3 | `oc-reflux-reflect-weekly` | 单节点 | team-builder | skill,prompt 直接搬 | ★ |
| 4 | `project-learner-review-weekly` | 线性 3 步 | **全 project-learner** | skill,**三段合一** | ★★ |
| 5 | `team-builder-checkup-weekly` | 线性 3 步 | **全 team-builder** | skill,**三段合一** | ★★ |
| 6 | `oc-content-intel` | 线性 3 步 | **全 researcher** | skill,**三段合一** | ★★ |
| 7 | `github-trending-weekly` | 线性 3 步 | researcher×2 + content-writer | skill(前两步合一)+ 末端交接留一条边 | ★★ |
| 8 | `weekly-competitor-research` | 线性 4 步 + 人闸 | 4 个不同角色 | skill **带编排块**,coordinator 拆卡 | ★★★ |
| 9 | `cross-validate` | 真 DAG 扇入 + 人闸 | code-reviewer/security/qa | skill 带编排块,或**卡内 subagent 取独立性** | ★★★ |
| 10 | `oc-self-evolution-weekly` | 真 DAG 5 步 | researcher×2/dev/oc-revolution | skill **带编排块** | ★★★ |

**三档的处理原则不同:**

- **★ 单节点(1–3)**:没用到 workflow 的任何东西,prompt 原样进 SKILL.md 正文,**不需要编排块**。
- **★★ 线性单角色(4–6)**:三段 prompt **必须合并成一段连贯流程**,不要在 skill 里重演"三张卡"。
  这三个是本次收益最大的 —— 合并即消掉三处上下文重装。
- **★★★ 跨角色/真 DAG(8–10)**:保留编排块(`tasks[]` + `parents`),由 coordinator 读了去拆卡。
  第 9 个额外考虑:两个 reviewer 的**独立性**若用卡内 subagent 实现,上下文隔离强于跨卡且无调度延迟。

**人闸迁移(#8 #9)**:`gate: human` 一律改用 `work_ask`(ACP 形状待人项)。
两者语义不同 —— 前者卡还没跑就拦住,后者 agent 跑出结果再问、可带选项、可跨面回答。
**迁移时按后者重写 prompt,不要机械对译。**

---

## 2. 分阶段实施

### P0 — 建模具(纯新增,零风险)

**产物:**`team/team-ops/methodology/orchestration-schema.md`

内容要求:
1. 保留字段仅 `tasks[]`(`id` / `role` / `prompt` / `parents` / `skills`)与 `inputs`。
   `gate` 与 `defaults` 一并剥掉(实施期修正,见 ADR 0116 决策 ③ 的补注)。
2. 显式说明**剥掉了什么以及为什么**:`project_ref` / `goal_refs` / `success_criteria` /
   `constraints` / `automation` / `trigger` / `coordinator_role` 分别属于触发上下文、WorkItem、组队结果。
3. 与 [`patterns.md`](../../team/team-ops/methodology/patterns.md) 的 6 模式建立映射:
   Pipeline = 线性 parents 链;Fan-out/Fan-in = 无 parents 兄弟 + 多 parents 汇总;
   Producer-Reviewer = 产出 role + 独立 review role 分卡。
4. 定义**机读约定**:SKILL.md 正文中 ```yaml 且含顶层 `tasks:` 的代码块 = 编排块;一个 skill 至多一个。
5. 声明"何时**不该**写编排块":单角色、一个上下文内可完成 → 正文散文即可。

**验证:**创始人 review 通过即可进 P1。本步不动任何现有文件。

### P1 — `/learn workflow` 二级命令

**产物:**`team/core/commands/learn.md` 增补一节。

改动点(**只加不改**):
- 第 2 步"先判断落点"增加旁路:`$ARGUMENTS` 以 `workflow` 开头时,**跳过 13 选 1 分流**,
  落点直接锁定 `skill_candidate`。
- 第 3 步增加一条:该旁路下,SKILL.md 按 `orchestration-schema.md` 写编排块,
  与既有"官方 skill-creator 最佳实践"并列。
- **第 4–8 步一个字不改** —— 照样★停下来★等确认、照样 `team_draft_create`、
  照样晋级走 `learn-skill.py`、照样禁止直接 Edit `catalog.yaml` / `roster.yaml` / `team/core/skills/`。

**验证:**`/learn workflow` 跑一次 dry(到第 4 步停),确认落点与写法正确、不误触分流。

### P2 — 内容迁移(按 §1 的三档,由易到难)

**顺序:**#1 → #2 #3 → #4 #5 #6 → #7 → #8 #9 #10。

**#1 是接口探针。** `learn-skill.py --content-file` 期望一份写好的 SKILL.md,
先用最简单的单节点走通全链(写 SKILL.md → draft → approve → learn-skill.py → install-team),
**把接口摩擦一次性暴露出来**,再批量做其余 9 个。

每个迁移的完成判据:
- `team/core/skills/<name>.md` 存在且 frontmatter 合规(name/description/version/metadata);
- `team/core/catalog.yaml` 有对应 `kind: skill` 条目 + label bindings;
- bind 给正确的 coordinator 角色(见 §1 表的"角色"列);
- `install-team` 后该角色 profile 里能看到。

**⚠️ 迁移期间原 yaml 保留不删** —— 便于逐条比对 prompt 是否漏搬。

### P3 — 校验并入(必须做,否则治理链退化成散文)

**产物:**`team-roster-validate.yml` 增加一段 skill 编排块校验。

复用 `workflows/scripts/workflow.py` 的 `validate_workflow` 逻辑(role∈roster / skills∈catalog /
parents 存在且无环 / 输入占位符全声明),但输入源改为"从 SKILL.md 提取编排块"。

**验证:**故意把某个 skill 编排块里的 role 改成 roster 不存在的名字 → CI 红。
(与 `workflow-validate.yml` 当年的验收判据同构。)

### P4 — 删除(全部 10 个有对应物之后才做)

```text
删 workflows/                             整个目录(模板 + 引擎 + selftest + install)
删 .github/workflows/workflow-validate.yml
删 docs/design/workflow.md                内容已并入 patterns.md + orchestration-schema.md
停 brain-mcp/app/workflow_adapter.py      与 work_workflow_start 工具面
停 workflows/mcp/{server,ops_server}.py   随目录一起消失
改 team/core/catalog.yaml                 摘除 oc-workflows / workflow-ops 两条 mcp 登记
```

**⚠️ 此步即 cron 断点。** 8 个 cron 流在 `work_workflow_start` 消失后失效。已知且接受。

### P5 — 文档收尾

| 文件 | 改动 |
|---|---|
| [`docs/design/1-citizens/workitem.md`](../design/card-sources.md) | §2 四源表删第 3 行;§5「Workflow 的目标形状」整节删;§7 不变量第 6 条去掉 "Workflow";frontmatter `adrs` 加 `0116`(provenance 回指);刷新 `last_reconciled` |
| [`docs/design/README.md`](../design/README.md) | 跑 `gen-design-index.py` 重生成(有 diff 门) |
| [`docs/adr/README.md`](../adr/README.md) | 跑 `gen-adr-index.py` 重生成(有 diff 门) |
| `team/core/skills/oc-execution-model.md` | 删掉"**Workflow** = 可复用的 Card DAG 模板"那一条 |

> ADR 0019 / 0054 的 `status: superseded` 已随本 ADR 一并落地,不在 P5 待办内。

**验证:**`python3 docs/adr/scripts/validate-adr.py docs/adr` 全绿 + 索引 diff 干净。

---

## 3. 记入 TODO 的欠账

**cron 触发链修复**(本轮不做,`docs/TODO.md` 挂账):

`work_workflow_start → workflow_trigger.py → workflow.py` 这条链删除后,8 个 cron 流失效。
修复时**不要重建 workflow**,而是把那条链里与 workflow 无关的三样东西改形复用:

| 属性 | 为什么不能丢 |
|---|---|
| as-code 白名单 | cron 是无人值守触发源,只能触发仓库声明过的东西,给不了任意 prompt |
| `run_id` 幂等 | cron 重试(失败/机器重启)不能建出两套活儿 |
| WorkItem + root 创建 | 否则周期性的活儿没有收口锚、没有验收、没有审计 |

预期形态:`work_workflow_start(template, run_id, inputs)` → `work_scheduled_start(role, skill, run_id, inputs)`,
[`workflow_adapter.py`](../../brain-mcp/app/workflow_adapter.py) 后半段(WorkItem 创建 + kick)可直接留用,
只把"校验模板"换成"校验 role/skill 在 roster 里"。

---

## 4. 回滚

P0–P3 全部是新增,回滚 = 删新文件。

**P4 是唯一不可逆点**(删 `workflows/`)。回滚靠 git revert;
但因 P2 已把内容迁进 team,revert 后会出现"两处都有"的重复态 —— 故 **P4 前确认 §2 的完成判据全绿**。

真正的风险不在删除,在 **P2 的 prompt 漏搬**。缓解:P4 之前保留原 yaml,逐条比对。

---

## 5. 本轮明确不做

- 不修 cron(§3 挂账)
- 不建 `do.py` —— `/do` 命令已存在,`open_work` / `plan_work` usecase 已存在
- 不建 skill 生成器工具 —— authoring 走直接编辑 + `/learn`,是 OC 既定范式
- 不碰 `pending.py` / `work_ask` 的 HITL 机制 —— 它已经是终态
- 不给 skill 编排块加条件边、循环、计算节点 —— 那是 ADR 0054 v2 的老路
- 不动 `promote-learned.py` 那条候选晋级链 —— 与本次的直接创建链路正交
