# Team：从用户交互到底层模块的纯净目标设计（已否决）

> **状态：已否决，未实施。** 本文错误地把 Team 重建成独立 Blueprint 领域，再把 Contexture 降为编译目标，
> 与 OC 当前“Contexture 类声明本身就是 Team”的定位冲突。2026-08-31 经 Founder 明确否决；不得作为
> 后续实现或架构依据。下一版必须先裁清 Contexture Team 本体、`oc_app` 封装、内部 Team Ops 和 Agent
> 暴露面的边界。
>
> 开源组件与论文取舍见
> [`team-operations-evolution-research-and-architecture.md`](team-operations-evolution-research-and-architecture.md)。

## 0. 最终结论

Team 对人的一级结构固定为四个页面：

```text
Team
├── 全景：当前 Team 是什么
├── 建设：下一版 Team 怎么形成
├── 审核：现在需要人决定什么
└── 运行：变更是否落地、Team 是否健康、自动化是否正常
    ├── 发布与观察
    ├── 自动化
    └── 健康与生命周期
```

天/周级后台任务需要被管理，但**不增加第五个 Team 一级 Tab**。频率只是触发方式，用户真正管理的是
“自动化为什么存在、看什么、花多少预算、产出什么、是否健康”，因此归入 `运行 → 自动化`。

只有当 OC 建设跨 Team、Project、Memory 等模块的通用自动化控制中心时，才应在 OC Shell 增加全局
`自动化` 页面；Team 页面只展示 `scope=team` 的投影。

产品层只要求用户理解三个对象：

- `Capability`：Team 当前拥有的 Role、Skill、Tool、Resource、MCP 及关系；
- `Team Case`：一次需要研究、建设、审核、应用或关闭的 Team 事项；
- `Signal`：一次运行观察、外部发现、评测结果或人工反馈。

后台还需要 `Automation Policy`，但它是控制 Team 运转的管理对象，不是第四种能力内容。

最小闭环是：

```text
人工意图 ─┐
          ├─> Team Case ─> Candidate Team Blueprint ─> 人工决定 ─> Release
运行信号 ─┘                                                        │
       ^                                                           v
       └────────────────────── Runtime Signal <────────────────────┘

Automation Policy 只负责按时或按事件触发 observe / discover / build，
产物仍回到 Signal 或 Team Case，不能绕过审核直接改 Team。
```

## 1. 页面结构

### 1.1 全景

回答“现在是什么”：

- 当前生效 Team Blueprint 的 Role / Skill / Tool / Resource / MCP 全景；
- Role 职责树、共享能力引用、反向依赖和运行健康叠层；
- 节点详情包含说明、当前 revision、来源、关系、使用与最近 Signal；
- 从任一节点可发起建设 Case，但不能直接在图上删除或改写声明。

### 1.2 建设

回答“下一版怎么形成”：

- 能力需求与缺口；
- 外部 Role / Skill / MCP 方案发现；
- 人工经验或 Session 的 Skill 抽象；
- Skill 生产、修订、合并、拆分和 Role 设计；
- 外部 command / function / plugin 的 MCP 包装；
- candidate variants、评测进度和 current/candidate 比较。

建设页以 Team Case 为工作单位，不按“搜索、生产、自进化”拆出多个孤立模块。

### 1.3 审核

回答“现在要我决定什么”：

- 只出现需要人工授权、补充判断或接受风险的 Case；
- 默认按高风险、gate failed、stale decision、等待时长排序；
- 一屏回答 why、current/candidate、影响面、checks、回滚方案和下一动作；
- Decision 精确绑定 candidate digest，候选改变后旧批准自动失效；
- 不提供 bulk approve、bulk retire、bulk apply。

审核是治理最集中的交互面，但治理规则贯穿全景、建设、审核和运行，不再把所有 Team Ops 塞进一个
“治理”大页。

### 1.4 运行

回答“有没有真的生效，以及是否持续正常”。

`发布与观察` 展示 stable/candidate、发布进度、canary、promote、abort、rollback 和应用后验证。

`自动化` 展示 Team 领域的自动策略：

| 列表信息 | 详情与动作 |
|---|---|
| 目标、范围、触发方式 | 输入授权、Provider 流程、required gates |
| 下一次运行、最近一次运行 | 运行历史、产出的 Signal / Case / digest |
| 最近有效产出 | time/token/cost/concurrency budget |
| healthy / failed / paused | 立即运行、暂停、恢复、编辑、停用 |

Cron 表达式属于高级设置。默认使用“每天”“每周一”“事件触发”等业务化表述。自动化列表的 badge 只强调
失败、持续无输入、预算超限和等待人工恢复，不因“今天正常跑完但无建议”打扰用户。

