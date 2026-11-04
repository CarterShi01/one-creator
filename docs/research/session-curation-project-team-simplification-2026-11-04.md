# Session 沉淀、Project 文档与 Team 演进的统一产品抽象

> ⚠️ 研究与未来工作交接文档：本文记录 2026-11-04 的产品裁决、现状摸底和候选封装，供以后重新立项。
> Founder 已明确本轮只记录、不实施。它不是已经生效的设计 canon，也不授权直接绕过现有
> Project/Team 治理写入真相源，或预先创建新的跨域内核。
> 实施完成并通过真实闭环验收后，应把稳定结论写回 `docs/design/`、相关 ADR、handbook 与 runbook。

- **记录日期：** 2026-11-04
- **状态：** 产品方向已确认；作为未来 TODO 保留，2026-11-04 不实施
- **讨论范围：** 统一 Session 工作记录、Project 长期文档、Team 能力与组织治理、Cockpit 极简入口
- **核心目标：** 用户只表达“把最近工作沉淀下来”，系统把 Session 中已形成的认识整理成更清晰的
  Project 文档和 Team；技术阶段、Provider 与落点选择不成为用户负担

### 本轮补充裁决：先收敛产品面，不预设新内核

这次讨论首先是产品信息架构，不是建立第二套 Curation 领域模型的决定。现有 Runtime Center、Session Provider、
`/learn`、Project Knowledge、TeamLearning/TeamAcquisition 和治理回执仍是底层基础。未来重新立项时应先证明这些
现有能力不能完成目标，再增加最小缺失合同；本文后面的 `WorkCurationApplication`、`CurationRun` 等只代表
候选封装，不是开工前提。

用户需要稳定理解的只有三个位置：

```text
运行中心        我最近做过什么；统一维护 Session 原材料
Project · 沉淀  这些工作应该留下什么项目知识
Team · 沉淀     这些工作应该让团队学会什么
```

Project 和 Team 最终仍产出更清晰的现有文档、Role、Skill 与职责，不新增平行真相源。

## 1. 一句话结论

OC 应把“沉淀”提升为面向 Session 的统一用户动作：系统读取当前或最近一段已授权的 Session，提取值得长期
保留的事实、决定、方法和问题，与现有 Project 文档和 Team 声明对照，再形成可审核的 Project 文档候选或
Team 改进候选。

产品层不再把“沉淀 / 挖掘 / 升级”当成三个平级入口：

- **沉淀**是用户意图：把最近工作中值得复用的东西留下来；
- **挖掘**是系统内部动作：从 Session、当前文档和 Team 中识别候选与缺口；
- **整理**是存量维护意图：重整已有 Project 文档或 Team；
- **升级**是完成后的结果，不是用户必须理解或选择的一条工作流。

最终产品心智应收敛为：

```text
不同机器、Agent 和产品入口产生 Session
                  ↓
      运行中心统一索引工作记录
                  ↓
       Project / Team 点击“沉淀”
                  ↓
系统生成 Project 文档候选 / Team 改进候选 / 无需处理结论
                  ↓
               用户确认
                  ↓
       Project 文档和 Team 变得更清晰
```

## 2. 为什么要改变原来的三个 Team 入口

最初设想把 Team 运营封装为“沉淀团队 / 挖掘团队 / 升级团队”。现有 TeamOps 确实可以承载这三类工作，
但这三个词混合了不同层级：

| 词 | 真实层级 | 是否应该是一级用户入口 |
|---|---|---:|
| 沉淀 | 用户希望保存本次工作的长期价值 | 是，且应跨 Project/Team |
| 挖掘 | 分析 Session、内部事实或外部材料的手段 | 否，属于引擎步骤 |
| 整理 | 清理已有长期真相的维护动作 | 是，但应放在 Project/Team 上下文内 |
| 升级 | 改动应用并验证后的业务结果 | 否，属于状态与结果 |

如果继续把三者做成 Team 里的三个 Tab，会产生两个问题：

1. 用户在开始前就要知道结果应该落到 Skill、Role、外部方案还是组织调整；
2. Project 文档与 Team 学习继续成为两条割裂的产品链，而 Session 明明是它们共同的证据来源。

更高一层的统一抽象不是“Team 如何治理”，而是“工作结束后，如何把 Session 中的长期价值送到正确真相源”。

## 3. 目标用户体验

