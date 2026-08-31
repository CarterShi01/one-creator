# Team Governance：可扩展领域模型与 OC App 重设计（已被替代）

> **状态：历史方案，未实施。** 本文及其后一版
> [`team-clean-target-architecture.md`](team-clean-target-architecture.md) 均不再作为目标设计；后一版因改变
> Contexture Team 的本体地位已被 Founder 否决。新的底层方案尚待重新裁清 Contexture 声明、OC App
> owner module、内部 Team Ops 与 Agent 暴露面的边界。
>
> 本文曾尝试重做 Team 治理的领域边界、核心对象、变更语言、
> Cockpit 工作台和 `oc_app/modules/team` 目标结构。它不恢复任何后台 schedule，
> 不接入优化器，不修改 `/learn`，也不改变当前 Team 声明。
>
> 开源组件取舍和论文依据见
> [`team-operations-evolution-research-and-architecture.md`](team-operations-evolution-research-and-architecture.md)。

## 0. 设计结论：原来的三对象和九动词不够

`Evidence → TeamChangeCandidate → Decision` 只描述了“机器观察到问题后提出一次声明变更”，
无法完整表达以下高频场景：

- 人主动提出“把这轮经验抽象成 Skill”，此时首先存在的是意图，不是客观 Evidence；
- 新 Skill 的生产需要 brief、资料研究、多个变体、评测和晋级，不是一次 `add`；
- 引入外部方法论可能同时新增 MCP Provider、Tool、Skill 和 Role binding，是一个原子 ChangeSet；
- `discover/evaluate/vet/author` 是工作活动，不是 Team 声明修改操作；
- `approve` 之后还有 PR、编译、分发、canary、应用后验证和 rollback；
- 同一个候选会经历多轮修订，Decision 必须明确批准的是哪一个 proposal revision；
- health finding 可能只需要确认“接受风险”，不一定修改 Team。

因此目标模型改成一个治理聚合：

```text
                         ┌─ TeamBrief：人想解决什么
TeamChangeCase.origin ───┤
                         └─ TeamEvidence：系统观察到什么
                                  │
                                  v
                       ProposalRevision[]
                       └─ TeamChangeSet
                          └─ TeamDelta[]
                                  │
                            Assessment[]
                                  │
                              Decision[]
                                  │
                        ExecutionReceipt[]
                                  │
                       Verification / Rollback
```

稳定内核不是九个业务动词，而是：

1. 一个 `TeamChangeCase` 把全过程串起来；
2. `Brief + Evidence` 解释为什么；
3. `ChangeSet + Delta` 精确表达改什么；
4. `Assessment` 证明候选是否更好、安全、兼容；
5. `Decision` 记录人授权了哪个 revision；
6. `ExecutionReceipt` 区分“已批准”和“真的应用成功”。

## 1. 三套词汇必须正交

### 1.1 运营活动：过程可以持续扩展

这些是 Application use case 或外部 MCP Provider 能力：

```text
observe       观测运行与使用
discover      搜索外部能力
capture       捕获人工经验
distill       从经验提炼可复用知识
author        生产 Role / Skill / Tool 草稿
adapt         将外部方法适配到 OC
wrap          将 command/function/plugin 包装成 MCP
diagnose      定位问题属于 Role、Skill、Tool、路由还是环境
experiment    生成和比较多个候选变体
validate      检查结构与合同
vet           检查安全、来源和许可证
evaluate      做 replay / held-out / regression
review        人工评审
apply         生成 PR、编译、物化
verify        应用后验证
monitor       持续观察效果
```

这张表是开放集合。未来出现 WikiSkill consolidation、新优化算法或新的 security scanner，
只需增加 Provider capability，不需要修改 Team 的变更语言和治理状态机。

### 1.2 变更原语：小而稳定、版本化、fail-closed

所有 Contexture Team 变更收敛为六个原语：