`健康与生命周期` 展示当前 Team 的质量、使用、路由混淆、安全、上游变化、低频关键能力和退役观察；
问题一旦需要判断，就形成或关联 Team Case，并进入建设或审核。

## 2. 能力模型：底层是图，界面可投影成树

Role 层级是一棵树，但 Skill、Tool、Resource 和 MCP Provider 会被多个 Role / Skill 共享，所以完整 Team
不能用纯树持久化。权威模型应是一个有类型的图，Cockpit 再为用户投影出“可展开的树 + 引用节点”。

### 2.1 五种节点

| 类型 | 领域语义 |
|---|---|
| `Role` | 职责、边界和能力组合；不是运行中的 Agent |
| `Skill` | 可复用的方法、程序和知识包 |
| `Tool` | 给 Agent 使用的稳定可调用合同 |
| `Resource` | 可发现、可读取但不主动执行的内容合同 |
| `MCPProvider` | Tool / Resource 的外部或内部执行端点及版本、权限、健康信息 |

“一个 Role 实际上主要依靠一个或几个 MCP”可通过关系清楚表达，但不能把 Role 与 MCP 合并成同一种节点：
Role 说明为什么和怎样工作，Skill 说明方法，Tool/Resource 说明可用接口，MCPProvider 说明由谁执行。

### 2.2 三种核心关系

```text
contains      Role -> Role                         职责层级
uses          Role|Skill -> Skill|Tool|Resource   语义依赖
provided_by   Tool|Resource -> MCPProvider        执行绑定
```

初版只把这三种关系作为权威边。反向依赖、影响面、Role 拥有的全部能力等均由它们派生。未来增加关系类型必须
有新的业务语义和校验规则，不能把任意字符串边写入图。

### 2.3 不可变 revision 与 Team Blueprint

```yaml
CapabilityRevision:
  capability_ref: skill:incident-diagnosis
  digest: sha256:...
  artifact_ref: artifact://sha256/...
  contract: {...}
  provenance: {...}

TeamBlueprint:
  digest: sha256:...
  based_on: sha256:...
  nodes:
    - ref: role:devops
      revision: sha256:...
      lifecycle: active
    - ref: skill:incident-diagnosis
      revision: sha256:...
      lifecycle: active
  edges:
    - {type: uses, from: role:devops, to: skill:incident-diagnosis}
```

- Capability 内容 revision 不可原地修改；修改产生新 digest。
- Team Blueprint 是完整 Team 拓扑的不可变快照。
- `draft/candidate` 是 Case 与 Blueprint 的关系，不是 active Capability 的模糊生命周期。
- 生效 Blueprint 内的生命周期只保留 `active / deprecated / disabled / retired`。
- 多节点引入、拆分、合并、换 MCP、重新绑定，都表现为 base Blueprint 与 candidate Blueprint 的差异。

因此底层不需要把 `add/revise/merge/split/bind/unbind/retire` 设计成一套企图覆盖未来所有运营行为的中心
操作符。它们可以继续作为用户意图标签；权威事实是两个不可变 Blueprint 以及可验证的 diff。

## 3. Team Case：所有建设与改变的工作单位

### 3.1 最小结构

```yaml
TeamCase:
  id: tcase_...
  intent:
    problem: "支付故障排查每次都重新摸索"
    desired_outcome: "形成可复用诊断 Skill"
    acceptance: [...]
  source_refs: [manual://..., session://..., signal://...]
  subject_refs: [role:devops]
  owner: principal:...
  risk: medium
  stage: building
  candidate_refs: [tcandidate_...]

Candidate:
  id: tcandidate_...
  case_id: tcase_...
  base_blueprint: sha256:...
  target_blueprint: sha256:...
  hypothesis: "..."
  assessment_refs: [...]
  rollback_target: sha256:...
  provenance: {...}

Decision:
  subject_ref: candidate:tcandidate_... # 或 case:tcase_...
  subject_digest: sha256:...
  result: approve_candidate | reject_candidate | request_revision | dismiss_case | accept_risk
  scope: {...}
  reason: "..."
  actor: principal:...
```

每个 Candidate 都不可变。修改候选就创建新 Candidate，旧 Decision 不会被悄悄复用。Candidate 可以是完整
Blueprint 的内容寻址引用；存储层可以额外保存 patch 以节省空间，但 patch 不是业务权威。
`approve_candidate` 必须绑定 Candidate 与 target Blueprint digest；`dismiss_case/accept_risk` 可以绑定没有
Candidate 的 Case revision。