### 3.1 一个能力，按上下文自动选择范围

```text
当前 Session      [沉淀本次工作]
运行中心          [查看全部工作记录]
Project 页面      [沉淀] [整理项目]
Team 页面         [沉淀] [整理团队]
```

- 从 Session 发起时，默认只分析当前 Session；
- 从 Project 发起时，默认分析该 Project 自上次成功沉淀以来的已授权 Session；
- 运行中心统一索引当前用户可见的跨机器、跨 Agent Session，负责检索、追溯与排除，不要求用户先勾选原材料；
- “整理项目 / 整理团队”分析的是存量真相，可以把近期 Session 作为证据，但不以新增内容为唯一目标。

时间窗口、Session 列表、Project 范围可以放入高级选项，不能成为普通用户完成工作的前置表单。

### 3.2 用户不预选落点

沉淀结果按长期真相源自动分组：

```text
本次沉淀发现 3 项

Project 文档
- 更新《认证架构设计》：补充已确认的 token 生命周期
- 新增 ADR：浏览器不保存长期凭据

Team
- 为安全审查 Role 增加“凭据泄漏排查”Skill

无需沉淀
- 4 项一次性调试过程

[全部确认] [逐项查看]
```

用户不需要先选择 Project Resource、Project Git、文种、Role、Skill、Provider、checker、taskset 或 backend。
系统读取现有策略和绑定后决定候选形态，只在确实无法推断 Project 或高影响选择时问一个问题。

### 3.3 一键开始，不等于静默改写真相

“沉淀”按钮授权系统开始分析并生成候选，不应该直接修改长期文档或 Team 声明。

- 普通 Project 文档候选可以批量确认；
- Team Role、Skill、Tool、Binding 和退役变更必须保留现有治理门；
- Role 删除、重命名、Project Type 依赖变化等高影响操作必须显示影响范围并单独确认；
- 没有值得沉淀的内容是成功结果，不应为了显得有产出而创建低价值文档或 Skill。

## 4. 现有系统摸底

### 4.1 `/learn` 已经是统一分流原型

`oc_app/capabilities/commands/bodies/learn.md` 已定义人工策展入口：回顾当前 Session，先判断内容属于
Project memory/doc/note/resource，还是 Team skill/command/MCP/plugin/role/binding/hook/retirement 候选，
并要求人确认后才写入。它还明确指出 skill/team 只是其中一种落点，不能把 `/learn` 默认理解为“炼 Skill”。

这证明“一个入口、系统分流、多个 owner 真相源”在现有产品语义中已经成立。缺点是它仍是一次 prompt 驱动的
人工命令，没有统一的持久运行记录、增量游标、批量候选和 Cockpit 产品入口。

### 4.2 Project 已有长期文档权威和提升治理

当前 Project 只有一套长期目录 `Project Resource`，产品、设计、ADR、调研、runbook、reference 按
Project document policy 唯一路由到 Project Resource 或 Project Git。Task 结论通过
`ProjectKnowledgeApplication` 形成候选、保留来源、经审核后应用：

- Project Resource 候选批准后由应用写入，并产生 digest/target receipt；
- Project Git 候选批准后产生 application manifest，等待 Agent 写入和 commit receipt；
- `expected_target_etag`、revision 与 idempotency key 已提供并发和去重基础；
- `ProjectKnowledgePublication` 已规定只选择未来任务仍有价值的 Root findings；若没有长期价值，不创建候选。

现有缺口：

- 候选只能从唯一 Root Task 的 Context 产生，普通 Project Session 不能安全进入同一提升链；
- 没有跨 Session 的统一沉淀任务；
- 没有 Project 文档健康、重复、冲突、陈旧引用和结构重组扫描器；
- 当前 Project Cockpit 主要展示文档目录和“待沉淀”审核队列，没有“沉淀当前工作 / 整理项目”的意图入口。

### 4.3 Team 已有学习、建设和治理内核

`TeamLearning` 已能按日/周读取有界 Session 历史、生成推荐、去重并把人确认的推荐送入
`TeamAcquisition`。`TeamAcquisition` 已有候选搜索、固定版本、结构/安全检查、适配提案、目标 Hand 验证、
Draft、Decision 和 delivery receipt 投影。Contexture Team 声明仍是唯一 Team 结构事实，Provider 只能产生
证据和候选。

现有缺口：