| Delta | 语义 | 典型目标 |
|---|---|---|
| `declare` | 声明一个新节点或新逻辑对象 | Role、Skill、Tool、Resource、MCP Provider |
| `patch` | 修改一个现有节点的属性或正文 | description、instructions、schema、Hand metadata |
| `relate` | 新增一条有类型的关系 | `uses`、Role child、binding、supersedes |
| `unrelate` | 移除一条关系 | unbind Skill/Tool、解除父子职责 |
| `transition` | 改变治理生命周期，不物理删除 | promote、deprecate、disable、retire、restore |
| `supersede` | 用新对象/版本替代旧对象并保留溯源 | rename、merge、split、breaking replacement |

`delete` 不属于正常 Team Governance。已退休对象由独立 retention/garbage-collection 政策处理；
治理记录、Decision 和 Receipt 永不随声明删除。

原语必须是封闭、版本化的 schema。未知 Delta 一律拒绝编译；外部 MCP 可以发明新的分析方法，
不能发明绕过 OC policy 的写操作。

### 1.3 治理阶段：描述进度，不冒充变更

```text
intake
  → exploring
  → proposed
  → assessing
  → reviewable
  → approved | dismissed | revision_requested
  → applying
  → applied
  → observing
  → verified | rolled_back
  → closed
```

阶段允许按 Case 类型跳过，例如人工提交了完整 diff，可从 `intake` 直接到 `proposed`；
但以下边界不能跳：

- 未完成 required gates 不能 `reviewable`；
- 没有指向精确 proposal revision 的人工 Decision 不能 `applying`；
- apply receipt 不等于 verify receipt；
- 验证失败不能伪装成 `verified`，只能 revision 或 rollback。

实现时 Case 的“当前阶段”应从事件和子对象派生，而不是允许任意写一个 status 字符串。

## 2. TeamChangeCase：Cockpit 和 Team Ops 的唯一治理单位

```yaml
schema_version: team.case/v1
case_id: tcase_...
title: "把本轮支付故障排查抽象为可复用 Skill"
purpose: skill.production
origin:
  kind: manual_learn
  brief_ref: tbrief_...
  evidence_refs: [tev_...]
subjects:
  - ref: role:devops
    expected_revision: sha256:...
owner: team
priority: medium
risk: medium
labels: [payments, incident-learning]
proposal_revisions: [tproposal_...]
assessment_refs: [tassessment_...]
decision_refs: [tdecision_...]
execution_refs: [treceipt_...]
created_by: principal:...
created_at: "..."
```

### 2.1 `purpose` 是可扩展分类，不是写权限

首批标准 purpose：

| purpose | 回答的问题 |
|---|---|
| `capability.acquire` | 外部是否已有可复用方案，买/借/适配/自建哪种？ |
| `role.design` | 是否需要新增、重划或合并职责？ |
| `skill.production` | 如何从 brief、方法论或经验生产一个新 Skill？ |
| `skill.evolution` | 如何基于运行证据改进已有 Skill？ |
| `tool.integration` | command/function/plugin/MCP 如何成为内部 Tool？ |
| `team.organization` | Role 层级、Skill/Tool 组合是否需要重组？ |
| `team.equipment` | 哪个 Role 应该 bind/unbind 哪项能力？ |
| `capability.lifecycle` | 能力是否应晋级、降级、停用、退休或恢复？ |
| `risk.acceptance` | 某项 finding 是否接受风险而不修改声明？ |

purpose 使用命名空间，可增加 `security.emergency-disable` 等类型；它决定默认 workflow 和 gates，
但真正能应用的修改仍只能由六种 Delta 表达。

### 2.2 Case 可以没有 Proposal

外部搜索结果、低使用告警或一次 Session 纠错先成为 Case input。经过 triage 后可能：

- 证明不是 Team 问题，直接关闭；
- 信息不足，继续收集 Evidence；
- 接受已知风险，不改声明；
- 形成一个或多个 ProposalRevision；
- 与另一个 Case 去重/合并。

这避免每条观测都制造虚假的“优化建议”。

## 3. 输入模型：主动意图和被动证据对称进入

### 3.1 TeamBrief：主动生产的起点

