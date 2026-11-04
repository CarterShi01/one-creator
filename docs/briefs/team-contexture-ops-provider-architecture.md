# Team Ops：Contexture-first 的开源组件拼装架构

> **Session 来源边界已更新。** 本文的 Provider 选择、候选优化、评测与治理链继续成立；Session inventory、
> delta、授权、Coverage 和后台触发统一归
> [`Agent Source Reconciliation`](agent-source-reconciliation-terminal-spec-and-plan.md)。SkillOpt 等 Provider
> 只接收 reviewed taskset，不自行 harvest Provider 私有目录，也不创建独立 learning checkpoint。
>
> **状态：目标架构已进入第一期实施。** 当前已接入 SkillOpt-Sleep，后台任务仍直接复用其原生 cron；
> 其余 Provider 仍是后续扩展选择。`/learn` 在 Reconciliation 迁移前保持当前行为，终态只作为
> `current session + Project/Team target` 的兼容 preset。Contexture 类声明仍是 Team 唯一事实；本文不引入
> Team Blueprint、第二套 Role/Skill/Tool 模型或新的通用工作流引擎。
>
> 调研底稿见
> [`team-operations-evolution-research-and-architecture.md`](team-operations-evolution-research-and-architecture.md)，
> 被否决的 Blueprint 方案见
> [`team-clean-target-architecture.md`](team-clean-target-architecture.md)。

## 0. 决策

OC 不选择 SkillHone、SkillOpt、GEPA 或任何另一套“自进化平台”作为新核心。正确结构是：

1. Contexture `Team -> Ops -> Role / Skill / Tool` 定义团队运营的稳定语义和渐进式披露；
2. Agent、Cockpit、人为 API 和 Team 后台 Routine 调用同一组 Team Ops application use case；
3. SkillAlchemy、SkillOpt、SkillHone 等只作为可替换的内部 MCP Provider，完成真正的搜索、生产、优化、
   校验或评测；
4. 外部组件只能返回产物、测量和运行收据，不能做 Decision，不能直接修改 Contexture 类声明；
5. OC 自己只写协议翻译、权限、预算、路由、组合、溯源和审核胶水，不重写第三方算法、评测器、扫描器、
   Git UI 或调度器。

一句话表达：

```text
Contexture 定义“Team Ops 会做什么”
外部 MCP Provider 实现“这一步具体怎么做”
Team Ops Application 决定“这次允许谁做、花多少、结果去哪里”
```

## 1. 两类 MCP 必须分开

“一切皆 MCP”在 Team 中有两种完全不同的用途。

### 1.1 Team 运营 MCP

用于发现、生产、优化、校验和评测 Team 本身。例如 SkillAlchemy、SkillOpt、Cisco Skill Scanner。
它们位于 `team/ops` 后面，是**建造 Team 的工具**，默认没有 Team 写权限。

### 1.2 Team 业务 MCP

治理通过后，某个外部 command、plugin 或服务成为 Team 日常工作的正式能力：

- 可执行 operation 声明为 Contexture `Tool`；
- 方法论声明为 Contexture `Skill`；
- 最终由 Profile/Role 通过类组合获得；
- MCP endpoint 只是 Tool 的运行绑定。

它们是**Team 建好以后使用的工具**。

一个组件可以先作为运营 Provider 帮助生产候选，候选审核通过后再形成业务 MCP，但两者的权限、版本和
生命周期不能混为一谈。

### 1.3 外部形态怎样统一成 MCP

| 外部形态 | MCP 包装 | 进入 Contexture 后的语义 |
|---|---|---|
| function / command | MCP `Tool` | 一个稳定 Tool contract 的 Provider 实现 |
| 文档、报告、产物目录 | MCP `Resource` / resource link | Skill 的 reference，或一次 Run 的 artifact |
| plugin / CLI suite | 一个 MCP Server，暴露多组 Tools/Resources | 仍按每个 operation 绑定，不把整包插件变成 Role |
| 外部 method / Agent Skill | 隔离 agent runner + MCP Tool | 经过生产/审核后成为 Contexture Skill；不把上游 prompt 当 Team 真相 |