- Session 学习只读取有限的最近 Session，并以 transcript digest 作为粗粒度已处理判断；
- “授权范围”仍主要是自由文本，缺少机器执行的 Project/时间/Session scope；
- 推荐指纹主要基于标题和目标，缺少与当前 Team/Project 文档的语义对账；
- usage、Work 结果、Project Type 反向依赖尚未组成真正的 Team 整理诊断器；
- 当前 Cockpit 仍暴露“角色与能力 / 能力建设 / 治理 / 学习任务”以及 Provider、routine、taskset 等底层词。

### 4.4 Runtime Center 已是跨机器 Session 汇合面的雏形

当前“工作台 → 运行中心 → 全部现场”已经联合读取 Runtime Authority，可分页汇总不同机器、Agent、Workspace、
Project 和 Task 的 Session，并按“需要接管 / 正在协作 / 可以继续 / 最近完成”分组；现有筛选已覆盖机器、Agent、
Workspace 和 Project。这意味着统一 Session 看板不是从零建设，首选路径应是把“全部现场”产品化为长期可检索的
“工作记录”，而不是另建平行页面。

当前仍有三类产品缺口：

- 语义偏实时运维，只强调现场状态，没有表达 Session 是以后沉淀与学习的原材料；
- Resident Hermes Chat、Notebook Agent 等用户可见 Session 仍有各自索引，尚未进入统一目录；
- 缺少内容可读性、学习授权、排除策略和“被哪些沉淀结果引用”的元数据，但正文不应因此复制进 Runtime Center。

统一目录应只做有权限的联合索引：保存或投影 Session ref、来源、时间、状态、机器/Agent、Project/Task 归属、内容
可用性和整理引用；正文继续留在原 Provider，真正沉淀时按需读取。内部技术 run 默认隐藏，只有能代表用户工作的
Session 进入普通视图。

### 4.5 共同基础已经足够，先验证封装缺口

现有系统不需要第二份 Project 文档模型、第二份 Team 模型或第二份 Session 存储。产品目标可以先由 Runtime Center
统一索引和现有 owner application 组合完成。只有当恢复、幂等、跨 owner 回执等真实 journey 证明现有记录无法
协调时，才引入只拥有“本次沉淀过程”的最小 application coordinator。

## 5. 候选内部封装（不是当前决定或开工前提）

### 5.1 条件式 `WorkCurationApplication`

如果未来复用现有 application use case 后，仍无法稳定协调一次跨 Project/Team 的沉淀，可以引入轻量工作沉淀
应用层。名字可以在详细设计时调整；无论是否建立独立 application，下列职责边界都应保持：

```text
WorkCurationApplication
├── 读取有界、已授权的 Session / Task 证据
├── 提取长期候选
├── 对照当前 Project 文档与 Team 声明
├── 生成可审核 proposal
├── 把 proposal 分派给 owner application
└── 聚合 owner 回执，不拥有最终正文或 Team 声明
```

它不是新的知识真相源、通用工单库或工作流引擎。Project 文档仍由 Project owner 管，Team 声明仍由 Team owner
管，Session 正文仍由 Provider/Session owner 管。

建议端口：

```text
SessionEvidenceReader
TaskEvidenceReader
ProjectBindingResolver
ProjectResourceSearch
ProjectKnowledgePort
TeamCatalogReader
TeamEvolutionPort
ExternalDiscoveryPort       # 条件触发，不是默认入口
CurationRepository          # 仅在现有记录不足时增加；只存运行、摘要、proposal 和 owner refs
```

### 5.2 可选的 `CurationRun` 最小记录

```text
CurationRun
- curation_id
- actor_ref / tenant_ref
- source_session_refs
- source_task_refs
- project_ref?
- evidence_window { since, until, cursor }
- evidence_digest
- authorization_receipt
- baseline_refs { project_docs_digest, team_digest }
- extracted_claims[]
- proposals[]
- owner_refs { promotion_ids[], construction_ids[], draft_ids[] }
- checkpoint
- status / revision / created_at / updated_at
```

`proposal` 至少需要：

```text
- proposal_id
- target_kind: project-document | team-change | no-action
- action: create | update | merge | split | bind | unbind | retire
- target_ref?
- title / rationale
- source_refs[]
- before_digest?
- candidate_digest
- impact_refs[]
- confidence / unresolved_questions[]
- owner_ref?
- decision?
```