```yaml
schema_version: team.brief/v1
brief_id: tbrief_...
problem: "支付故障排查每次都重新摸索"
desired_outcome: "形成能被 devops 正确触发的诊断 Skill"
subject_refs: [role:devops]
constraints:
  - "不能包含真实凭据"
  - "必须有离线 fixture"
acceptance:
  - metric: fixture_pass_rate
    threshold: 1.0
source:
  kind: human | learn | strategy | project_need
  ref: session://...
created_by: principal:...
```

适用场景：

- `/learn` 主动抽象 Skill；
- 人在 Cockpit 点击“创建能力需求”；
- 从 Team 图某个节点点击“改进/配备/下线”；
- Project 暴露能力缺口；
- Founder 主动要求引入一套外部方法论。

Brief 允许没有历史证据。它表达的是目标、约束和验收标准，不能因为“尚未失败过”就禁止生产。

### 3.2 TeamEvidence：不可变、可追溯、尽量引用而非复制

```yaml
schema_version: team.evidence/v1
evidence_id: tev_...
kind: session_pattern | eval_result | usage | security | upstream | manual | health
subject_refs: [skill:incident-diagnosis]
source:
  provider: session | otel | github | mcp-registry | learn | evaluator
  locator: session://provider/id#approved-summary
observed_at: "..."
facts: {}
privacy:
  classification: metadata | redacted_excerpt | approved_content
  retention: P90D
integrity:
  digest: sha256:...
```

Team 只拥有 Evidence envelope 和引用，不取得 Session、Eval、GitHub 或 Registry 的原始权威。
Evidence 不可原地修改；纠错通过新 Evidence supersede 旧 Evidence。

## 4. ProposalRevision 与 TeamChangeSet

### 4.1 Proposal 必须版本化

```yaml
schema_version: team.proposal/v1
proposal_id: tproposal_...
case_id: tcase_...
revision: 3
hypothesis: "把诊断顺序固化后可减少无效重试"
strategy: build                 # reuse | adapt | build | wrap | retire
base_index_digest: sha256:...
change_set_ref: tchangeset_...
required_gates:
  - contexture.compile
  - skill.structure
  - security.static
  - eval.held_out
expected_effects: []
rollback_plan: "revert PR and restore previous binding"
provenance:
  producer: mcp:skillopt-sleep
  producer_version: "..."
  model: "..."
  input_digests: []
```

Decision 必须引用 `(proposal_id, revision, change_set_digest)`。Proposal 修改后，旧 Decision 自动失效，
不能用“批准过 v1”授权应用 v3。

### 4.2 一个 ChangeSet 可以包含多个原子 Delta

例如“把成熟销售方法论接入 Team”：

```yaml
schema_version: team.change-set/v1
change_set_id: tchangeset_...
atomic: true
deltas:
  - id: d1
    op: declare
    target: mcp-provider:sales-method
    artifact_ref: artifact://sha256/...
  - id: d2
    op: declare
    target: tool:sales-method.qualify
    depends_on: [d1]
  - id: d3
    op: declare
    target: skill:lead-qualification
    depends_on: [d2]
  - id: d4
    op: relate
    relation: uses
    from: role:sales
    to: skill:lead-qualification
    depends_on: [d3]
```

这比把四件事拆成互不关联的 `add/add/add/bind` 候选安全：人工看到的是一个完整能力引入，
编译和 rollback 也能保持原子性。

### 4.3 原九操作符降级为可读 recipe

| 旧业务动词 | ChangeSet 编译结果 |
|---|---|
| `add` | `declare`，通常再加 `relate` |
| `revise` | `patch`，breaking change 时 `declare + supersede` |
| `merge` | `patch/declare + supersede + relation rewiring` |
| `split` | 多个 `declare + relate + supersede` |
| `bind` | `relate` |
| `unbind` | `unrelate` |
| `disable` | `transition(disabled)` |
| `retire` | `transition(retired)`，必要时先 rewiring |
| `restore` | `transition(active)` 或 `supersede` 到修复版本 |

它们仍可以留在 UI、报告和自然语言 API 中，但不再承担完整领域模型。

## 5. Assessment、Decision 与 Receipt

### 5.1 Assessment：Evidence 的强类型治理子集