Contexture Skill 继续拥有 OC 中的程序知识和渐进式披露。MCP prompt/server instructions 可以帮助 Provider
内部运行，但不能取代 Team 的 Skill 声明。

## 2. Contexture 中的准确位置

现有 `Team(Role)` 下的 Profiles 继续表达业务队形；`Ops(Role)` 升级为 Team 的完整内部运营入口，而不是
一个平铺的 roster 查询与 Draft 列表。

`Ops` 是元 Role，不是可派工的 Profile，不声明 Hand；它的作用是组织 Team 运营知识和调用边界。

```text
Team (Role)
├── Profiles...                         业务团队
└── Ops (Role)                          Team 内部运营元角色
    ├── Inspect (Role)                  看清现在是什么
    │   └── inventory-health (Skill)
    ├── Discover (Role)                 找缺口与外部方案
    │   ├── capability-discovery (Skill)
    │   └── upstream-watch (Skill)
    ├── Develop (Role)                  主动学习、生产、适配、进化
    │   ├── external-method-to-skill (Skill)
    │   ├── session-to-skill (Skill)
    │   └── capability-to-mcp (Skill)
    ├── Govern (Role)                   比较、校验、审核、下线
    │   ├── candidate-assessment (Skill)
    │   └── lifecycle-governance (Skill)
    └── Operate (Role)                  Routine、Run、Provider 健康
        └── team-routine-operations (Skill)
```

这里的职责映射是：

- **Role**：运营职责和渐进式导航边界；
- **Skill**：一条可复用的运营方法，例如“从外部方法论生产 Skill”；
- **Tool**：稳定业务动作，例如 `author-skill`、`evolve-skill`、`scan-skill`；
- **MCP Provider**：Tool 背后可替换的实现，不把供应商名字固化为 Team 的业务语义。

所以不应声明 `RunSkillOpt`、`RunSkillHone` 这类面向供应商的顶层 Tool。应声明：

```text
evolve-skill(target, evidence, verifier, budget, provider_hint?)
```

默认由 policy 选择 Provider；只有调试、对照实验或人工明确要求时才传 `provider_hint`。

## 3. 三种入口，一套底层逻辑

```text
Agent
  -> Runtime MCP
  -> Contexture team/ops Tool ---------┐
                                       │
Human                                 v
  -> Cockpit / HTTP ------------> TeamOpsApplication
                                       │
System                                 │
  -> TeamRoutine -> Schedule trigger --┘
                                       │
                                       v
                              Ops Skill / Recipe
                                       │
                              Provider binding policy
                                       │
                                       v
                     internal MCP Provider(s), isolated
                                       │
                                       v
                    artifact / assessment / run receipt
                                       │
                              DraftDecision / review
```

三种入口只负责不同的触发体验：

- Agent 通过 Contexture 渐进发现并调用；
- 人在 Cockpit 中选择目标、参数、Provider 偏好与预算；
- System 由 TeamRoutine 带固定 reviewed taskset、budget、权限上限和触发条件调用。Session 来源范围与
  Coverage 由 Reconciliation 的 SyncBinding 决定，TeamRoutine 不读取 Provider 历史。

它们最终进入同一个 application command。不得为 Cockpit、Agent Role 和 schedule 各写一套业务逻辑。

## 4. 最小拼装抽象

不再建立一套复杂的 TeamChange 领域语言。组件接入只需要四个概念，其中前两个直接使用 Contexture：

| 概念 | 所在层 | 含义 |
|---|---|---|
| `Ops Skill` | Contexture | 一种完整运营方法，是 Agent、人和 Routine 共用的语义引用 |
| `Ops Tool` | Contexture + Team API | 一个稳定、可授权的业务动作 |
| `Provider Binding` | OC App adapter / deployment | 某个 Ops Tool contract 由哪个 MCP endpoint/tool 实现 |
| `TeamRoutine` | Team Ops application | 对固定 reviewed evidence 运行某个 Ops Skill 的后台配置：trigger、budget、authority |

每次执行只产生普通 `RunReceipt`。审核继续复用 Team 的 Draft/Decision 线路；Provider 不拥有另一套治理对象。