若确有必要建立这份记录，它只能协调一次沉淀。正文候选应尽早进入现有 Project Task draft 或 Team construction；
长期不得在 Curation 与 owner 中保存两份可独立修改的正文。如果现有 owner record 与 receipt 已能满足恢复和追溯，
则不应为了模型完整而新建 `CurationRun`。

### 5.3 标准执行阶段

```text
1. Capture     固定 Session 范围、绑定、授权和 digest
2. Extract     提取事实、决定、方法、失败、证据和开放问题
3. Reconcile   与已有 Project 文档、Task findings、Team 声明对账
4. Route       选择 Project 文档、Team 改进或 no-action
5. Prepare     生成独立候选、diff、来源和影响
6. Review      人确认、修改、忽略或稍后处理
7. Apply       由 Project/Team owner application 应用
8. Verify      回读目标、保存 receipt；Team 按需以新 Session 验证行为变化
```

这些是内部阶段。普通用户只看到“正在整理 / 需要确认 / 已沉淀 / 未发现需要整理的内容 / 失败可重试”。

## 6. Session 证据边界

### 6.1 不把 transcript 当长期真相

现有 handbook 已明确 transcript 不是 Task Context。统一沉淀必须继续遵守：

- **Task 绑定 Session：** 先形成 Task findings/acceptance，再由 Root Task 进入 Project knowledge promotion；
- **Project 绑定但无 Task 的 Session：** 生成受控 `CurationEvidence`，再创建 Project 候选；
- **无 Project 绑定的 Session：** 只有在能证明跨项目复用价值时提出 Team 候选，否则询问一次 Project 或 no-action；
- **一次性调试、闲聊、已经存在于当前文档的内容：** no-action；
- **Notebook：** 继续代表用户主动阅读和思考的原始材料，不默认由 Session 自动生成 Notebook 正文。

### 6.2 `CurationEvidence` 必须可验证

普通 Project Session 要进入长期提升链，不能简单放宽 `ProjectKnowledgeApplication` 接受任意 transcript。
应增加结构化、不可伪造的证据封装：

```text
CurationEvidence
- evidence_ref
- actor / tenant / project binding
- session refs and bounded window
- content digest
- redaction/policy version
- authorization receipt
- extracted claim refs
- retention deadline
```

Project candidate 只引用这份 evidence；Session 正文在候选完成或过期后按策略删除，只长期保留 digest、引用和
必要摘录。机器必须实际执行 scope，不能把用户填写的一段“我授权……”自由文本当访问控制。

### 6.3 增量游标

“沉淀最近工作”应以每个 scope 的成功 checkpoint 为默认起点，而不是永远重读最近 N 个完整 Session。

- collection cursor 与 processed cursor 分开；
- 候选持久化或明确 no-action 后才推进 processed cursor；
- 失败重试复用相同证据窗口；
- Session 新增消息只处理新增 window，不因全文 digest 变化重复消费全部历史；
- 用户可手动选择“重新分析”，但产生新的 attempt 并保留旧结论。

## 7. Project 文档整理器

新增只读 `ProjectDocumentReconciler`，读取 Project 文档清单、正文摘要、稳定引用、document policy、Task/Session
证据和 Git/Resource 回执，输出建议，不直接写文档。

第一阶段至少识别：

- 同主题重复文档；
- 同一事实或决策在多处冲突；
- Session/Task 已形成稳定结论但长期文档没有承接；
- ADR 已被替代但状态或引用未更新；
- design/product/runbook/reference 文种明显错位；
- 文档引用不存在或指向已退役对象；
- 单篇文档过度混合多个长期主题，适合拆分；
- 多篇碎片适合合并；
- 已有目标文档只需局部更新，无需再新建一篇。

边界：

- 不能仅因文档很久没改就判定过期；
- 事实差异必须展示来源，模型只能解释冲突，不能凭空选择真相；
- create/update 第一阶段可一 proposal 对一个目标文档，使用 target etag 防止覆盖并发编辑；
- merge/split 涉及多个目标时要么拆成有 group ref 的多 proposal，要么等到有明确原子/补偿合同后再自动应用；
- Project Git 必须继续走 manifest + commit receipt，不把 HTTP 成功当成写入完成。

## 8. Team 整理器

新增只读 `TeamReconciler`，组合：