### 3.2 Case 生命周期

```text
intake -> building -> review -> releasing -> observing -> closed
             ^          │           │            │
             └─ revision┘           └─ failed ───┘
```

- `intake`：问题、需求或 Signal 已被捕获；
- `building`：发现、生产、适配、包装、评测或生成候选；
- `review`：已有满足最小 readiness 的 Candidate，等待人判断；
- `releasing`：已授权，正在编译、分发或 rollout；
- `observing`：已经应用，等待效果验证；
- `closed`：verified、rejected、dismissed、accepted-risk、rolled-back 或 no-change。

阶段只回答 Case 现在位于闭环哪里；具体工作步骤归 workflow run，避免在 Team 中复制一套任务引擎。

### 3.3 Case 不一定产生变更

一次外部搜索、低使用 Signal 或人工问题可以经过研究后以 `no-change`、`not-a-team-problem` 或
`accepted-risk` 关闭。没有 Candidate 不等于流程失败，也不能为了填表而制造一条虚假建议。

## 4. Signal：观察事实，而不是建议

```yaml
Signal:
  id: tsignal_...
  kind: usage | quality | routing | security | upstream | discovery | human | eval
  fingerprint: sha256:...
  subject_refs: [skill:incident-diagnosis]
  source_ref: session://... | eval://... | registry://... | run://...
  window: {...}
  facts: {...}
  severity: medium
  confidence: 0.87
  privacy: metadata | redacted | approved-content
  digest: sha256:...
```

Signal 是不可变 envelope，原始 Session、日志、评测集和 Registry 记录仍归各自 owner。Signal 可以：

1. 只作为历史观察保存；
2. 关联已有 Case；
3. 满足去重与阈值政策后创建新 Case。

Signal 永远不能直接改 Blueprint。所谓“建议”只是“带有下一步解释的 Signal”或“由 Signal 发起的 Case”，
不再成为另一套长期对象。

### 4.1 Blueprint 生效与 Release 的边界

批准 Candidate 只产生 `ReleaseRequest(target_blueprint, rollback_blueprint, scope)`。Distribution 拥有实际
compile、publish、deploy、canary、rollback 以及每个环境当前部署的 Blueprint digest；Team 通过 receipt 和
opaque release ref 组成 Release projection。

所以 `approved` 不是 `active`。全景默认展示 Distribution 确认已生效的 Blueprint；如果 approved target、
Contexture compiled index 和 deployed digest 不一致，运行页显示 drift，而不是任选一个宣称为真相。

## 5. Automation Policy：Team 语义与调度执行分离

### 5.1 Team 拥有“为什么跑、跑什么”

```yaml
AutomationPolicy:
  id: taut_...
  objective: "每周发现值得评估的新 MCP 能力"
  scope_query: {...}
  trigger_ref: schedule://...
  workflow_ref: workflow://team-discovery/v2
  providers: [mcp-registry, source-vetter]
  input_policy: {...}
  required_gates: [...]
  budgets: {time: ..., tokens: ..., cost: ..., concurrency: ...}
  output_rules:
    - record_signal
    - attach_by_fingerprint
    - open_case_when: {...}
  authority_ceiling: propose
  state: active | paused | retired
```

Team 拥有目标、范围、输入授权、预算、输出规则和最高权限，因为这些具有 Team 业务语义。

### 5.2 通用模块拥有“什么时候跑、这次跑得怎样”

- Schedule 拥有 cron/event trigger、next run 和触发历史；
- Workflow/Runner 拥有 attempt、retry、pause、timeout 和实时状态；
- Provider 拥有具体搜索、生产、进化或评测算法；
- Team 只保存稳定 ref，并把有效结果接回 Signal、Case、Assessment；
- Audit 保存不可变操作收据。

初始 `authority_ceiling` 最高为 `propose`：自动化可以观察、附加证据、建 Case、准备 Candidate，但不能自己
批准或切换 active Blueprint。未来即使支持低风险自动应用，也应由人预先批准一条有 scope、budget、expiry
和 rollback 的独立政策，而不是给 Provider Team 写权限。

### 5.3 建议的首批策略

| 周期 | 策略 |
|---|---|
| 日级 | 新 Session/usage 增量归纳、失败与路由混淆检测、Provider 健康与安全快检 |
| 周级 | 外部 Role/Skill/MCP 发现、重复与过宽职责分析、生命周期复核、深度 replay/held-out 实验 |
| 事件级 | 上游版本/许可/安全变化、required gate regression、rollout 指标恶化 |

每次运行可以生成一份便于浏览的 digest，但 digest 是 Signal 与 Case 的投影，不是新的治理真相源。