`Ops Skill` 的正文供 Agent 渐进式披露；它指向的 application recipe 负责确定性地组合 Tool contract 和 gate。
两者共享同一个 Skill ref，但不要求后台 worker 解释自然语言 `SKILL.md`。recipe 只是薄编排，交给现有
Runner 执行；它不是第二套 Team 模型，也不是新造的通用 workflow engine。

### 4.1 Provider Binding 不是新的 Registry

外部发现使用官方 MCP Registry；OC 内部不重建 marketplace。内部只保留一份很薄的绑定声明：

```yaml
id: skillopt-sleep
upstream:
  repository: https://github.com/microsoft/SkillOpt
  revision: <pinned-commit-or-release>
  license: MIT
transport:
  endpoint_ref: mcp://team-ops-providers/skillopt-sleep
provides:
  - contract: team.skill.evolve/v1
    tool: evolve_skill
runtime:
  image_digest: sha256:...
  input_mount: read-only
  output_mount: scratch-only
  network_policy: model-provider-only
  secret_policy: named-allowlist
limits:
  allowed_actions: [evolve, history, schedule, unschedule]
  forbidden_actions: [adopt, auto-adopt]
```

MCP 原生 `initialize`、`tools/list` 和 JSON Schema 负责机械发现；绑定声明只补充 MCP 本身没有表达的
上游 revision、许可、信任级别、运行隔离和 OC contract 映射。

### 4.2 不用一个万能 JSON 抹平组件能力

每个 Ops Tool 有自己的版本化 contract，例如：

```text
team.capability.discover/v1
team.skill.author/v1
team.skill.evolve/v1
team.artifact.validate/v1
team.behavior.evaluate/v1
```

未来增加 wiki consolidation、Role boundary analysis 等新能力时，可以增加新的 namespaced contract；不修改
一个封闭 enum，也不把所有输入强塞进 `dict[str, any]`。

所有 contract 只共享很小的运行信封：

```yaml
request:
  operation_ref: team.skill.evolve/v1
  target_refs: [...]
  input_artifact_refs: [...]
  constraints: {...}
  budget: {...}
result:
  run_ref: run://...
  provider_ref: skillopt-sleep@<digest>
  output_artifact_refs: [...]
  assessment_refs: [...]
  metrics: {...}
  provenance: {...}
```

组件原生 report、trace、PR diff 和中间文件作为 artifact 原样保留；OC 只抽取 UI 和 gate 必需的摘要，不重写
它们的内部数据模型。

## 5. 外部组件放在哪一阶段

### 5.1 建议接入矩阵