- 当前 Contexture Role/Skill/Tool/Hand 图和声明摘要；
- 最近的 Curation、Team draft、decision、apply/verify receipt；
- Work 的 Role 分配、完成、失败和返工证据；
- Skill/MCP usage 及其 freshness；
- Project Type 对 Team Role 的强制依赖；
- 结构信号：孤儿能力、薄职责、重复描述、职责重叠、缺少 owner、失效 binding。

它输出 `improve / equip / merge / retire / diagnose` 等现有 Team construction，不创建第二种 Team change。

Role 删除、重命名或职责收窄必须生成 Project Type 反向影响列表、迁移建议和回滚方式。模型可提出“职责可能重叠”
等假设，但 Role、binding、usage、Project dependency 和版本差异必须来自确定性读面。

## 9. 外部“挖掘”的位置

默认沉淀只分析 Session、当前 Project 文档和当前 Team。外部搜索是条件步骤：

```text
Session 显示重复能力缺口
        ↓
当前 Team 没有可复用能力
        ↓
系统建议继续寻找外部方案
        ↓
复用现有 DiscoverySources 固定版本、扫描、适配和目标验证
```

外部挖掘可以在高置信 capability gap 下按既定预算自动开始，也可以停在“继续寻找方案”的一次确认；无论哪种，
GitHub、MCP Registry、npm、Hermes Hub、Provider 和 checker 都不成为一级产品概念。

进入 Team 前仍必须具备：来源、固定 revision/digest、许可判断、结构与安全检查、目标 Hand 行为验证、人审和
应用后验证。外部搜索命中不等于可安装，也不等于 Team 已升级。

## 10. UI 与信息架构

### 10.1 运行中心成为统一 Session 工作记录

统一 Session 看板应直接成为“工作台 → 运行中心”的默认首页，不再新增一个全局导航入口：

```text
工作台
└── 运行中心
    └── 工作记录（默认）
        ├── 需要处理
        ├── 进行中
        ├── 可以继续
        └── 历史记录
```

现有固定“执行现场”导航应降为上下文页面：用户从某条 Session 点击“进入现场”后打开，离开后返回原 Session。
“自动化现场”优先作为来源筛选或进入全局“自动化”的关联视图；“运行配置”属于高级管理能力，应折叠或进入系统面，
不与日常工作记录平级。

默认列表只展示标题、Project、状态、最后活动时间和继续/查看动作；机器、Agent、Workspace、Task、手动/自动来源、
Provider ref 与授权事实放在筛选器和详情中。普通筛选保留 Project 与状态，机器、Agent、Workspace 放“更多筛选”。

```text
运行中心 · 工作记录                                  ＋ 开始新工作
搜索 Session        [全部项目] [全部状态] [更多筛选]
需要处理 3 · 进行中 5 · 可以继续 8 · 最近未整理 21

Session 标题        Project       状态       最后活动       动作
资料核验             product       进行中     10 分钟前      进入
登录问题修复         cockpit       已完成     昨天           查看
```

“最近未整理”是按 Project/Team scope checkpoint 计算的提示，不把一个 Session 粗暴标成全局“已学习”。同一 Session
可以分别支持 Project 文档与 Team 改进，并保留各自 owner ref。运行中心负责原材料的检索、追溯、排除和内容可用性，
不负责直接生成或批准 Project/Team 产物。

### 10.2 Session 来源范围

目标目录至少考虑：

- Workbench/Agent 的手动、Task 和自动化 Session；
- 不同机器、Agent 与 Workspace 上属于当前用户可见范围的 Session；
- Resident Hermes Chat、Notebook Agent 等用户可见工作 Session；
- 未来其他 Provider 的工作 Session，只要能提供稳定 ref、授权读和来源元数据。

默认不展示内部子 Agent、健康检查或纯技术执行 run；若它们被用户工作明确引用，可在高级来源中追溯。Session 正文
仍由各 Provider/owner 持有，统一看板不复制 transcript，只在授权沉淀时按需读取。

### 10.3 Session / Today 发起动作

- Session 结束区可提供“沉淀本次工作”；
- Today 可提示“自上次沉淀以来 N 个 Session”，但不另建 Session 管理面；点击后进入对应 Project/Team 沉淀；
- 运行中只显示范围、阶段和取消/稍后；底层 trace 放技术详情；
- 结果按 Project 文档 / Team / 无需处理分组；
- 支持全部确认和逐项处理，但高影响 Team 变更不能混入低风险批量确认。

