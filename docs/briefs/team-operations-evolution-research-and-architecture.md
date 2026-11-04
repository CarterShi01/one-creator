# Team 日常运营与持续进化：开源调研、统一抽象与架构方案

> **状态：调研底稿，未实施。** 本文保存开源组件、论文和现状分析；其中 Case/Delta、Blueprint 和本文
> “结论先行”中的旧领域建模均不作为最终架构。Contexture-first 的组件接入目标方案见
> [`team-contexture-ops-provider-architecture.md`](team-contexture-ops-provider-architecture.md)。后一版
> [`team-clean-target-architecture.md`](team-clean-target-architecture.md) 因改变 Contexture Team 的本体地位
> 已被 Founder 否决。本文不恢复周反刍、
> 不新建定时任务、不接入外部优化器，也不改动现有 `/learn`。系统现状仍以
> [`docs/design/`](../design/README.md) 为准。
>
> **调研日期：2026-08-31。** 这一领域变化很快；本文明确区分“已有可运行代码”、
> “仅适合作为算法插件”和“只有论文、尚无可复用实现”。
>
> **Session 采集部分已收口。** 本文关于 Skill optimizer、评测、安全门与 Team 治理的调研仍可使用；
> 任何“Team 自建 Session 学习任务、批次、去重和定时采集”的方案均已由
> [`Agent Source Reconciliation`](agent-source-reconciliation-terminal-spec-and-plan.md) 取代。Team 只消费
> Reconciliation 产生的 draft/reviewed taskset，不再拥有来源 Coverage 或采集 Schedule。

## 0. 结论先行

不再重建一个包办采集、推理、评测、发布、定时调度的 `team-ops` 大目录。研究结论最终被收敛为三个
用户对象和一个后台控制对象：

```text
Capability       当前 Team 的 Role / Skill / Tool / Resource / MCP 与关系
Team Case        从问题、建设、审核到发布验证的一次完整事项
Signal           运行观察、外部发现、评测或人工反馈
AutomationPolicy 日/周/事件任务的目标、范围、预算和输出规则
```

旧 `team-ops` 的业务动词仍适合搜索和 UI，但不再作为底层完整操作集合：

| 运营诉求 | 统一操作符 | 例子 |
|---|---|---|
| 搜索新的 role / skill / tool / MCP 方案 | `add` | 发现一个外部方法论，提议包装为内部 MCP 并绑定给某 Role |
| 自动进化 | `revise` | 多个 Session 在同一步反复返工，提议修改 Skill 的步骤或 Tool 约束 |
| 消重与重组 | `merge` / `split` | 两个 Skill 高度重叠；一个 Role 职责过宽 |
| 装备调整 | `bind` / `unbind` | 给 Role 增加或移除 Skill / Tool 依赖 |
| 下线处理 | `disable` / `retire` / `restore` | 低使用且已有替代品，先停用、验证，再退休或恢复 |

日报、周报不是另一条业务流程，只是 Signal、Case 和 Automation Run 的时间窗口投影。搜索器、Session
挖掘器、Skill 优化器和安全扫描器都只作为 MCP Provider 产出 Signal、Artifact Candidate 或 Assessment；
它们没有 Team 写权限。

底层用不可变 `TeamBlueprint` 表达完整 Team 拓扑，用 base/candidate Blueprint 的可验证差异覆盖引入、修改、
合并、拆分、绑定和退役，并以 Blueprint digest 做精确审核、原子应用和回滚。完整目标模型、四页 Cockpit
结构和 OC App 分层见
[`team-clean-target-architecture.md`](team-clean-target-architecture.md)。

推荐的第一组外部拼装件不是一个“全家桶”，而是：