| 组件 | 阶段/contract | Contexture 中看到什么 | 实际接入方式 | 定位 |
|---|---|---|---|---|
| [官方 MCP Registry](https://github.com/modelcontextprotocol/registry) | `capability.discover` | `Discover/capability-discovery` 的搜索 Tool | 极薄 MCP adapter 消费官方 REST API | MCP 一级发现源；元数据不是安全背书 |
| GitHub/批准来源 | `capability.discover` | 同一个搜索 Tool 的 source filter | 复用现有 GitHub connector | Skill、Role 方法论和源码发现源 |
| [SkillAlchemy](https://github.com/agentsope/SkillAlchemy) | `skill.author` | `Develop/external-method-to-skill` | 把上游 Agent Skill 装入隔离 authoring runner，再以 MCP 暴露；收取 `output/` | 外部资料/论文/仓库到 Skill 草稿的首选 canary |
| CreateSkill / skill-creator 类 meta-skill | `skill.author` | 同一个 author Tool | 作为轻量交互式 authoring runner | 已有明确 brief 时的快速生产；不承担开放世界研究 |
| [SkillOpt-Sleep](https://github.com/microsoft/SkillOpt) | `skill.evolve` | `Develop/session-to-skill` | 优先复用上游 MCP；否则封装 CLI。只喂 reviewed `--tasks-file`，读取 `--json` 和 staging | Session 回放型 Skill 进化的默认 canary |
| [SkillRevise](https://github.com/HKUST-KnowComp/skillrevise) | `skill.evolve` | 同一个 evolve Tool 的 verifier 模式 | 封装 CLI/manifest；输入 trace + verifier，收取 best skill 与 utility report | 冷启动或失败明显、已有 verifier 的定向修复 |
| [Trace2Skill](https://github.com/Qwen-Applications/Trace2Skill) | `skill.evolve` | 同一个 evolve Tool 的 trace-pool 模式 | 隔离封装官方 evolver CLI，保留其 parsed records 与中间 patch | 多条成功/失败轨迹的并行局部 patch 与冲突合并；实验 Provider |
| [SkillHone](https://github.com/Tencent/SkillHone) | `skill.evolve` + `behavior.evaluate` | `Develop` 与 `Govern` 下的整包优化 Skill | 作为独立 lab runner；取回 folder diff、PR/eval artifact | 修改 `SKILL.md + scripts + references` 的重型 Provider；不引入第二治理 UI |
| [Hermes self-evolution](https://github.com/NousResearch/hermes-agent-self-evolution) | `skill.evolve` | session-to-skill 的 Hermes 专项 Provider | 隔离 CLI，输入 Hermes/授权 SessionDB，收取 candidate/report | 仅用于 Hermes 特有行为；当前公开实现主要是 Skill 文件，不做总引擎 |
| [RethinkSkill](https://github.com/HKUST-KnowComp/rethinkskill) | `behavior.evaluate` / experimental evolve | `Govern/candidate-assessment` 的实验模式 | 使用 preflight、bounded run 和 provider adapters | 对比优化策略、验证多轮增益的研究实验台，不放进默认日任务 |
| [GEPA](https://github.com/gepa-ai/gepa) | 底层 `text.optimize` | 默认不直接显示供应商 Tool | 通过 `optimize_anything` 或上游 MCP adapter，被专项 Provider 调用 | 算法层；Hermes 等已使用时不再套一层 OC 自研 optimizer |
| [Agent Skills `skills-ref`](https://github.com/agentskills/agentskills) | `artifact.validate` | `Govern/candidate-assessment` 的结构 gate | 直接封装 CLI，返回确定性结果 | 所有 Skill candidate 的必跑结构门 |
| [Cisco Skill Scanner](https://github.com/cisco-ai-defense/skill-scanner) | `artifact.validate` | 同一 assessment Skill 的安全 gate | CLI/Python SDK MCP adapter，保存 JSON/SARIF | 所有外部/生成 Skill 的必跑安全门；通过不等于可信 |
| [Promptfoo](https://github.com/promptfoo/promptfoo) | `behavior.evaluate` / redteam | assessment Skill 的行为/红队 gate | 只运行批准的 config 模板，隔离 CLI，收取 JSON | 中高风险或网络型 Skill 的可选行为评测；它自身不是 sandbox |
| [WikiSkill](https://arxiv.org/abs/2608.27454) | 未来 `knowledge.consolidate` | 未来可增加 Develop Skill | 当前只跟踪论文和极新的社区实现，等待官方/成熟实现后再封装 | 采用“经验—Wiki—Skill”分层思想，但现在不自行复刻算法 |

### 5.2 Provider 不是越多越好

一次运行不会把所有组件串行跑一遍。选择规则应是确定性的：

```text
外部资料 -> 新 Skill                  SkillAlchemy
清楚 brief -> 快速新 Skill            skill-creator
已审 Session + 文本 Skill             SkillOpt-Sleep
失败 trace + 明确 verifier             SkillRevise
多条 trace + 需要冲突合并              Trace2Skill（实验）
整包 Skill + scripts/references        SkillHone
Hermes 专属 Skill                      Hermes self-evolution
比较优化策略/论文复现                  RethinkSkill
通用文本搜索且专项工具都不适合          GEPA（最后选择）
```

先选最窄、最成熟、最符合输入证据的 Provider；只有对照实验才并行跑多个 Provider。

## 6. 业界组件怎样被“粘成”完整线路

### 6.1 外部成熟方法论进入 Team

```text
MCP Registry / GitHub approved sources
  -> SkillAlchemy 产出 Skill folder
  -> skills-ref 结构校验
  -> Cisco scanner 安全扫描
  -> Promptfoo 或现有 eval 做行为验证（按风险）
  -> TeamOpsApplication 创建 Draft
  -> 人工 Decision
  -> PR 修改 Contexture Skill/Tool/Profile 类声明
  -> 现有 compile / distribution
```

若来源本身是 command、function 或 plugin，则 authoring 同时产生两件候选：

1. 运行能力包装成内部 MCP，并声明 Contexture Tool；
2. 正确使用这组 Tool 的方法论声明为 Contexture Skill。

Provider 只负责生成候选包和证据；是否进入哪个 Role 仍由 Team 的类组合和人工审核决定。

### 6.2 Session 回流优化已有 Skill

```text
授权 Session refs
  -> Session owner 脱敏/归一为 reviewed tasks or traces
  -> SkillOpt-Sleep（默认）/ SkillRevise（有 verifier）/ Trace2Skill（多 trace）
  -> current vs candidate held-out eval
  -> skills-ref + Cisco scanner
  -> Draft + 人工审核
```

禁止 SkillOpt 自行 harvest 所有 Provider 私有目录；禁止调用 `adopt`、`auto-adopt`。Session evidence 先由
Reconciliation 形成 reviewed taskset；TeamRoutine 可以对这份固定 taskset 调度优化，但不拥有 source
cursor。OC 的 Draft/Decision 负责批准。

### 6.3 整包 Skill 维护

```text
目标 Skill folder 的临时 clone
  -> SkillHone isolated lab
  -> folder diff + regression result + native decision history
  -> 结果导回 OC Run/Draft
  -> Cockpit 审核；必要时 deep-link 原生 artifact
```

SkillHone 的 Forgejo/Issue/PR/Wiki 可以作为一次实验的原生 artifact，不成为 OC 的 Team 真相、Cockpit 替代品
或第二套长期治理状态机。

### 6.4 后台发现与更新建议

```text
Reconciliation SyncBinding
  -> 增量来源/Session -> reviewed taskset 或 Draft
TeamRoutine
  -> Schedule/Provider trigger
  -> 对固定 reviewed taskset 调用 Contexture Ops Skill recipe
  -> 最窄 Provider + gates
  -> 无有效结果则静默
  -> 有可信结果才创建/更新 Draft，等待人审
```

建议的 Routine 只引用业务 Skill，不引用供应商命令：

```yaml
routine: session-skill-improvement
skill_ref: team/ops/develop/session-to-skill
trigger: {kind: daily, hour: 2, minute: 0}
taskset_ref: team-taskset://reviewed/example
provider_policy: default
budget: {time: 30m, candidate_limit: 3}
authority_ceiling: propose
```

因此未来把 SkillOpt 换成更好的组件，只改 Provider binding/policy，不修改 Routine、Cockpit 或 Contexture
运营语义。

## 7. 外部组件的引入流程

每个新工具只经过以下六步，不建设一个新子系统：

1. **Pin**：锁定上游 repo、commit/release、license 和依赖 lock/image digest；
2. **Wrap**：已有 MCP 直接绑定；只有 CLI/library/Agent Skill 时，使用
   [官方 MCP SDK](https://github.com/modelcontextprotocol/python-sdk) 和通用隔离 runner 做极薄 MCP 包装；
   wrapper 只负责参数、进程、退出码和 artifact 路径翻译，不复制上游算法；
3. **Contract test**：验证 MCP schema、固定 fixture、超时、取消、错误和产物完整性；
4. **Sandbox canary**：只读输入、scratch 输出、网络/secret allowlist，禁止仓库写入；
5. **Bind**：把 Provider tool 绑定到一个已有 Ops Tool contract；若是全新运营能力，才新增 Contexture Tool/Skill；
6. **Promote/retire**：对比质量、成本、延迟和稳定性后调整默认 binding；旧 Provider 可下线，不迁移 Team 模型。

三种变化的成本因此不同：

| 变化 | 需要修改什么 |
|---|---|
| SkillOpt 被更好的 Skill optimizer 替换 | Provider binding + contract test |
| 新增一种 Wiki consolidation 能力 | 新 contract + Contexture Ops Tool/Skill + Provider binding |
| 某 Provider 生成的新能力进入业务 Team | Draft/PR 修改正常的 Contexture Role/Skill/Tool 类声明 |

## 8. OC 中的物理边界

目录仅表达所有权，不要求本轮实施：

```text
oc_app/capabilities/team/
├── role.py                           Team Contexture 根
└── ops/
    ├── role.py                       Ops 元 Role 与子 Role
    ├── inspect.py
    ├── discover.py
    ├── develop.py
    ├── govern.py
    └── operate.py                    Contexture Skill/Tool 声明；只调用 TeamAPI

oc_app/modules/team/
├── api/ops.py                        三类入口共享的 command/query
├── application/
│   ├── ops_service.py                use case、权限、候选与 TeamRoutine 投影
│   └── ops_ports.py                  Provider/存储 ports
├── adapters/ops_filesystem.py        Team Ops 运行元数据
└── providers/skillopt_sleep/         allowlisted MCP server + client；没有优化算法
```

关键纪律：

- `oc_app/capabilities/team` 仍是 Team 声明源；
- `oc_app/modules/team` 不复制 Role/Skill/Tool 图，只做查询投影和 Team Ops application；
- 第三方源码、虚拟环境和重依赖不放进 Team domain；
- SkillOpt 第一期的实际时钟可以继续复用上游原生 cron；它只触发固定 taskset 的优化，不承担 Session
  来源同步。Reconciliation 的持续触发统一引用 Schedule owner，不在 Team 增加 source worker；
- Git/PR、Contexture compile、Distribution 和 Audit 继续各自拥有原有事实。

## 9. Cockpit 如何展示这些组件

外部 Provider 不应再增加 Team 一级 Tab。四个用户页面中的位置是：

- **全景**：在 `team -> ops -> develop -> session-to-skill -> evolve-skill` 节点详情中显示当前 Provider
  binding、版本、来源、健康和替代项；业务 Role 的 Tool 节点同样显示其 MCP binding；
- **建设**：用户选择目标和方法，系统解释为何选择 SkillAlchemy/SkillOpt/SkillHone，可在高级选项中做对照实验；
- **审核**：只看 current/candidate、来源、Provider 版本、扫描/评测和原生产物链接，不操作 Provider 内部 UI；
- **运行**：管理 TeamRoutine、Run 历史、成本、失败、Provider 健康、暂停与立即运行。

用户心智始终是“我在发现/生产/优化一个 Team 能力”，不是“我在操作十几个开源工具”。

## 10. OC 必须自己保留的最小胶水

OC 只保留不可外包的七件事：

1. Contexture Role/Skill/Tool 语义与类组合；
2. Ops Tool contract 和 Provider binding；
3. Agent/Human/System 三入口的统一授权；
4. Session/source/secret/network 的数据权限；
5. budget、timeout、并发和 Provider 选择策略；
6. artifact/provenance/run receipt 到 Draft 的连接；
7. 人工 Decision、PR、compile、distribution 和 rollback 的既有边界。

明确不造：

- Skill author/evolve 算法；
- 通用 eval/redteam/scanner；
- 第二个 MCP/Skill marketplace；
- 第二个 Git/PR/审核 UI；
- 第二个 scheduler/workflow engine；
- 第二份 Team graph 或 Role/Skill/Tool 存储；
- 在没有成熟开源实现时自行复刻 WikiSkill。

## 11. 推荐的第一组拼装顺序

第一期只接 SkillOpt-Sleep：固定 Git revision，仅使用 reviewed tasks-file、stage-only 与原生 cron，真实候选
仍进入人工审核。`skills-ref`、Cisco Skill Scanner、Registry、SkillAlchemy、SkillHone 等不为追求“组件
齐全”一起接入；等第一条线路积累真实 RunReceipt 和候选后，再按缺口逐个增加。WikiSkill 等待官方或经
验证的成熟实现，不因论文新而在 OC 中复刻。