### 10.4 Project

“沉淀”应从当前“内容 → 沉淀审核”的深层结果页上移为具体 Project 的一级产品入口。为了保持极简，一个“沉淀”页
内承载两个用户意图即可：

```text
Project
├── 概况
├── 内容
├── 工作
└── 沉淀
    ├── 从最近工作沉淀
    └── 整理现有项目文档
```

现有“沉淀审核”继续承载 `ProjectKnowledgePromotion` 结果，但不再要求用户先理解或进入“内容”才找到入口。
“整理项目”不是文件管理器的别名：它必须展示重复、冲突、缺口、建议 diff 和来源，最终仍使用现有文档 policy、
promotion、etag 与 receipt。

### 10.5 Team

Team 普通用户面保留能力全景，并把“沉淀”提升为一级产品入口：

```text
Team
├── 团队（Role / Skill / Tool 的当前全景）
└── 沉淀
    ├── 从最近工作沉淀团队能力
    └── 整理现有团队
```

现有“能力建设 / 治理 / 学习任务”不再要求普通用户逐级导航。建设、外部发现、验证、审核和运行是同一改进记录的
内部阶段；Provider、routine、taskset、digest、run id 留在高级详情与运维视图。底层仍复用
TeamLearning/TeamAcquisition 与现有治理门。

### 10.6 待确认不是第四个领域

Today 或全局注意力面可以聚合 Project promotion 与 Team draft，但它只是“需要我确认”的状态队列。点击后返回
对应 Project/Team owner 记录，不创建中央审批真相源。

## 11. 权限、安全和可靠性

### 11.1 权限建议

至少区分：

- `curation.analyze`：读取授权 Session 并准备候选；
- Project 普通写/knowledge propose/knowledge decide：沿用 Project owner；
- `team.optimize`：准备 Team construction；
- `team.govern`：决定 Team draft；
- `team.activate`：若未来自动应用，使用独立 service identity/权限，不把 govern 隐式等同 activate。

统一入口不能扩大任何 owner application 的权限。Curation 只得到创建 proposal 所需的最小权力。

### 11.2 幂等与并发

- Curation start 以 actor + scope + evidence window 形成 request key；
- proposal 以 source digest + target ref + candidate digest 去重；
- 写 Project 文档保留 target etag；
- Team construction 保留 revision/controller generation/change digest；
- 跨 owner 分派采用 owner ref + receipt 协调，不宣称分布式 exactly-once；
- 刷新、进程重启或 Provider 超时后先回读 Curation 和 owner 状态，再决定重试。

### 11.3 应用与验证

Project 与 Team 都应投影统一但不混淆的状态：

```text
proposed → approved → applying → applied → verified
                         ↘ failed / rolled_back
```

Project Resource 直接应用仍要回读 target/digest；Project Git 要 commit receipt；Team 要声明/release/binding receipt，
并在高价值场景以新 Session 验证行为是否改变。Decision 与 Apply 必须是独立事实，即使用户只确认一次并授权后台
自动执行。

## 12. 未来工作包（本轮不实施）

Founder 已决定 2026-11-04 只把方向记录为 TODO。以后重新开启时按依赖推进，但先验证现有能力复用，不把“新建
Curation 内核”当作默认第一步，也不能只改导航和文案形成假入口。

### W0：产品面冻结与复用审计

- 在最新 `origin/master` 重新画出 Runtime Center、Project、Team 的用户层级，冻结普通用户只见的入口和文案；
- 复核 Runtime Center Session pagination、Provider 可见性、Project/Task binding、Project Knowledge、
  TeamLearning/TeamAcquisition 与现有治理回执；
- 枚举 Workbench、Chat、Notebook 等用户可见 Session 来源，区分用户工作与内部技术 run；
- 为“统一工作记录 → Project/Team 沉淀”逐步映射现有 use case，形成复用/缺口矩阵；
- 只有恢复、幂等或跨 owner 回执存在已证明缺口时，才决定是否需要 `WorkCurationApplication`、新权限或新记录。

出口：产品 IA、来源范围、权限、部分失败、正文按需读取和 owner 边界有可评审详细设计；不要求这一阶段写代码。

### W1：统一 Session 目录与最小沉淀协调