1. [SkillOpt-Sleep](https://github.com/microsoft/SkillOpt/tree/main/docs/sleep) 作为授权 Session 的离线候选挖掘器；
2. [SkillHone](https://github.com/Tencent/SkillHone) 作为整包 Skill 回归、Git diff 和决策历史的参考/可选执行器；
3. [SkillAlchemy](https://github.com/agentsope/SkillAlchemy) 作为“把外部成熟方法论编译成 Skill”的可选提案器；
4. [Agent Skills 规范与 `skills-ref`](https://github.com/agentskills/agentskills) 做结构校验；
5. [Cisco Skill Scanner](https://github.com/cisco-ai-defense/skill-scanner) 做不可信 Skill 的安全检查；
6. [官方 MCP Registry API](https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/api/official-registry-api.md) 做 MCP 发现源。

OC 自己拥有且不能外包的是：Contexture 语义、候选合同、证据溯源、状态机、人工治理、
发布权限和回滚。

## 1. 当前系统的真实起点

### 1.1 Contexture 已经给出了 Team 的对象模型

Team 不是“Agent 列表”，而是一棵有严格语义的索引树：

- `Role`：职责边界，可通过 `children` 形成子角色；Profile 是带业务身份的 Role；
- `Skill`：模型执行的过程知识；
- `Tool`：确定性的调用边界；
- `uses`：依赖/影响边，不是包含关系；
- `Hand`：Role 的运行承载元数据，不应伪装成树节点；
- 编译后的 `Index`：可查询的运行时快照，不是第二份真相源。

因此“一切皆 MCP”在 OC 中应解释为：**一切外部能力都可以通过 MCP 形成统一接入面**，
而不是把 Role、Skill、Tool 的语义全部抹成同一种节点。MCP 是适配协议；Contexture 是知识与职责索引。

### 1.2 旧 `team-ops` 实际上混合了四种职责

迁移前的实现包含：

- `discover`：官方 MCP Registry、插件市场、Profile 索引、Skill 来源搜索；
- `evaluate` / `routing`：依赖、许可、热度、描述质量、路由混淆和基准测试；
- `vet`：安全审查与降级检查清单；
- `apply`：校验、发布、reconcile；
- `checkup`：静态健康、资源激活、用量、角色分配、可选路由评测与退休候选；
- `recommend/equip`：装备建议；
- methodology：新增、修改、合并、下线及团队拓扑模式；
- MCP server：把这些步骤包装成类型化工具。

这些能力本身并没有过时；问题是它们同时充当采集器、推理器、状态库、执行器和调度器，
大重构后自然难以找到唯一所有者。现有代码只保留了 usage、OTel、learning report、
Hermes metadata 和薄的 suggestion projection，结构治理能力因此显得散乱。

### 1.3 `/learn` 在当时实现中能走通，但不属于后台自动优化

当前 `/learn` 仍明确要求人工触发，并通过精确工具完成两条写入：

1. Memory 走 `memory/append`；
2. Team 走 `team/ops/govern/create-draft`，需要时再显式 `team/ops/govern/decide-draft`。

底层工具仍在 Runtime Contexture Index 和 Distribution capability manifest 中，因而主链没有失效。
但命令加载器目前没有把 `/learn` 的依赖声明编译到 `uses` 中，渐进式发现能力比正文描述弱。
这在当时应作为独立、很小的声明修复处理。终态设计仍保留“人工触发不等于后台自动批准”的边界，
但其 Session 读取、Coverage 和 plan 已归入统一 Reconciliation；`/learn` 不再拥有独立采集流程。

ADR 0121 已经确立另一条边界：旧 weekly reflux producer 退役，learning report 只是 observer；
将来若恢复自动学习，必须产生显式、可审计、可人工治理的候选，调度仍由 Operations/Hermes 所有。

## 2. 最终领域模型

研究结论已经收敛为 `TeamChangeCase` 聚合，而非单个 Candidate：

```text
TeamBrief（主动意图） ─┐
                       ├─> TeamChangeCase
TeamEvidence（被动事实）┘      ├─ ProposalRevision + TeamChangeSet
                              ├─ Assessment
                              ├─ Decision
                              └─ ExecutionReceipt / Verification
```

- `TeamBrief` 让 `/learn`、人工 Skill 抽象和战略能力建设不必伪造 Evidence；
- `TeamEvidence` 保存不可变、可追溯的事实 envelope，原始 Session/评测仍归各 owner；
- 一个 Case 可以没有 Proposal，也可以经历多轮 ProposalRevision；
- 一个 Proposal 包含由多个 Delta 组成的原子 ChangeSet，能一次引入 Tool、Skill 与 Role binding；
- `Assessment` 承载结构、安全、许可、replay、held-out 和 regression gates；
- `Decision` 只授权精确 proposal revision 和 digest；
- `ExecutionReceipt` 区分 approved、applied 和 verified。

写语义只允许六种版本化 Delta：`declare / patch / relate / unrelate / transition / supersede`。
`add/revise/merge/split/bind/unbind/disable/retire/restore` 继续作为人类可读 recipe，由它们编译成
一个或多个 Delta，而不是充当不可扩展的总领域枚举。完整 schema 与不变量见目标设计文档。

## 3. 一条流水线，覆盖发现、进化与下线

```text
Manual /learn / Strategy ──> TeamBrief ─┐
                                        ├─> TeamChangeCase
Session / Usage / Registry ─> Evidence ─┘          │
                                                  v
                                      ProposalRevision + ChangeSet
                                                  │
                                   static / license / security gates
                                                  │
                                      replay + paired held-out eval
                                                  │
                                                  v
                                       Cockpit · 治理人工审核
                                                  │ Decision
                                                  v
                                           PR / apply / compile
                                                  │ Receipt
                                                  v
                                      post-apply verify / rollback
```

### 3.1 搜索新的 Role / Skill / Tool / MCP

`discover` 是候选生产器，不是安装器：

- MCP 从官方 Registry 的 search、version、repository、updated/deleted 信息增量抓取；
- Skill 从已批准的 GitHub 来源或标准目录发现，先锁定 commit/digest；
- Role 方案主要挖职责、边界、典型 Skill/Tool 配置，不直接导入“角色人格模板”；
- 外部成熟方法论可交给 SkillAlchemy 一类 source-grounded 编译器，先产出 Skill 草稿；
- command、function、plugin 先包装成最小 MCP operation，再作为 Tool 接入；
- 发现结果先成为 Evidence 或 `capability.acquire` Case；选定方案后才形成由 `declare/relate` 等
  Delta 组成的 Proposal，未经 vet 和 eval 不进 Team。

### 3.2 自动进化

自动进化不是“LLM 每周重写一次 Skill”，而是稀疏、证据驱动的搜索：

1. 从多个授权 Episode 中找可复现模式；
2. 判断问题属于 Role 职责、Skill 程序、Tool 合同、路由描述还是环境；
3. 只生成有执行锚点的局部 diff；
4. 在训练样本之外的 held-out 任务上验证；
5. 同时验证保留行为，不能只修一个 case；
6. 只有超过阈值且无关键回归才进入人工队列。

这与 [RethinkSkill](https://github.com/HKUST-KnowComp/rethinkskill) 的结论一致：有效进化是
稀疏、经过验证筛选的搜索，不是每轮都单调变好。失败候选和失败轨迹也必须保留为证据。

### 3.3 下线处理

退休采用渐进状态而非直接删除：

```text
active -> disable candidate -> disabled canary -> retire candidate -> retired
                   \-> restore ------------------------------/
```

建议至少综合以下证据：持续低使用、已有替代品、路由混淆、维护者/许可证变化、安全风险、
依赖失效、held-out 贡献为零或为负、是否属于“低频但关键”的灾难恢复能力。安全事件可事件触发，
其余退休只进入人工治理，绝不因 30/60/90 天零调用自动删除。

## 4. “一切皆 MCP”的落地方式

### 4.1 MCP 是端口，不是新的中心模型

所有外部组件只暴露少量标准方法：

```text
discover(query, kinds, cursor) -> EvidenceEnvelope[]
author(brief_ref, source_refs, constraints) -> ArtifactVariant[]
evolve(subject_ref, evidence_refs, budget) -> ArtifactVariant[]
assess(proposal_ref, suite_ref) -> AssessmentEnvelope
vet(artifact_ref, policy_ref) -> AssessmentEnvelope
```

可以把一个插件、一套命令、论文实现或企业方法论放进独立容器/进程，再包装成 MCP。OC 只消费标准
返回值；组件不需要理解仓库布局，也拿不到 Team 写令牌、用户凭据或未授权 Session 全文。

### 4.2 内部 MCP 资源如何进入 Team 索引树

外部能力通过治理后形成内部 MCP Provider；Provider 暴露的 operation 作为 Contexture `Tool`，
使用它的方法论作为 `Skill`，承担最终职责的主体仍是 `Role`。例如：

```text
Role: research-operator
├── uses Skill: external-method-discovery
│   └── uses Tool: method-registry.search
└── uses Skill: source-grounded-admission
    ├── uses Tool: skillalchemy.propose
    └── uses Tool: skill-security.vet
```

这样“很多角色其实是一个或几个 MCP 加方法论”的直觉可以成立，同时 Role/Skill/Tool 的语义仍清晰，
整棵 Contexture 索引树可以继续承担知识导航、影响分析、治理和 Cockpit 全景展示。

## 5. 开源组件与论文调研

### 5.1 A 级：建议优先做隔离 PoC 的组件

| 项目 | 已有能力 | 与 OC 的最佳结合点 | 限制/边界 |
|---|---|---|---|
| [Microsoft SkillOpt / Sleep](https://github.com/microsoft/SkillOpt) | 从 Claude/Codex/Cursor 等 transcript harvest TaskRecord，重放、合并、门禁、stage，人工 adopt | 第一候选：通过 Session Port 喂入已授权/脱敏 TaskRecord，输出 `revise/add` 候选 | 不允许它直接扫描各 Provider 私有目录；不调用其 live `adopt` |
| [Tencent SkillHone](https://github.com/Tencent/SkillHone) | 修改完整 Skill folder；held-out regression；Issue/PR/Wiki 决策历史；eval/skill 权限隔离 | 作为整包 Skill evaluator/executor，或窄取“决策历史 + PR 门禁”协议 | 默认 Forgejo、Claude Agent SDK、LiteLLM 较重；只作为 MCP 沙箱，不替换 OC Governance |
| [SkillAlchemy](https://github.com/agentsope/SkillAlchemy) | 从文档、仓库、论文、issue 等发现隐含要求并编译可安装 Skill | 对应用户设想：把成熟方法论/插件转成 Skill 草稿，再把命令面包装为 MCP | 2026-08 才发布；开放世界来源有注入/许可风险，必须经过 source allowlist、vet 和 eval |
| [Agent Skills 标准](https://github.com/agentskills/agentskills) | `SKILL.md` 文件夹规范、渐进式披露、`skills-ref validate` | 入站格式归一化和确定性结构门 | 只验证规范，不证明内容有用或安全 |
| [Cisco Skill Scanner](https://github.com/cisco-ai-defense/skill-scanner) | 静态、YARA 与可选分析器，支持目录/仓库扫描 | 外部 Skill 的安全 Evidence producer | 扫描通过不等于可信，仍需 sandbox、权限和网络策略 |
| [MCP Registry](https://github.com/modelcontextprotocol/registry) | 官方 server 搜索、版本、仓库、更新时间、删除状态 API | `discover(kind=mcp)` 的权威一级来源 | Registry 元数据不是安全背书；仍需 pin、vet、试运行 |
| [Promptfoo](https://github.com/promptfoo/promptfoo) | provider 对比、assertions、CI、结果查看和 red teaming | 可选的行为评测/红队 MCP evaluator，补充 deterministic gate | 需要 Node 22+；自定义 config/provider/assertion 可执行本地代码，不是 sandbox，必须隔离运行 |

### 5.2 B 级：按候选调用的优化器，不应成为平台

| 项目 | 值得借用 | 适配判断 |
|---|---|---|
| [Hermes self-evolution](https://github.com/NousResearch/hermes-agent-self-evolution) | DSPy + GEPA、SessionDB、测试/尺寸/语义门、PR review | 适合 Hermes Skill 的专项优化；当前公开实现主要覆盖 Skill 文件，其他面仍在路线图，不做总引擎 |
| [SkillRevise](https://github.com/HKUST-KnowComp/skillrevise) | 失败轨迹诊断、Principle Memory、execution-anchored revision、verifier-first | 很适合冷启动/较弱 Skill 的局部 `revise`，作为有明确 verifier 的 MCP evaluator |
| [RethinkSkill](https://github.com/HKUST-KnowComp/rethinkskill) | provider 隔离、preflight、证据回放、有限轮数、显式授权模型调用 | 研究质量和边界很契合，但项目新、覆盖基准有限；先用作验证框架参考 |
| [Trace2Skill](https://github.com/Qwen-Applications/Trace2Skill) | 并行局部 patch、分层冲突消解、既可深化也可新建 Skill | evolver 模块可试验；当前 runner 偏电子表格/benchmark，不作为通用生产服务 |
| [EvoSkill](https://github.com/sentient-agi/EvoSkill) | 从失败轨迹发现可迁移 Skill，支持多种 coding harness | 适合有固定 benchmark 的工程 Role；其“无 benchmark 持续进化”仍是开放问题 |
| [CoEvoSkills](https://github.com/Zhang-Henry/CoEvoSkills) | generator 与隔离 surrogate verifier；多文件 Skill；只读/digest attestation | 安全边界有价值，但偏研究与基准，执行成本较高 |
| [GEPA](https://github.com/gepa-ai/gepa) | 反思式 prompt/文本优化的基础算法 | 只放在 evaluator 后面；它不提供 Team 生命周期、治理或发布语义 |

### 5.3 C 级：架构方法论，暂不能直接当组件

| 论文/项目 | 对 OC 的启示 | 不能直接采用的原因 |
|---|---|---|
| [WikiSkill](https://arxiv.org/abs/2608.27454) | 将原始经验、持久 Wiki、可执行 Skill 分层；变更经过验证门 | 截至调研日未发现论文作者公开代码，先借三层模型，不声明已可接入 |
| [SkillsVote](https://arxiv.org/abs/2605.18401) | collection / recommendation / evolution 全生命周期；区分 Skill、Agent 探索和环境对结果的归因 | 未发现可复用官方代码 |
| [AutoRefine](https://arxiv.org/abs/2601.22758) | 从成功/失败对照轨迹编译 Rule、Skill、Subagent，且要求边界闭合与 replay | 与 Contexture 类型很契合，但目前作为编译思想而非依赖 |
| [Dynamic Agent Skills lifecycle survey](https://arxiv.org/abs/2607.10113) | 八阶段生命周期、repair/prune/provenance/rollback 与十类操作符 | 综述是治理检查表，不是运行组件 |
| [SkillsBench](https://github.com/benchflow-ai/skillsbench) | no-skill/with-skill 成对评测、确定性 verifier；聚焦 Skill 往往优于臃肿 Skill | 可复用 fixture/评测模式，不能代替 OC 真实任务集 |
| [SkillComposer](https://arxiv.org/abs/2606.06079) | `create/improve/merge` 三操作与离线/在线/混合模式 | 重点是训练出的 composer 模型；先借操作符分类，等待稳定开放组件 |
| [SkillCoach](https://arxiv.org/abs/2607.01874) | 将“选对、遵循、组合、反思”过程质量与最终结果分开 | 适合丰富 Evidence schema，未见独立可接入组件 |

用户提到的 “CreateSkill” 存在同名项目/Skill。可明确定位到的高使用实现之一是
[Daniel Miessler PAI 的 CreateSkill](https://github.com/danielmiessler/Personal_AI_Infrastructure)，
它更像“创建并校验 Skill 的 meta-skill”，适合当 authoring 参考，不是后台自进化引擎。
若所指是另一篇论文或仓库，需要以后按准确链接补录，不能把同名结果混为一谈。

### 5.4 不建议整包引入

| 项目 | 不直接采用的理由 |
|---|---|
| [EvoAgentX](https://github.com/EvoAgentX/EvoAgentX) | 自带 Agent workflow 构建/优化框架，与 OC Runtime/Contexture/路由所有权重叠 |
| [GPTSwarm](https://github.com/metauto-ai/GPTSwarm) | 优化可执行 Agent graph 的 prompt 和拓扑；OC Team 图是描述性职责/能力索引，不是工作流执行图 |
| [Agent Lightning](https://github.com/microsoft/agent-lightning) | 通用 RL 训练与 OTel 解耦很强，但以训练模型/策略为目标，远重于 Team 变更建议 |
| [Qwen Skill Self-Play](https://github.com/Qwen-Applications/skill-self-play) | 面向训练期任务生成与模型能力边界，不适合冻结模型下的日常 Team 治理 |
| [MUSE-Autoskill](https://arxiv.org/abs/2605.27366) | 包含 Agent、记忆、Skill Bank、Docker 执行和自动裁剪整套 runtime，侵入并重复 OC 现有权威 |
| [MLflow Model/MCP Registry](https://www.mlflow.org/docs/latest/genai/mcp-registry/manage-versions-and-aliases/) | 版本、alias、Draft/Active/Deprecated 和 compare 很值得借鉴，但直接引入会复制 Git/Contexture/Team Case 的内部版本与生命周期权威 |

原则是“复用工具，不引入第二个 OC”。即使采用，也只通过 MCP adapter 暴露 `propose/evaluate/vet`，
不让外部框架拥有 Team、Memory、Session、Scheduler 或 Credential authority。

## 6. 每日、每周和事件触发如何分工

本节只描述未来方案，不创建 schedule。

| 节奏 | 做什么 | 默认成本与权限 | 输出 |
|---|---|---|---|
| 每日 | 拉增量 metadata、去重、便宜规则、依赖/上游状态检查 | 尽量无 LLM；只读 | 新 Evidence、Case 更新、异常 |
| 每周 | 聚类重复模式、有限预算 proposal、replay/held-out eval、冲突合并 | 显式预算；只处理授权 Episode | `reviewable` Case 与 Team 优化报告 |
| 事件触发 | 安全告警、MCP 删除/重大版本、许可证变化、关键 Tool 连续失败 | 高优先级只读分析 | 紧急 lifecycle Case/Proposal |
| 人工更新当前 Session | 用户主动确认值得沉淀的单次经验 | 一次性 Reconcile Scope | Project Resource 或 Team draft |

周报应回答：本周出现了哪些可靠信号、哪些候选过了什么门、哪些被拒及原因、哪些等待人决策、
上次应用后的指标如何。没有可靠候选时应明确“无建议”，而不是为了周报存在而制造改动。

## 7. 与现有代码的落点关系（未来，不实施）

- `oc_app/modules/team`：拥有 TeamChangeCase、Proposal/ChangeSet、Decision policy 与 repository port；
- 现有 `DraftDecision`：兼容映射为单 Proposal Case；批准仍不等于应用；
- `suggestion_projection.py`：当前六类薄建议只作为旧 producer 的入站 compatibility adapter；
- usage、OTel、Hermes metadata adapters：改为 Evidence producers，可直接复用现有只读采集；
- learning report：成为 Case/Evidence 的查询视图，不拥有 producer 或 schedule；
- Session 模块：拥有正文，只通过 `SessionEvidencePort` 给出授权的 `EpisodeEnvelope`；
- eval：产出分数与证据，回答“跑得对不对”；Team Ops 消费它并回答“团队设计是否该改”，不重复评测实现；
- Operations/Hermes：若未来获批，拥有 daily/weekly 触发策略；Team 模块不自建 cron；
- Distribution/apply：只消费已批准 Decision，生成 PR/物化并保留回滚。

旧 `discover/evaluate/vet/apply/checkup` 不恢复为一个目录单体，而是分别成为 MCP Provider、
Team Application orchestration 和已有发布面的 adapter。

## 8. 推荐推进顺序（仅路线图）

### Phase 0：先冻结边界

- 为当前 `/learn` 写合同回归，确认工具仍可达；`uses` 声明缺口另开小改动，当前不动；
- 确定 Session 授权、脱敏、保留期和删除传播政策；
- 明确任何 optimizer 只能输出候选，不能直接写声明。

### Phase 1：统一 Case 合同

- 定义 `Brief / Evidence / TeamChangeCase / ProposalRevision / ChangeSet / Assessment / Decision / Receipt`；
- 把当前 Draft 映射为单 Proposal Case，把 suggestion projection 降为兼容入口；
- 让 Cockpit 治理页能查看 why、graph/file diff、影响、评测、风险、Decision 和 Receipt timeline。

### Phase 2：恢复旧 team-ops 的确定性能力

- MCP Registry 发现 adapter；
- `skills-ref` 结构校验；
- Cisco scanner + license/dependency/source pin 安全证据；
- usage + routing confusion + orphan/overlap 的廉价规则。

### Phase 3：只选一个自动进化 canary

- 首选 SkillOpt-Sleep，输入 reviewed `tasks-file`/标准 Episode，不直接 harvest provider 私库；
- 只选一个低风险、已有 verifier 的 Skill；
- staged proposal 转为 `revise` Candidate，禁止 `adopt`；
- 用 no-skill/current/candidate 三组 held-out 对照。

### Phase 4：整包 Skill 与外部方法论

- 对带 scripts/references/assets 的 Skill 试用 SkillHone 风格全目录 diff 和隔离 eval；
- 对新方法论试用 SkillAlchemy，产出 `add` Candidate；
- 所有上游固定 revision、保存许可、来源和安全证据。

### Phase 5：退休与应用后验证

- 建立 disable canary、restore、retire 状态；
- 应用后继续观测真实激活、成功率、成本和回滚；
- 经验证的候选才计入 Team 改进收益。

## 9. 成功指标与否决条件

核心指标：候选 precision、人工接受率、held-out 增益、关键回归率、从信号到决策耗时、
应用后实际激活率、单位收益成本、回滚率、陈旧能力清理率、证据覆盖率。

直接否决以下方案：

- 从所有 Agent 私有目录无差别抓 Session 正文；
- LLM 无 verifier 就改写并自动发布；
- 周期到了就必须产生建议；
- 零使用即自动删除；
- optimizer 同时拥有评测集和被优化 Skill 的可写面；
- 外部框架接管 Team/Memory/Scheduler/Credential authority；
- 用 MCP 抹平 Role/Skill/Tool 的业务语义。

## 10. 最终决策建议

采用“**OC 治理内核 + 多个无权 MCP 提案器**”而不是选择一个新的自进化平台。

- **搜索**：官方 MCP Registry + approved GitHub sources；SkillAlchemy 负责从开放资料提出方法论 Skill；
- **进化**：SkillOpt-Sleep 先做 Session mining canary，SkillRevise/SkillHone 按是否有 verifier、
  是否需整包修改分别选用；
- **校验**：Agent Skills `skills-ref` + Cisco scanner + OC 自己的 deterministic/held-out eval；
- **下线**：usage、替代关系、风险和评测共同产出 `disable/retire` 候选，人工审核；
- **知识组织**：通过 MCP 接入，通过 Contexture Role/Skill/Tool 索引，通过 Cockpit 全景树查看；
- **主动学习**：保留人工触发，但来源消费统一进入 Reconciliation，不再保留独立 `/learn` 状态机；
- **后台建议**：未来恢复时只产生候选和报告，不自动改变 Team。

这套抽象既保留了旧 `team-ops` 最重要的日常运营能力，也让任何新论文或开源组件都只需实现
少量标准 MCP 方法就能替换、比较和下线，不再把一次研究选择固化成 OC 的新核心。