Assessment 不是一句“看起来不错”，必须包含：

- evaluator identity、版本和输入 digest；
- baseline、candidate、held-out 数据集引用；
- 指标、阈值和置信度；
- 结构、安全、许可、权限、路由、成本、回归等 gate result；
- fail/skip/unavailable 的明确区别；
- 是否存在 evaluator 与 producer 同源导致的独立性风险。

同一 Proposal 可以有多个 Assessment。Gate policy 决定哪些 assessment 必须通过；外部优化器只提交结果，
不能自己宣布 `reviewable`。

### 5.2 Decision：授权边界

```yaml
decision_id: tdecision_...
case_id: tcase_...
proposal_id: tproposal_...
proposal_revision: 3
change_set_digest: sha256:...
result: approve | dismiss | request_revision | accept_risk
scope:
  environment: production
  expires_at: "..."
decided_by: principal:founder
reason: "..."
policy_snapshot: sha256:...
```

批准只授权一个精确 ChangeSet 和环境。高风险授权可以过期；`accept_risk` 关闭 finding，不能转换为写声明。

### 5.3 ExecutionReceipt：把批准、应用和验证分开

Receipt 至少覆盖：

```text
pr.opened
pr.merged
contexture.compiled
distribution.applied
canary.started
post_apply.verified
rollback.completed
```

每条 Receipt 都记录 actor、输入/输出 digest、目标环境、时间和结果。Cockpit 根据 Receipt 显示真实进度，
不能因为 Draft 已 approved 就声称 Skill 已进入 Team。

## 6. 五条完整运营线路

### 6.1 主动 `/learn` 与人工 Skill 抽象

```text
用户触发 /learn
  ├─ 项目知识 → 现有 Memory append（不变）
  └─ Team 学习
       → TeamBrief(source=learn)
       → 引用当前 Session 的授权摘要作为可选 Evidence
       → skill.production / skill.evolution Case
       → 人工直接写 Proposal，或调用 author/evolver MCP
       → validate + vet + eval
       → Governance review
```

当前 `/learn` 可以继续直接 `create-draft`；迁移后该 API 兼容映射为 `create_case + proposal revision`。
主动学习永远不依赖后台周任务。

### 6.2 新 Skill 生产

```text
Brief
→ capability gap / reuse search
→ reuse | adapt | build | wrap 决策
→ source research
→ 一个或多个 artifact variant
→ conformance + security + eval
→ selected ProposalRevision
→ human Decision
→ PR/apply
→ activation observation
```

Skill package 是完整 artifact：`SKILL.md + scripts + references + assets`。Proposal 保存 content-addressed
artifact ref 和 diff，不把大正文塞进 Case 记录。

### 6.3 Session 驱动的 Skill 自进化

```text
授权 Episode metadata/summary
→ 重复模式聚类
→ diagnosis（Role / Skill / Tool / route / environment）
→ Case 去重
→ bounded variants
→ replay + held-out regression
→ revision Proposal
→ human Decision
```

失败轨迹和未胜出的 variant 也保存为 Evidence；没有显著、可复现增益时 Case 可以无 Proposal 关闭。

### 6.4 外部能力发现与 MCP 化

```text
Capability Brief
→ Registry / approved source discovery
→ source/license/security Evidence
→ reuse/adapt/build comparison
→ 外部 command/function/plugin 包装为 MCP Provider operation
→ 内部 Tool 最小暴露
→ Skill 描述程序
→ Role binding
→ 一个原子 ChangeSet
```

MCP 是外部适配端口，不取代 Role/Skill/Tool 类型。外部 Provider 不获得 OC credential、Session 或 Team 写权威。

### 6.5 下线、替换与恢复

```text
usage/security/upstream/routing Evidence
→ capability.lifecycle Case
→ 影响分析（消费者、替代品、低频关键性）
→ deprecate/disable Proposal
→ bindings migration + canary
→ observe
→ retire 或 restore
```

零使用只能开 Case 或补 Evidence；没有替代和影响分析，不能直接形成自动退休 Decision。

## 7. `oc_app/modules/team` 的目标职责