## 6. OC 的模块边界

### 6.1 Team 是一个 owner Module，不按四个页面拆成四套事实

```text
oc_app/modules/team/
├── api/                 跨模块 Command、Query、DTO、Error
├── domain/
│   ├── blueprint        CapabilityRevision、TeamBlueprint、图不变量
│   ├── case             TeamCase、Candidate、Decision、readiness policy
│   ├── signal           Signal、fingerprint、correlation policy
│   └── automation       Team AutomationPolicy、budget/output policy
├── application/
│   ├── panorama         当前图与节点详情查询
│   ├── build            discover/author/adapt/evolve/evaluate 编排
│   ├── review           review queue、Decision、risk policy
│   └── run              release、observe、rollback、automation control
└── adapters/
    ├── repositories     Blueprint/Case/Signal/Policy ports
    ├── contexture       Blueprint 编译与只读 Index projection
    ├── providers        MCP finder/builder/evaluator/observer adapters
    └── projections      Cockpit query model
```

目录名只是职责示意。关键原则是：`Team Ops` 不再是一个同时拥有 schedule、session、eval、Git、Provider 状态
和建议文件的杂物模块；它成为 Team Application 的运营用例集合。

### 6.2 外部 owner 与权威

| Owner / Port | 拥有的事实 | Team 保存什么 |
|---|---|---|
| Team | Blueprint、Case、Candidate、Decision、Signal envelope、AutomationPolicy | 权威对象 |
| Artifact / Git | Capability package 与不可变内容 | digest / artifact ref |
| Contexture | 编译后的发现与调用模型 | 不反向成为治理数据库 |
| Session Provider | 原始 Agent / Session / Episode | 授权摘要或 opaque ref |
| Evaluation | suite、run、sample result、measurement | Assessment ref 与 gate summary |
| Schedule | trigger、next run、触发历史 | trigger ref |
| Workflow / Runner | attempt、retry、pause、日志、实时状态 | workflow/run ref |
| Distribution | compile、publish、deploy、rollback、各环境 active digest | receipt 与 release ref |
| Account / Gateway | credential、principal、provider access | policy ref，不复制 secret |
| Audit | 不可变跨模块操作记录 | audit ref |
| Cockpit | 无业务事实 | 只读 projection + Command 调用 |

模块间只通过公开 API、稳定 ref、幂等键和收据协作，不共享 Repository，不复制对方状态机。

## 7. Contexture 与 MCP 的准确位置

### 7.1 Contexture 是 Team Blueprint 的编译目标

```text
Team Blueprint
  -> graph/domain validation
  -> Contexture compiler
  -> Role / Skill / Tool / Resource Index
  -> Distribution
  -> Runtime MCP / Hand
```

Contexture 继续负责能力语言、渐进披露、依赖注入与 Agent 调用；Team Domain 负责 Blueprint、变化理由、审核、
生命周期和自动化政策。Cockpit 全景读取同一个 Blueprint/Index 投影，不维护第二棵手工 Team 树。

### 7.2 “一切皆 MCP”是适配原则，不是领域同质化

外部方法论、command、function、plugin 和优化器都可以包装成 MCP，但根据职责进入两条不同线路：

1. **Team 工厂 Provider**：帮助 discover / produce / evaluate / observe，只向 Team 返回受限产物；
2. **Team 运行 Capability**：治理通过后成为 MCPProvider 节点，其 operation 由 Tool/Resource 暴露给 Role。

首批标准 Provider 能力保持小而正交：

```text
discover(scope, query, budget)       -> Signal[] + ArtifactCandidate[]
produce(case, inputs, constraints)   -> ArtifactCandidate[]
evaluate(candidate, suite, budget)   -> Assessment
observe(scope, window, budget)       -> Signal[]
```

内部 Port 定义语义合同，MCP adapter 只负责协议翻译。Provider 不能输出 Decision、不能切 active Blueprint、不能
绕过 credential policy 读取 Session 全文；未知输出 schema 必须 fail closed。

## 8. 四条端到端线路

### 8.1 主动建设或 `/learn`

```text
人工意图 / 授权 Session ref
-> open Team Case
-> reuse search / produce / evolve
-> Candidate Blueprint
-> Assessment
-> 审核
-> Release
-> post-release Signal
```

`/learn` 只是 Case 的一个入口，不拥有独立学习状态机，也不依赖日/周自动任务。

### 8.2 后台发现与自进化

```text
AutomationPolicy due
-> Schedule trigger
-> Workflow run
-> observer/finder/builder/evaluator Provider
-> Signal
-> 去重后 attach existing Case 或 open new Case
-> 最多准备 Candidate
-> 人工审核
```