- 优先扩展现有 Runtime Center 联合读面，统一稳定 Session ref、来源、时间、机器/Agent、Project/Task、内容可用性；
- 支持跨来源分页、搜索和 scope 过滤，同时保留每个 Provider 的授权与 partial/unavailable 事实；
- 不复制 transcript；沉淀时按需读取有界证据，并保留 redaction、retention 与授权回执；
- 支持 current Session、Project since-checkpoint、user since-checkpoint，collection cursor 与 processed cursor 分开；
- 先复用 `/learn`、Project promotion 与 Team construction；只有现有记录无法恢复时才增加最小 Curation record。

出口：不同机器和 Agent 的 Session，以及至少一种非 Workbench 用户 Session，可以在同一目录中追溯；同一 Session
可以稳定生成零个或多个 owner proposal，刷新/重启不重复，正文不进入新的中央存储。

### W2：Project 文档沉淀与整理

- 增加受控 CurationEvidence 作为 Project promotion 来源；
- 保留 Root Task findings 的优先路径；
- 实现 ProjectDocumentReconciler 第一批确定性/模型辅助信号；
- Project candidate 展示 before/after、来源、target policy、etag 与 impact；
- 验证 Resource 和 Git 两种 application receipt。

出口：真实 Project Session 可产生并应用一项长期文档更新；并发编辑被拒绝或重新准备；无价值内容 no-action。

### W3：Team 沉淀与整理

- Curation Team proposal 接入现有 TeamLearning/TeamAcquisition，而非新建变更模型；
- TeamReconciler 接入结构、Work/usage freshness、draft/receipt 和 Project Type dependency；
- 外部 discovery 只在 capability gap 下条件触发；
- 收口 approve/apply/verify 状态与权限。

出口：同一 Session 可形成 Team 候选，经过目标验证、Decision、Apply receipt 和新 Session 行为验证；Role 高影响
改动展示完整 Project 影响。

### W4：极简产品面

- 把 Runtime Center 默认首页收敛为统一“工作记录”；“执行现场”改为从 Session 进入的上下文页；
- 自动化来源改为筛选/关联视图，运行配置降入高级或系统面；
- Session/Today 只保留就地“沉淀”提示，不建立第二个 Session 管理面；
- Project 增加一级“沉淀”，页内承载“从最近工作沉淀 / 整理项目”；
- Team 增加一级“沉淀”，页内承载“从最近工作沉淀 / 整理团队”；
- 统一候选结果页和待确认投影；
- 将 Provider、taskset、routine、checker、digest 收入技术详情；
- 保留键盘、窄屏、错误、部分可用、取消与恢复合同。

出口：普通用户完成沉淀不需要选择落点、Provider、文种或 Team change kind；必要时最多回答一个业务问题。

### W5：真实闭环验收与 canon 收口

至少完成以下真实 journey：

1. 两台机器、两个 Agent 的 Session 在运行中心统一检索，并能回到各自执行现场；
2. Resident Hermes Chat 等非 Workbench Session 在授权范围内进入同一工作记录目录；
3. 当前 Project Session → 更新一篇 Project Resource 长期文档；
4. Root Task findings → Project Git 文档 → commit receipt；
5. 多个近期 Session → 提炼一项 Team Skill 候选 → 应用 → 新 Session 行为变化；
6. 整理项目发现重复/冲突并形成可审 diff；
7. 整理团队发现 Role/Binding 问题，并显示 Project Type 影响；
8. 没有长期价值时返回 no-action，不创建垃圾候选；
9. Provider/Session/owner 写入中断后从同一记录恢复，无重复应用。

完成后把稳定模型写入 design/ADR/handbook/runbook，更新 `/learn`、Cockpit 文案和 TODO，并删除已被替代的产品说明。

## 13. 明确非目标

- 不创建第二份 Team Blueprint、Project 文档树或中央知识库；
- 不创建第二份 Session 存储或把统一索引误做成 transcript 数据仓库；
- 不引入通用工作流 DSL、拖拽编排器或新的 Task 系统；
- 不把全部 transcript 长期复制到 Curation、Project 或 Team；
- 不自动把每次 Session 总结成文档；
- 不要求普通用户先在运行中心批量勾选 Session，才能去 Project/Team 发起沉淀；
- 不以文档数量、Skill 数量或模型输出长度衡量成功；
- 不让模型自行授予审批、应用或验证成功；
- 不把 Notebook 变成系统自动生成的 Session 摘要库；
- 不因极简 UI 隐藏失败、权限不足、来源不可达或尚未应用的真实状态。