### 7.1 当前缺口

当前实现的边界是清楚但过薄的：

- `TeamApplication`：catalog query + `DraftDecision`；
- `DraftRepository`：保存无版本 proposal body；
- `policies.py`：只校验 role/resource 和 approve/dismiss/revise；
- `TeamOperationsApplication`：usage、sweep、OTel、learning report、suggestion projection 的 CLI host；
- `.oc-suggestions.json`：只有六类 type、title、targets、reason、handoff，没有 provenance、评测和状态机；
- Cockpit：pending draft + 四种结构 finding。

它适合作为迁移起点，不适合作为未来自进化治理合同。

### 7.2 目标分层

```text
oc_app/modules/team/
├── domain/
│   ├── cases          TeamChangeCase / Brief / EvidenceRef
│   ├── proposals      ProposalRevision / ChangeSet / Delta
│   ├── assessments    GateResult / AssessmentRef
│   ├── decisions      Decision policy
│   └── lifecycle      transition / dedupe / stale-base / authority policy
├── application/
│   ├── service        现有 catalog/assignment 查询
│   ├── governance     intake、proposal、assessment、decision、receipt use cases
│   ├── production     author/adapt/evolve orchestration，不含具体模型算法
│   └── operations     CLI/runner host；不拥有 schedule 和领域状态
├── api/
│   ├── facade         给 peer module 的窄 API
│   └── types          immutable DTO
└── adapters/
    ├── repositories   Case/Event/Artifact projections
    ├── evidence       usage、OTel、Session、Registry adapters
    ├── evaluators     deterministic/eval adapters
    └── providers      外部 MCP optimizer/author/scanner adapters
```

这只是职责形状，不要求按上述文件名机械拆文件。

### 7.3 Owner 边界

| 能力 | Owner |
|---|---|
| Role/Skill/Tool 声明和 Team Case | Team |
| 原始 Agent Session | Session Provider |
| eval 数据集与执行评分 | Eval |
| schedule / daily / weekly 触发 | Operations/Hermes |
| credential | Account/Gateway |
| PR、物化、安装、环境应用 | Distribution |
| 不可变执行审计 | Audit |
| 人工工作台 | Cockpit projection，不拥有事实 |

Team 可以 orchestrate 这些端口，但不能复制它们的权威。

## 8. 外部 MCP Provider 合同

Provider manifest 声明自己支持的能力，而不是所有组件强行实现一个巨型接口：

```yaml
provider: skillopt-sleep
contract_version: team.provider/v1
capabilities:
  - analyze.episodes
  - propose.skill-revision
accepts:
  subjects: [skill]
  evidence: [session_pattern, eval_result]
emits:
  - evidence
  - artifact_variant
  - proposal_hint
permissions:
  team_write: false
  session_body: false
```

首批标准 operation：

```text
discover(query, kinds, cursor) -> EvidenceEnvelope[]
author(brief_ref, source_refs, constraints) -> ArtifactVariant[]
evolve(subject_ref, evidence_refs, budget) -> ArtifactVariant[]
assess(proposal_ref, suite_ref) -> AssessmentEnvelope
vet(artifact_ref, policy_ref) -> AssessmentEnvelope
```

Provider 输出只是 artifact/evidence/assessment envelope；Team Application 负责把它们转换为 Proposal，
执行 gate policy 和推进 Case。这样未来替换 SkillOpt、WikiSkill 或新论文实现时，领域模型不动。

### 8.1 第三方组件必须占据单一可替换 slot