### 8.3 外部能力 MCP 化

```text
需求 Case
-> 发现与来源/许可/安全验证
-> MCP wrapper artifact
-> Tool/Resource contract
-> Skill method
-> Role uses relation
-> 一个 Candidate Blueprint
-> 审核、发布、观察
```

### 8.4 下线与恢复

```text
usage/security/upstream Signal
-> lifecycle Case
-> 影响与替代分析
-> Candidate Blueprint(deprecated/disabled/retired + rewiring)
-> 审核
-> rollout observation
-> verified 或 rollback 到 stable Blueprint
```

零使用不能直接删除能力；低频但关键、没有替代、仍被依赖等事实必须进入 Assessment。

## 9. API 与事件形状

### 9.1 面向页面的 Query，不面向页面复制 Domain

```text
get_panorama(active_release, filters)
list_build_cases(filters)
list_review_queue(filters)
get_case(case_id, sections)
list_releases_and_rollouts(filters)
list_automation_policies(filters)
get_automation_run(policy_id, run_ref)
list_health_signals(filters)
```

### 9.2 用例化 Command，不提供通用对象 PUT

```text
open_case
request_build
attach_signal
select_candidate
record_decision
request_release
promote_release
rollback_release
create_or_update_automation_policy
pause_or_resume_automation
run_automation_now
triage_signal
```

所有写命令必须有 principal、expected revision、idempotency key；外部 side effect 采用 outbox/saga，并以
Receipt 结束，避免“数据库显示成功但 Provider/Distribution 实际失败”。

## 10. 十二类需求如何被最小模型覆盖

| 运营需求 | 主要承载 |
|---|---|
| 1. 全景与发现 | Blueprint + Panorama projection |
| 2. 能力需求与缺口 | Case.intent |
| 3. 外部搜索与情报 | Automation/Provider -> Signal/Case |
| 4. Role 设计 | Candidate Blueprint 的 Role/contains/uses |
| 5. Skill 生产 | ArtifactCandidate + Candidate Blueprint |
| 6. Tool/MCP 接入 | Tool/Resource + provided_by + MCPProvider |
| 7. Team 结构与能力组合 | Blueprint graph |
| 8. 质量验证与 readiness | Assessment + review policy |
| 9. 发布、配备与渐进启用 | Release + Distribution receipt |
| 10. 运行运维 | Run projection + Signal |
| 11. 学习与持续进化 | learn/automation -> Case -> Candidate |
| 12. 生命周期与退役 | lifecycle diff + Decision + Release |

十二项是需求检查表，不是十二个页面、十二张表或十二个后台服务。四个页面、三个用户对象和一个自动化控制
对象已经覆盖全部需求。

## 11. 必须守住的不变量

1. 每个 Team/运行环境至多有一个由 Distribution 确认的 active Blueprint；Contexture 图、Cockpit 全景和
   runtime manifest 都必须对应同一 digest。
2. Capability revision、Candidate、Signal、Decision 和 Receipt 不可原地改写。
3. Decision 必须绑定精确 Candidate/target digest；candidate 改变即重新审核。
4. Provider 和后台自动化默认最高只能 `propose`，不能直接改变 active Blueprint。
5. `approved`、`distributed`、`active`、`observing`、`verified` 是不同事实。
6. 原始 Session、Eval、Schedule、Workflow、Credential 和 Git/Artifact 仍由各自 owner 管理。
7. 图上任何直接编辑都必须先形成 Case/Candidate；没有旁路写入口。
8. 树只是图的交互投影；共享 Skill/Tool/MCP 不能被复制成多个逻辑对象。
9. 自动化运行“无建议”是正常结果；失败、stale、budget exceeded 才需要干预。
10. 所有应用和回滚都指向完整 Blueprint digest，确保原子性、可审计和可恢复。

## 12. 设计取舍

本设计有意不引入：

- 一套穷举 Team 运营语义的万能操作符；
- 独立 Suggestion、Finding、Report、Learning Job 等长期业务对象；
- Team 自己的 cron 引擎、任务引擎、评测引擎、Git 平台或第二个 Provider UI；
- 自动优化器直接修改 Skill 文件或 active Team；
- 纯树形权威存储；
- 把四个页面机械拆成四个 owner Module。

复杂度被放在正确的位置：用户只看 Capability / Case / Signal；Team Domain 用不可变 Blueprint 与 Candidate
保证正确性；Schedule、Workflow、Eval、Distribution 和 MCP Provider 各自保持可替换。