## 14. 成功指标

产品成功应以“真相更清晰、重复劳动减少”为标准，而不是产物数量：

- 用户能否在一个工作记录面检索跨机器、跨 Agent 和跨 Provider 的可见 Session；
- 从统一 Session 条目回到原执行现场或原对话的成功率，以及 partial source 是否诚实可见；
- 用户从 Session 发起到得到可判断候选的操作数和耗时；
- 候选接受、修改、忽略和 no-action 比例；
- 重复 Project 文档和冲突结论是否下降；
- 同类 Session 是否减少重复说明和重复踩坑；
- Team Skill/Role 改动是否在后续真实任务中带来可验证改善；
- 错误路由、重复应用、stale-base、回滚和权限拒绝数量；
- 用户是否仍需理解 Provider、taskset、routine、checker 等底层概念。

no-action 占比较高可能说明过滤有效，不应被当作失败。

## 15. 现有代码与文档锚点

- `oc_app/capabilities/commands/bodies/learn.md`：当前 Session 人工策展与多落点分流；
- `docs/handbook/11-information-and-knowledge.md`：Project Resource、Notebook 与唯一落点原则；
- `oc_app/capabilities/project/publication.py`：Root Task 长期知识选择；
- `oc_app/modules/project/application/knowledge_promotion.py`：Project candidate、审核、应用和 receipt；
- `oc_app/modules/project/domain/document_policy.py`：六文种与 Resource/Git 路由；
- `oc_app/modules/team/application/learning.py`：Session 学习批次与推荐；
- `oc_app/modules/team/application/acquisition.py`：Team construction、验证、Draft 与 delivery receipt；
- `oc_app/capabilities/team/ops.py`：TeamOps inspect/discover/develop/govern/operate；
- `cockpit/contract/runtime-center.ts`：当前跨机器/Agent Session 联合读模型与分页合同；
- `cockpit/web-next/src/surfaces/workbench/center-surface.tsx`：当前“全部现场”、Session 筛选与运行中心页签；
- `cockpit/web-next/src/surfaces/assistant/chat-surface.tsx`：当前独立的 Resident/Notebook Session 索引；
- `docs/adr/0130-contexture-team-ops-skillopt-provider-native-cron.md`：Contexture-first 与 Provider 权限边界；
- `docs/adr/0146-project-types-require-team-roles.md`：Project Type 对 Team Role 的强制依赖；
- `cockpit/web-next/src/surfaces/space/space-surface.tsx`：当前 Project 文档和沉淀审核；
- `cockpit/web-next/src/surfaces/operations/team-*.tsx`：当前 Team 四类技术型页面；
- `docs/TODO.md` 的“LOOP 自进化真实 Provider 实验”：真实 Team 行为变化仍需独立证明。

## 16. 以后重新立项时的首要判断

本轮不实施。未来接手 Agent 开工前应先回答并写入详细设计：

1. 哪些 Session 属于普通用户的“工作记录”，Workbench、Chat、Notebook 与内部技术 run 的纳入规则是什么？
2. 如何在不复制 transcript 的前提下提供稳定统一 ref、跨来源分页、权限同貌与原现场返回？
3. Runtime Center、`/learn`、Project Knowledge、TeamLearning/TeamAcquisition 的现有记录能否完成恢复和追溯；
   哪个具体失败案例证明还需要 `WorkCurationApplication`？
4. 普通 Project Session 的受控 evidence 由谁签发、保存多久、怎样被 Project Knowledge 验证？
5. 同一条认识同时影响 Project 文档和 Team Skill 时，如何形成两个可互相引用、但不复制正文的 owner proposal？
6. Project merge/split 的多目标改动首期是拆 proposal，还是增加有补偿的 group apply？
7. 当前 ExpertCompose 与本地 Contexture apply 语义如何统一，保证“已批准”不冒充“已生效”？
8. 哪些 Team 改动可以由一次确认授权后台 apply，哪些必须二次高风险确认？

来源、复用边界和真实缺口没有明确答案前，不应先创建新内核；权限、证据和 apply 边界没有明确答案前，可以做
只读索引与候选预览，但不应开放自动应用。