| Slot | 首选/候选组件 | OC 的决策 | 只允许输出 |
|---|---|---|---|
| 外部 MCP 发现 | 官方 MCP Registry | **接入**，作为一级来源 | source/version Evidence |
| 开放资料 → Skill 草稿 | SkillAlchemy | **隔离 PoC**，用于 source-grounded authoring | ArtifactVariant + source Evidence |
| Session 模式挖掘 | SkillOpt-Sleep | **第一自动进化 canary**，只喂 reviewed `tasks-file` | Evidence + staged ArtifactVariant |
| 冷启动 Skill 修复 | SkillRevise | **按需接入**，必须有 verifier | revised ArtifactVariant + Assessment |
| 整包 Skill 优化 | SkillHone | **借协议/可选 runner**，不引入第二治理 UI | folder diff + regression Assessment |
| 有界多轮实验 | RethinkSkill | **研究/实验 adapter** | experiment Evidence + variants |
| 文本优化算法 | GEPA | **算法库**，只能藏在 evaluator/optimizer 后 | variant，不输出 Decision |
| Skill 结构规范 | Agent Skills `skills-ref` | **直接用** | conformance Assessment |
| Skill 安全扫描 | Cisco Skill Scanner | **直接用** | security Assessment |
| LLM 行为矩阵/红队 | Promptfoo | **可选隔离 evaluator** | eval/red-team Assessment |
| 内部版本与生命周期 | Git + Contexture + Team Case | **OC 自建/保留权威** | Receipt / compiled Index |

### 8.2 为什么不选一个“大一统组件”

- SkillOpt-Sleep 的 `run/dry-run` 仍可能产生真实模型费用，`adopt` 会写目标文件；OC 必须禁用 adopt，
  并由 Operations 施加真实 token/time/cost budget。
- SkillHone 的 Forgejo、Claude Agent SDK、LiteLLM 适合独立 harness，但会复制 Cockpit、Distribution 和
  credential boundary；OC 只消费其 whole-folder diff / regression 思想或隔离结果。
- Promptfoo 能做 provider 对比、assertion、CI 和 red team，但其自定义 provider/assertion/config 可能执行
  本地代码，它不是 sandbox；只能在一次性工作区和最小 credential 下运行。
- MLflow 的 version/alias/status UI 很适合参考，但为此引入 Model/MCP Registry 会复制 Git/Contexture 的
  artifact 和 lifecycle 权威；当前只借 current/candidate/version compare 交互。
- WikiSkill、SkillsVote、AutoRefine 等尚无稳定官方组件时，只进入 methodology，不伪装成依赖。

### 8.3 Provider 选择由 Case 和 Gate 决定

不是“后台每周依次跑完所有组件”。Application 根据 Case purpose、artifact kind、risk 和已有 verifier
选择最小 Provider 集合：

```text
skill.production + open-world sources
  → SkillAlchemy → skills-ref → Cisco scanner → OC eval

skill.evolution + reviewed sessions + deterministic verifier
  → SkillOpt-Sleep 或 SkillRevise → skills-ref → held-out regression

whole-folder skill + scripts
  → SkillHone-style isolated runner → Cisco scanner → regression

tool.integration + MCP
  → official Registry Evidence → schema/permission/security gates → canary
```

同一个 gate 可以有多个 evaluator implementation，但 `AssessmentEnvelope` 合同不变；Gate policy 明确
required/optional 和独立性要求，不能让 producer 用自己的自评分替代 required independent assessment。

## 9. Cockpit「治理」应成为 Team Ops 高频工作台

本节只固定后端必须支持的交互合同；完整页面结构、队列、Case detail、移动端与 API projection 见
[`team-governance-cockpit-interaction-design.md`](team-governance-cockpit-interaction-design.md)。

### 9.1 一个子页，四个派生队列

不再增加多个顶层 Team Tab。「治理」内部提供四个过滤视图：

| 队列 | 默认包含 |
|---|---|
| `待我处理` | reviewable、revision requested、gate failed、urgent risk |
| `生产与评测中` | exploring、proposed、assessing |
| `应用与观察中` | approved、applying、applied、observing、rollback |
| `全部记录` | closed、dismissed、verified、accepted risk |

默认进入“待我处理”，只显示真正需要人判断的 Case。无动作的健康统计不能占据主队列。

### 9.2 Case 详情必须一次回答六个问题

1. **为什么做**：Brief、Evidence 和来源；
2. **改什么**：Contexture graph before/after + 文件 diff；
3. **影响谁**：Role/Skill/Tool 反向依赖和项目影响；
4. **证明如何**：baseline、held-out、security、license、cost gates；
5. **风险和回滚**：canary、rollback plan、授权范围；
6. **现在要我做什么**：approve、dismiss、request revision、accept risk。

Decision 后同一页面切换为 apply/verification timeline，不另造“发布中心”复制状态。

### 9.3 与能力全景互相进入

从全景节点详情提供上下文动作：

```text
改进这个 Role/Skill
为这个 Role 配备能力
搜索替代方案
发起停用/退休评估
从当前 Session 抽象相关 Skill
```

这些动作只预填 `subject_ref + purpose + Brief`。反向地，Case 详情可把 Proposal ChangeSet 叠加到全景图，
让人直接查看“应用前/应用后”的 Team 结构。

## 10. 不变量

1. Team 声明仍以 Contexture Role/Skill/Tool 为最终真相，不建第二份可运行 roster。
2. 外部 MCP Provider 永远没有 Team write capability。
3. Brief 可以独立启动主动生产；Evidence 不得被伪造为人类意图。
4. 一个 Case 可有多轮 Proposal；Decision 只授权精确 revision 和 digest。
5. 一个 Proposal 可包含多 Delta 的原子 ChangeSet。
6. 未知 Delta fail-closed；扩展分析方法不扩展写权限。
7. approved、applied、verified 是三个不同事实。
8. 原始 Session、eval 数据和 credential 留在各自 owner。
9. 自动系统最高只能把 Case 推到 `reviewable`。
10. `retire` 是治理状态，不是立刻物理删除。
11. apply 前校验 `base_index_digest`，过期 Proposal 必须 rebase/reassess。
12. 日报/周报只是 Case projection，没有“到点必须产建议”的义务。

## 11. 从当前实现迁移

### Phase 0：合同冻结

- 保持 `/learn`、`create-draft`、`decide-draft` 行为不变；
- 为 Draft API、founder authority 和“approve 不直接 apply”补合同测试；
- 定义 Session Evidence 的授权、脱敏和 retention 政策。

### Phase 1：Case 内核

- 引入 versioned Case event/schema、Brief、EvidenceRef、ProposalRevision、ChangeSet；
- 现有 Draft 读写双向映射为单 Proposal Case；
- `.oc-suggestions.json` 只保留为旧 producer 的入站 compatibility adapter。

### Phase 2：Assessment 与确定性 gates

- Contexture compile、Agent Skills structure、安全、许可、source pin、stale-base；
- usage/OTel/health 统一转 Evidence envelope；
- Cockpit 治理页改读 Case projection。

### Phase 3：Decision、Receipt 与 Distribution handoff

- Decision 精确绑定 proposal digest；
- approved Case 通过窄 port 交给 PR/apply；
- compile/distribution/verify 回写 Receipt，不直接改 Case status。

### Phase 4：主动 Skill 生产

- Cockpit 和 `/learn` 创建 Brief；
- 接 author/adapt Provider，但只产 ArtifactVariant；
- 建立完整 Skill folder diff、eval 和晋级。

### Phase 5：一个受控自进化 canary

- 只接一个 optimizer、一个低风险 Skill、一个确定 verifier；
- 输入 reviewed/redacted Episode；
- optimizer 无 `adopt`；
- 通过 Case、Decision、PR、Receipt 完整走一遍再扩展。

## 12. 最终判断

Team 的可扩展性不能建立在“把所有未来行为提前枚举成动词”上。正确的稳定点是：

- **开放的来源和方法**：Brief、Evidence、MCP Provider capability 可以不断增加；
- **封闭的修改语言**：六个版本化 TeamDelta 控制所有写语义；
- **完整的治理聚合**：Case 串联 proposal revision、assessment、decision 和 receipt；
- **不变的对象模型**：最终仍落为 Contexture Role、Skill、Tool、Resource 及其关系；
- **人工授权、可验证应用**：任何自动进化都只能成为可审查的 Team ChangeSet。

这套设计能同时容纳今天的 `/learn`、DraftDecision、旧 team-ops discover/checkup/retire，
也能容纳未来 WikiSkill、SkillOpt、SkillHone 或尚未出现的优化方法，而不需要再次更换 Team 的核心模型。
