# TeamOps 第二轮：目标驱动的能力建设与专属 Hermes 组织

日期：2026-09-05。状态：第二轮设计规格；产品方向与 Hermes 共享底座组织已确认。
本文是第二轮实施依据。首个发布切片的实现状态记录在第 14 节，未列为完成的合同仍是后续目标。
延续 [第一轮工作台设计](team-discovery-workbench-implementation.md) 的定位，替代其中尚未实现的参数式建设交互和固定阶段细节。
现行 Contexture、Module、Distribution 与部署所有权不变；第一轮实施记录作为历史保留。

阅读顺序：产品流程见第 3、10 节；工具扩展见第 4 节；后端合同见第 5、11 节；Hermes 目录见第 6、7 节；
实施与验收见第 9、12 节。除 `hermes/` 内部组织外，本轮不重设计其他一级目录的分层。

## 1. 结论与不变量

用户描述希望团队做到什么，TeamOps 使用现有声明、历史经验和外部工具，准备可审核的改动；
页面展示真实进度、产物和需要用户判断的问题。默认操作是「开始准备」与最终审核，中间无歧义步骤自动推进。
必要的业务选择不能以“无感”为由隐藏，工具名称和参数则不应成为用户完成工作的前提。

- TeamOps 是唯一的团队运营 Role：类名 `TeamOps`，Contexture 路径 `team/ops`。
- 团队 Hermes 和其他 Hand Agent 使用同一 Role、Skill、Tool；页面按钮进入相同应用用例。
- Team 模块拥有建设记录、候选、变更、证据和审核；Hermes 拥有原生会话、Agent 执行与运行回执。
- 一个资源领域默认一个专属管理入口；入口、Role、进程、Session 不是一一对应。
- Team 专属进程常驻，多项建设使用独立 Session；以后 Project 可以一个领域服务承载多个 Project 的隔离会话，
  不默认每个 Project 创建一个容器。若要求凭证或故障域强隔离，再拆部署实例。
- 保留能力全景、能力建设、审核、任务四个三级 Tab，任务页明确展示“后台发掘”。

## 2. 实施前代码核查发现

| 当前事实 | 下一轮处理 |
|---|---|
| `team-acquisition.tsx` 已有 TeamAssistant，但仅在创建并打开建设记录后挂载 | 新建页直接显示目标输入；创建记录后自动启动第一轮助手 |
| 标题、类型、来源选择及接入 YAML 占据主要页面 | 标题可从目标生成，类型由助手识别；来源自动选择，YAML 放高级详情 |
| 阶段条固定六项，应用方法通过赋值更新单一 stage | 按改动生成适用步骤；阶段完成以有效产物和回执为依据 |
| `TeamAcquisition` 已有候选、搜索、validations、events、Draft 关联 | 扩展已有记录，不另建通用工单库；validations 字段存在不代表完整行为验证已实现 |
| assistant 的 activeRun 在 React 本地 state，完成后主要刷新 Session | 由后端恢复当前运行；业务事件同时刷新记录、产物和审核，不能只刷新聊天 |
| `promote_capability` 要求 team.govern；Team 专属凭证目前按建设权限配置 | 明确拆分“准备/提交提案”和“批准提案”，不能用授予完整治理权解决 |
| 提案去重仅使用 candidate_id + 源 digest | 加入适配版本、目标绑定与验证策略；同源不同修改不应错误复用旧 Draft |
| DiscoverySources 按 source id 分支；CapabilityCheckers 固定两个 CLI 适配 | 增加小型注册接口，保留现有实现，避免每接工具改页面和核心流程 |
| Hermes Hub 搜索借用 Team API 和 hub_bridge 子进程 | 它是无需 LLM 的原生工具桥，不能依赖活跃聊天或 TeamOps prompt |
| 旧 `hermes/team_ops/` 原型曾混放 service、compose、config 和 hub bridge | 已迁入 `hermes/instances/team`、`resource_agents` 与 `integrations/skills_hub`，不保留旧入口 |
| identity 的 resident=false 表示非对话 Resident，Compose 却常驻 | 新增明确的实例、领域、运行模式字段，迁移客户端后退役歧义字段 |
| `hermes/README.md` 主要描述对话 Resident，未准确覆盖 Team 专属实例 | 更新所有权说明、布局测试和运行清单 |
| GoalRole、ProjectRole 已存在于各自 capabilities 模块 | 后续复用既有入口，不为 Hermes 另造 goal-manager/project-manager Role |

以上为源码与上一轮部署记录核查；本轮没有重新测量线上资源或执行真实模型端到端验收。

## 3. 默认用户流程

### 3.1 主动建设

首页只有一个主要输入：「希望团队增加或改善什么能力？」支持直接粘贴仓库/资料链接。
从能力全景发起时自动带入当前 Role/Skill/Tool；目标角色可选，避免一开始强制决定能力实现形态。
示例建议是填入目标的快捷方式，不是必须选择的工作流类别。

点击「开始准备」后，先持久化建设记录，再启动 Hermes。模型失败时记录仍在，可重试原记录。
重复点击通过请求幂等键避免重复建单。创建记录不依赖先调用一次模型生成标题。

```text
Team     能力全景   [能力建设]   审核 2   任务

希望团队增加或改善什么能力？
┌──────────────────────────────────────────────────────────┐
│ 帮 Researcher 补上资料核验能力，优先用已有工具。             │
└──────────────────────────────────────────────────────────┘
影响对象：Researcher（可改）                   [开始准备]

需要你处理 1       进行中 2       已完成
资料核验能力      正在检查现有能力与已收集资料
```

建设页采用两栏。默认不再常驻一栏建设列表，使用返回列表切换建设，给结果与助手留足空间。

```text
← 能力建设 / 为 Researcher 增加资料核验能力        [暂停推进]
检查现状 ✓ → 准备方案 ● → 验证效果 → 审核 → 生效确认

┌────────────────────────────────┬────────────────────────┐
│ 当前结果                       │ 团队助手               │
│ 已有检索工具可复用              │ 正在比较已有方法。      │
│ 建议：补充核验 Skill           │ 将优先复用现有工具，    │
│ 改动：新增 1 Skill，绑定 1 Role │ 只补缺少的核验步骤。    │
│                                │                        │
│ 推荐方案及理由                 │ [补充要求……          ] │
│ ▸ 其他方案                     │ [发送]                 │
│ ▸ 来源和搜索记录               │                        │
│ ▸ 适配改动与验证结果           │                        │
└────────────────────────────────┴────────────────────────┘
```

先检查已生效能力和采纳/拒绝历史，再按需查已有收集、公网和市场；用户给定链接时优先处理该链接，
仍检查是否已有同等能力。默认显示一个推荐方案及取舍，可展开少量备选，不把所有搜索结果堆给用户。
低成本、授权范围内的搜索、固定版本、适配和验证自动进行；只有缺少关键条件、出现影响目标的选择、
超出既定执行预算或需要新外部凭证时才提问。最终正式改动按已有治理要求审核。

阶段是业务概括，不是必须逐项完成的向导：装备调整可直接检查绑定及影响，优化可以直接从历史证据开始，
排查结果也可以是“无需改动”。查找、比较、适配的细步骤在“准备方案”中展开；切换候选可回到前一步。
为来源不足、工具不可用、等待用户、失败重试分别给出真实原因和一个主要下一动作。

窄屏在“结果 / 助手”之间切换。桌面默认展示助手，但完成后主要展示产物；不要求用户读聊天才能审核。
助手回答中的相关产物能直接定位卡片。问题卡片与聊天中的提问共享 request_id，答一次即可。

### 3.2 后台发掘与审核

任务以一句学习目标创建，默认日级或周级模板，范围与预算有可查看的默认值。
高级设置再展开 Session 来源、增量窗口、模型/Provider 和并发。已有任务与历史记录保留。

每次按授权范围收集增量证据，形成独立批次；没有新增证据就跳过模型调用。
游标需要区分“已收集”与“已成功处理”，失败批次可以重试，不能提前推进游标导致证据丢失。
后台输出推荐，不默认开启一批交互 Session，也不自动批准变更。

审核仍汇聚两种不同成熟度：

- 推荐：说明为什么值得做，提供“开始建设 / 合并已有建设 / 忽略”。
- 变更：展示具体差异、影响对象、有效验证及限制，提供现有批准/退回动作。

推荐进入建设时带入证据和目标，无需重新描述；退回变更继续原建设记录。
用户可以在建设详情内处理同一份审核，审核 Tab 同步更新，不强制跨 Tab 来回移动。
批准、PR 合并、部署完成、目标侧生效是不同事实；页面通过已有应用/分发回执关联到能力全景。

## 4. 开源扩展：业务动作稳定，工具按适用条件替换

固定的是建设 Pipeline 的节点协议和完成证据，不是节点内部的对话脚本或来源列表。Team Hermes 在一个节点中
可以搜索公网、阅读文档、比较市场条目、追问缺失信息，并处理 GitHub、市场、npm、MCP Registry、普通网页等
异构材料；每次自由探索最终都要调用 TeamOps 的类型化 Tool，归一为候选、固定快照、检查结果、变更、目标侧
验证或 Draft。只有这些业务产物能推进节点，聊天文本和网页搜索结果不能自行点亮阶段。

因此扩展分两层：通用网络搜索/提取负责开放世界召回，Source Adapter 负责对成熟来源做低成本、可复现的
确定性解析。新来源若能返回现有候选/组件合同，只登记或增加薄适配，不改 Pipeline 和页面；尚无专用适配的
公开来源仍可由 Hermes 调查，再通过 `import-capability` 保存公共 HTTPS 来源。涉及私有凭证、安装或执行的新
协议仍需显式 Provider，不能让 Hermes 用 shell 绕过授权边界。

区分知识来源和执行工具。同一仓库既可提供方法材料，也可提供可执行 CLI，但登记资料不代表已安装。
现有 sources.yaml 保留策展来源与溯源职责；运行连接登记拥有认证、健康、版本和操作能力，不复制策展内容。

```text
TeamOps Skill（方法）
         ↓
Contexture Tool / 页面 API
         ↓
Team application（业务规则、版本、授权、结果关联）
         ↓
来源适配器 / 执行适配器
         ↓
已有 MCP、CLI、SDK、HTTP API、方法包
```

来源适配器先提供 describe/search/resolve，统一返回来源、定位符、版本、组件类型、摘要与材料引用。
执行适配器声明支持的业务操作、输入类型、目标运行时、安装状态和取消/恢复能力，返回运行引用与标准化证据。
异步 Provider 支持 start/status/result；短 CLI 允许同步完成，取消不受支持时明确返回不支持。
不要求所有 Provider 实现所有方法，不要求全部工具额外包一层 MCP：已有稳定原生合同能直接使用就直接使用。

第一轮只抽取已有搜索和检查的真实共性。业务结果先用候选、改动、检查报告、行为验证报告四类投影；
保留原生结果链接，不建包罗所有工具的统一 JSON 模型。前端按结果类型渲染，而不是按工具品牌分支。

工具选择先用确定性条件过滤：资源类型、运行环境、可用状态、权限及预算；Skill 指导需要推理的组合选择。
没有适用工具时明确说明缺口，不能把 unavailable 当 passed，也不能自动降级到更弱标准却沿用通过结论。
方法型项目进入 Skill/Resource；自带优化循环的项目调用其原生任务接口，不让 Hermes 重演内部循环。

接一个同类来源/工具的工程步骤：登记描述和版本 → 添加薄适配及代表性样例 → 契约检查 → 启用。
已有通用 HTTP/MCP 适配可只配映射；全新协议或产物类型仍需要代码，不能承诺任意项目零开发接入。
普通用户仍看到“查找方案 / 检查 / 验证”；工具替换出现在来源和执行详情。
新增付费条件、凭证要求、目标宿主限制或行为差异必须可见，不能为了无感隐藏实际代价。

候选 plugin 分析为其 Skills、Tools、依赖和宿主要求，再明确选择复用组件或整体宿主安装。
通过 Contexture 调用可通用的能力；宿主专属插件仍走已有 Distribution/Hand 接入，不硬转成通用 Skill。
动态安装不写运行中的 Team 声明，先形成可评审变更与部署计划。

## 5. 自动推进所需的最小后端闭环

复用现有 Acquisition ID 和数据，内部可逐步把 TeamAcquisition 明确命名为 TeamConstruction；
只做一次实现迁移，兼容旧 API/数据读取，不并存两套业务服务。

在已有记录上增加/补齐：

- revision：目标和适配变化的版本；写命令检查 expected_revision。
- steps：步骤、适用性、状态、产物引用；不做通用 DAG/工作流 DSL。
- change revision：来源固定摘要之外，记录适配内容与目标绑定版本。
- validations：绑定改动摘要、目标 Hand/模型/工具配置、测试集与检查策略版本。
- active run、controller generation、pending request：刷新恢复、单一自动推进者及人接手。
- events：有顺序的业务事件，关联执行者、attempt、artifact 和 provider run。

Tool/Application 在真实动作发生时写业务事件，Agent 文本不能修改完成状态。初始快照加游标同步，
可先用可靠轮询实现；事件流只是降低延迟，不成为第二份状态。重连读取快照恢复当前运行与待决问题。
暂停阻止后续自动步骤，取消正在运行的外部任务是另一个动作。旧推进者失去控制权后不能再写入新步骤。
进程重启保留中断回执，从有效产物续办；超时先查询原运行，避免重复提交有副作用的任务。

补齐“准备改动”和“目标运行时验证”的真实工具入口，消除必须手填 YAML/证据文本的缺口。
手动高级编辑保留，但生成的 YAML 必须通过 schema/声明检查；说明文字不等于行为验证。
纯绑定调整可复用适用的已有证据，新能力在实际目标 Hand 验证，Hermes 本身不成为统一验收门。

权限明确区分 prepare/submit 与 decide/apply，先审核所有 Draft 创建入口保持一致。
建设执行者可提交候选提案；审核者按既有治理权限决定。不要直接给 Team Hermes 完整 team.govern。
提交幂等键包含适配摘要和证据版本；批准绑定明确 Draft revision，修改后需重新审核。

## 6. Hermes 目录与实例模型

建议在 hermes 一级目录内区分共享运行机制与专属实例装配。使用 instances，避免与 Contexture Profile 混淆。
TeamOps 名称保留给业务 Role，TeamAgentApi 等运行类按运行职责命名。

```text
hermes/
  build/                         # 共享 pinned 镜像
  patches/                       # 上游合同补丁
  api/                           # 跨实例的轻量客户端/DTO，无 runtime 导入
    resource_agent_client.py     # 专属实例共用的 session/run/control 传输
  resource_agents/
    service.py                   # 专属 API 服务入口
    adapter.py                   # 从现有 TeamAgentApi 提取运行回执、控制与退出机制
    instance_config.py           # 实例身份、会话域、凭证、预算、默认能力入口
  instances/
    conversation/
      runtime.yaml
      compose.yaml
      client.py                  # 对话合同适配
    team/
      runtime.yaml
      compose.yaml
      config.example.yaml
      binding.py                 # team record/session 映射及入口引用，无 Team 业务规则
    # goal/、project/ 在实际实现时增加，不创建空壳服务
  integrations/
    skills_hub/bridge.py          # Hermes 原生 Hub 的无模型桥
  scheduling/                    # 保留已有所有权
  operations/                    # 保留已有运维资产
  tests/
```

Conversation 与 Team 已作为同级实例收拢。两者使用同一 pinned Hermes 源码、overlay 镜像和原生
Session/Run API，各自隔离 Home、凭据、Session 与能力边界。服务进程保持常驻，模型推理按请求发生。
现有 provider_service、schedule_service 仍是 Conversation 装配消费的共享薄服务；只有出现第二个真实
消费者时才继续拆分，不为目录对称复制实现。

实例配置包含 instance_id、resource_kind、default_role_ref、API 地址、Home/Workspace、凭证引用、
运行模式和预算；不复制业务方法正文。Team 入口是 team/ops；Goal、Project 引用其已经存在的管理 Role，
是否需要扩充子 Role 由各自业务决定，不能只为统一路径另造一份 *Ops 管理角色。

身份示例：engine=hermes，instance_id=team，resource_kind=team，mode=api-only，lifecycle=persistent。
业务绑定另带 resource_ref/record_ref；身份配置不是授权，OC App 仍验证实际 principal 与资源范围。
新客户端核对 instance_id，防止误连对话实例；旧 resident 字段过渡期保留但不再用于解释常驻性。

各领域实例默认分进程/Home/凭证/会话/工作目录；共享只读镜像和安装，模型客户端仅在执行时工作。
同进程不同 Session 不隔离进程级全局环境、原生记忆和全部凭证，因此不以修改一个 profile 宣称强隔离。
跨敏感资源需要隔离时使用独立实例或受限执行工具；不使用切换 HERMES_HOME 的单进程技巧。
工具执行环境不继承管理凭证。Hub 可以暂时复用同一 API 进程提供确定性调用，不需独立常驻容器。

## 7. 共享 Hermes 底层：代码共用，实例隔离

范围澄清：用户要求的是所有实例共同使用的 Hermes 底层代码组织；现有其他一级目录分层已经清晰，
不在本轮重新设计。第 6 节基础上，补齐共享底层与不同运行入口的关系。

### 7.1 三个层次，只有一份 Agent 核心

1. 上游核心：`vendor/hermes-agent` 是 pinned 原生实现。模型循环、Session、工具、记忆、cron、gateway
   继续使用上游；OC 不复制成 Team/Goal/Project 三套，也不另写通用 Agent 引擎。
2. OC 共用集成：`hermes/` 中的原生合同补丁、轻量客户端、运行回执、启动/退出机制、原生工具桥。
   代码不含 Team/Goal/Project 条件分支，不持有跨实例共享的可变业务状态。
3. 实例装配：每个实例选择运行入口、能力入口、凭证、Home、会话映射、工具范围、预算和启用功能。
   差异用声明配置和很薄的绑定实现表达，不复制 API server、cron ticker、客户端或 Agent loop。

```text
vendor/hermes-agent（一个 pinned 上游）
           + hermes/patches（共用原生合同）
                      ↓
             hermes/build（可复用镜像）
                      ↓
           hermes 共用客户端/运行集成
              ┌───────┼────────┐
        对话 gateway  Team API  未来 Goal / Project API
          独立状态     独立状态       独立状态
```

对话与 Team 已复用 `APIServerAdapter` 及其 patches，但启动方式不同：对话执行 `gateway run`，
Team 使用 API-only adapter。应保留两种宿主入口，抽取实际共有机制，不强行让对话改走 Team service。

### 7.2 hermes 内部目标布局

```text
hermes/
  build/                         # 共享镜像与来源锁定；已有 agent/webui 构建入口
  patches/                       # 原生能力合同修补，只保留一份
  api/                           # 跨实例的轻量传输、Session/Run/事件/控制合同
    resource_agent_client.py     # 专属实例合同适配
  resource_agents/               # 所有专属实例共用的 API-only 宿主
    service.py                   # 启动、退出、健康与原生能力装配
    adapter.py                   # 原生 APIServerAdapter 的最小扩展
    receipts.py                  # 运行回执持久化与重启中断标记
    instance_config.py           # 类型化配置及校验，无业务分支
  integrations/                  # 可复用的 Hermes 原生集成，不含 Team 规则
    skills_hub/bridge.py
  instances/
    conversation/                # 对话客户端、compose/runtime 与 Resident 装配
    team/                        # 配置、compose/runtime 描述及薄 record 绑定
    # goal/project 在实际需要时增加相同装配
  scheduling/                    # 已有调度集成，不为每个领域复制
  operations/                    # 已有运维资产
  tests/
    # 共用合同测试 + 实例隔离测试 + 各入口兼容测试
```

不设模糊 common/utils 桶。新文件按明确机制命名；API-only 专用机制留在 resource_agents，
只有对话 gateway 也确实需要的原生缺口才进入公共 patches，不能把 Team 业务检查打进上游补丁。
现有 schedule_service/provider_service 的独立运行合同保留，本轮无需为了对称搬动。

### 7.3 什么共享，什么隔离

| 内容 | 处理 |
|---|---|
| 上游源码、依赖安装、原生 patches、客户端协议 | 共用实现与构建层；发布可分别固定镜像版本 |
| 启动退出、回执保存、Run 控制、原生 cron 接线 | 共用代码；每个进程各自持有对象与状态 |
| 默认 Role 引用、API/gateway 模式、工具范围、预算 | 实例声明；不是另建 Contexture Profile |
| Home、记忆、Session、cron 数据、工作目录、凭证、日志 | 按实例隔离；不能放入共享源代码卷 |
| 当前建设/Goal/Project 标识 | 薄绑定传入，服务按已校验合同关联；业务授权仍由 OC App 检查 |
| 候选试验的工作目录和凭证 | 按执行边界隔离，不继承管理实例全部权限 |

不能将“共用镜像”解释为“共享可写运行状态”。Conversation 的 WebUI 因上游机制使用只读的版本化
hermes-agent 源码卷，Team 使用镜像内不可变代码；它们都来自同一锁定构建产物，Home 与 Session 不共享。
Team/Goal/Project 继续用固定构建产物，不能为了共用代码挂进 Conversation 的源码卷。
同一上游版本只维护一份源码与 patch 集；实例可以先后升级，更新共享代码不应自动重启全部实例。

### 7.4 现有代码如何收拢

- TeamAgentApi 中回执、重启恢复、生命周期和运行路由提取到 resource_agents。
- task_id 正则、session 前缀、默认 team/ops 引用、实例 identity 留在 instances/team 的配置/薄绑定。
- team_ops_client 中通用 HTTP、Session、Run 控制提取到 api；Team 业务说明不固化在通用传输中。
- hub_bridge 收入 integrations/skills_hub，作为无模型原生工具桥使用；无需每个实例复制或单独常驻。
- cron 接入复用上游；各实例是否启用由装配声明控制，不能把 Team 的学习目标写进共用 ticker。
- 原 service.py/客户端的兼容入口只转发，迁移完成后删除；不能保留两套实现长期维护。

新增 Goal/Project 实例应主要增加配置和绑定测试。若每次都要复制 service.py 或改公共代码中的领域分支，
说明提取的边界不对，应先修正边界。

### 7.5 隔离与升级验收

使用不同临时 Home 启动两个专属实例，验证会话、记忆路径、回执、cron 与凭证引用不串用；
停止/重启一个实例不改变另一个实例状态；错误 instance_id/record_ref 被拒绝。
共用补丁升级验证对话与 API-only 两种入口合同，但上线先只替换 Team 所选镜像，维持对话当前运行状态。
审计镜像中的默认 Home、GH_CONFIG_DIR、CLAUDE_CONFIG_DIR 等实例路径：共享镜像不能偷偷恢复到对话默认目录。
保持一套构建定义，不为每个领域复制 Dockerfile；确有额外依赖时再增加可复用构建 target。

## 8. 资源成本

保持独立轻量 Team API 常驻；不附带 IM/WebUI/独立调度守护进程。复用 Hermes 原生 cron。
容器的 0.75 CPU / 1 GiB 是上限，不是实际消耗；是否调整以空闲 RSS、活跃峰值及等待时间测量为准。

- 网页打开、查询状态、确定性按钮不启动 LLM；有目标或到期任务才创建 Agent 执行。
- 使用当前记录摘要和按需 Contexture 披露，不把所有来源/工具说明或全部历史塞进上下文。
- Team 实例的 OC MCP 只允许 `team` 与 `team/ops` 引用；公网调查继续使用 `web`。固定引用直接调用
  当前节点的 TeamOps Tool，不先发现 OC 全部一级资源。越界引用由实例级 fail-closed hook 拒绝，
  无需复制第二套 Contexture/OC MCP 进程。MCP include 只注册 open/read-only invoke/write invoke 三个
  Contexture 调用工具，其余协议工具不进入模型工具定义。
- TeamOps Tool 返回面使用 agent 专用投影：保留 task/revision、候选、组件 ID、摘要、版本、检查和下一步，
  省略页面才需要的文件预览、组件文件清单、完整事件流和声明正文；Cockpit HTTP 表示保持完整。
- 同一材料按摘要缓存提取/检查结果，复用条件包括工具版本与配置；行为评测还必须匹配运行环境。
- 后台只处理新增证据，前台操作优先；原生交互运行与 cron 必须共享可执行的总预算，不能仅各设并发上限。
- 首期采用保守的领域执行额度，交互执行中可延后后台批次；CLI 与网络查询有独立超时。
- 限制单次模型迭代、耗时与评测次数，记录模型实际 usage；若上游不能提供费用，只显示可确认的 usage。

当前无需为此引入 Omnigent 管理常驻进程。多 Host、多 Harness 的目标侧试验可复用已有 Hands/Omnigent，
它与 Team 协调进程是否常驻是两个独立决定。

## 9. 实施顺序与验收

1. **先明确所有权并补业务闭环**：按第 7 节整理迁移映射和依赖边界；提案权限拆分、准备改动入口、版本与幂等、目标侧验证证据、审核/生效关联。
   同时提取 Team 专属运行共享代码，保持现有 endpoint、service 名称、卷与状态 ID；迁移客户端和身份判断。
2. **再简化体验**：一句话创建并启动、助手默认可见、两栏结果页、推荐方案卡和内联审核；移走参数墙。
   后端恢复当前运行，工具结果及时更新产物；刷新、暂停、补充要求与失败重试均作用于原记录。
3. **验证工具扩展**：将现有来源/检查器放入薄注册接口，用一个真实新增同类适配器验证无需改页面。
   基于现有收集选一项有实际价值的 Skill 接入，不以多安装几个工具当作完成。
4. **后台联动与收尾**：验证日/周增量学习、无新证据跳过、推荐入建设、统一审核、拒绝理由回流。
   更新 README、运行清单和布局测试，删除旧重复入口/迁移后代码；保留历史记录及溯源材料。

必须跑通三项代表工作：引入一个 Skill、优化已有 Skill、调整一个 Role 的已有装备。
至少一项从外部 Hand 使用 TeamOps 发起，在页面看到结果并由 Team Hermes 接续。
第二个适配器接入同类动作时页面零修改；不同改动不能误复用旧验证或旧 Draft。
记录从输入到可审核结果的人操作次数、耗时和资源使用；正常无歧义的建设不要求填写 YAML、Provider 或模型参数。

运行重构只针对 Team 所需服务按 --only 定向发布；不以目录迁移为由重建对话服务或其他资源。
DERP 不进入本设计的运行与部署操作。

## 10. 页面与交互规格

以下定义第 3 节主流程的交互细节，供前后端按同一行为实现。

### 10.1 一次目标，一个持续结果页

能力建设首屏输入自然语言或链接，默认按钮为“开始准备”。既有能力全景中的“改善这个能力”带入对象。
系统先创建记录并展示用户原话，再让助手识别建设类型、可验证的成功条件、约束和可复用方案。
识别结果作为可修改摘要，不要求用户先确认整张计划表。纯查询仍可通过 TeamOps 只读 Tool 完成，
不强制外部 Agent 的每次查询都创建建设记录。

这里的自动授权范围是当前目标内的准备工作，不意味着任意外部写入、付费开通或正式生效。
已有权限允许的查询、材料固定、适配和受限验证直接执行；缺凭证、目标歧义会改变结果或预算不足时，
只询问当前必须决定的一件事。最终按既有治理规则批准明确改动。

页面顶部显示目标、当前结果与下一动作；默认两栏是“方案与结果 / 团队助手”。
阶段条为“检查现状 → 准备方案 → 验证效果 → 审核 → 生效确认”，仅展示适用步骤。
未执行、进行中、已完成、需要补充、失败有独立状态；被跳过的步骤说明为何不适用，不伪装成完成。
同一阶段内可有多个实际动作和重试，主视图不铺满工具调用。

按阶段显示主要材料：检查现状展示已有能力和缺口；准备方案展示推荐方案及适配差异；验证展示目标与实测；
审核展示确切变更及待决动作；生效确认展示应用/分发回执。始终可以回看此前材料。

### 10.2 默认推荐，保留掌控

第一屏优先一个推荐方案：解决什么、复用什么、修改什么、依据和限制。
其他候选折叠显示。用户无需先选择方案才能继续：没有实质取舍时助手继续准备，有重大差异时才等待判断。
用户可随时输入“只用已有工具”“换另一个方案”“先做到这里”，保存为目标/约束变化并触发重新评估。

每个页面只有一个当前主要动作；不要同时排列“固定版本/扫描/生成 YAML/试验/送审”等底层操作。
这些能力仍由 Tool/API 提供，高级详情可手动触发。用户手动完成一步后助手读取其结果继续，不重做。
“暂停推进”停止自动新增步骤；已在运行的 Provider 状态和“停止本次执行”另行明确。

助手可在执行中接收补充要求，但“消息已收到”和“新要求已用于执行”必须区分。
只在安全执行边界采用新约束；旧版本结果可以保留为历史，不能直接满足新要求。

### 10.3 审核由结果驱动，不由聊天驱动

变更卡必须独立说明：影响哪些 Role/Skill/Tool、增删改差异、来源、验证结果和未解决限制。
证据与待批准内容绑定同一版本。用户无需翻聊天寻找“到底改了什么”。
建设详情与审核 Tab 展示同一 Draft，任一处处理后另一处同步；退回时带理由回到原记录。
“批准变更”不能承诺立即可用：批准后由已有实施路径推进，遇到未授权部署时显示等待及具体下一动作。
只有目标侧生效证据到齐，才显示“已生效”并在能力全景展示正式能力。

### 10.4 后台学习保持独立场景

任务 Tab 管长期目标与日/周日程。默认关心最近有效覆盖、下次执行、异常和待处理推荐数。
推荐卡先说明发现的工作问题，再给改善建议；不以“发现某个新开源项目”代替有价值的团队改进。
重复推荐补充到已有推荐或关联建设，保留新增证据，避免每天制造同样待办。

“开始建设”把推荐目标和证据转入建设记录，才启动交互式准备；无需再填参数。
若已有完整变更与有效证据，可以直接进入变更审核，不强制补做一遍建设向导。
“忽略”保存理由供后续匹配使用，但不能永久屏蔽内容明显变化的新证据。

### 10.5 开源工具扩展对用户的承诺

正常入口没有 Provider 下拉框、MCP 参数表或安装向导。增加同类来源与工具后，既有业务动作自动获得新选项，
由可用性、适用范围和既定预算过滤；用户在来源/执行详情中能看见实际用到哪个工具及版本。
连接配置在能力建设的“来源与工具”辅助入口集中维护，复用已有配置所有权，不另开三级 Tab。
来源记录的“已收集”和运行工具的“已连接/不可用”分别展示，不能用一个“已接入”混淆。

两个不同扩展场景：

- 给 TeamOps 增加建造工具：增加适配/连接，原有检查或优化动作使用它，用户流程不变。
- 给团队成员增加工作能力：形成 Role/Skill/Tool 或宿主插件变更，通过建设、验证、审核和既有分发生效。

Team Hermes 可以发现并准备新适配器的代码提案，但不能把“支持可插拔”理解为自动加载任意仓库执行。
新协议仍需适配和验证；新费用、外部写入或宿主限制在影响用户决定时明确展示。

### 10.6 本轮实施验收的优先顺序

先完成“一句话 → 自动准备改动 → 真实验证 → 同页审核 → 生效回执”的一条真实 Skill 建设链路，
再补同一记录的刷新恢复、修改要求、失败重试与外部 Agent 接续。
随后用优化、装备调整验证阶段可跳过/往返；最后完成后台推荐联动及第二个适配器扩展验收。
不能只上线新的目标输入框与阶段条，却继续要求用户在后台手填 YAML 才能完成。

## 11. 数据、命令与扩展合同

本节是目标逻辑合同，新增命令名用于表达职责，不声明当前 HTTP 路径已经存在。
实现复用现有 Team API/Contexture 入口与 Acquisition 存储，不另开平行业务服务。

### 11.1 记录与状态

| 对象 | 最小内容与归属 |
|---|---|
| 建设记录 | 现有 task_id；目标、约束、影响对象、revision、适用步骤、关联候选/变更/验证/Draft；Team 拥有 |
| 候选 | source、locator、upstream revision、内容 digest、组件列表、材料引用；Team 拥有 |
| 适配改动 | change_id、revision、源引用、增删改内容摘要、目标绑定、change_digest；Team 拥有 |
| 验证 | validation_id、change_digest、目标运行配置摘要、策略/用例版本、结果、原始回执引用；Team 拥有 |
| 协作绑定 | record_ref、instance_id、session_id、active_run_id、controller_generation；Team 保存关联，Hermes 保存原生执行 |
| 待决请求 | request_id、类型、所依据 revision、问题/选项、状态、回应者；业务问题归 Team，原生执行授权保留 Provider 引用 |
| 生效关联 | Draft revision、PR/应用/分发/目标验证回执；复用现有所有者，Team 保存引用和投影 |

不要把全部状态压缩到一个 stage 字段：

- stage 是展示所处业务阶段，由有效产物和待办投影。
- 建设状态区分 active、waiting_input、paused、completed、cancelled；失败步骤可以重试，不直接宣告目标取消。
- Run 独立区分 queued、running、waiting、completed、failed、cancelled、interrupted。
- completed 建设还须有 outcome：applied、no_change 或 recommendation_only，不能把所有结束都显示成已生效。
- 一次“诊断无需变更”可以完成；一次模型 completed 不能直接完成建设。

旧记录通过版本化读取兼容；缺失验证/生效回执的旧记录保持未知或待补，禁止补造成功状态。

### 11.2 共用应用命令

| 命令职责 | 输入要点 | 结果与行为 |
|---|---|---|
| 开始准备 | brief、可选目标对象、request_key | 先创建/复用记录；再请求启动助手，返回 record 与启动状态 |
| 更新目标 | record_id、expected_revision、改动 | 保存新 revision；提示运行重新读取，旧证据按摘要判断是否仍适用 |
| 获取记录快照 | record_id、可选事件游标 | 业务结果、当前 Run 引用、待决问题和下一动作，不返回私有凭证 |
| 准备适配改动 | record_id、固定候选/内部目标、expected_revision、request_key | 形成持久化、可检查的改动，不直接修改生效声明 |
| 执行验证 | change_id/revision、目标配置、适用策略、request_key | 返回执行引用；结果绑定输入摘要，不能写成无版本“通过” |
| 提交提案 | change_id/revision、有效证据引用、request_key | 创建/复用对应版本的 Draft，不同时批准 |
| 回答问题 | request_id、所依据 revision、response | 校验问题仍有效，保存一次回应并请求继续；过期问题不误答 |
| 暂停/接续 | record_id、控制代次、request_key | 暂停提高控制代次；接续读取最新事实，默认只允许一个自动推进者 |
| 停止运行 | record_id、run_id | 委托原生取消并返回实际状态；不支持取消的 Provider 如实显示 |

选择方案、手动验证等确定动作走相同命令；自然语言由 Agent 使用 TeamOps Tool 表达意图。
命令里的来源身份由服务根据已认证 principal 填写，不信任调用方自报“我是审核者”。
业务待决请求与原生工具授权在页面统一呈现，但按各自所有者处理，不能用一次工具授权批准 Team 变更。

“创建记录 + 启动 Hermes”是两个系统的动作：启动失败保留同一记录及失败原因；重试复用 request_key。
不能把 HTTP 请求成功当作 Agent 已开始，也不能把网络超时直接当作未执行。

### 11.3 并发、持久化与恢复

沿用现有文件锁保护单条记录原子修改，补 CAS 检查；锁不跨越模型或 Provider 长调用。
调用前在短事务内记录 intent、输入摘要和 attempt，释放锁后执行，再按归属写入回执。
旧版本结果可归档，但不覆盖当前有效结果。

持久化 controller_generation 标识自动推进权；自动写命令带当前 generation，过期则拒绝新增动作。
已在外部开始的动作仍可能完成，暂停不能承诺撤回已发生副作用；将其结果写入原 attempt 并说明归属。
进程内锁不能代替跨进程控制，也不能只在前端禁用按钮防重。

提交 Draft 等跨对象副作用使用操作键与结果引用协调；若下游尚无幂等支持，补足去重查询/状态协调后再自动重试。
不宣称跨服务 exactly-once。恢复顺序是读取业务快照、核对 Provider Run、识别有效产物，再继续未完成工作。

业务事件至少包含 event_id/顺序、record_revision、kind、actor、attempt_ref、artifact_refs、occurred_at。
客户端先取快照再补事件；游标失效重新取快照。聊天消息继续使用原生消息合同，不混入业务事实流。
首期可用有界轮询，页面卸载终止请求但不停止后台执行；不会因为多个打开的页面启动多个 Agent。

### 11.4 扩展描述与结果合同

来源描述最少有 id、支持 search/resolve 的能力、内容类型、连接配置引用与可用状态。
搜索返回候选摘要与出处；resolve 返回固定版本材料。搜索命中不是验证完成，也不是安装完成。
同一个资料源的多个连接实例与同一个适配实现分开表示，避免每个 URL 都新增一段代码。

执行描述最少有 id/version、operations、适用输入类型、目标运行环境、配置引用、权限需求、
同步/异步方式、timeout/cancel/resume 支持情况及证据类型。
status 由实际探测或明确配置事实产生，区分 configured、ready、unavailable、error；仅有配置不能宣称健康。

结果包含 provider/version、operation、run_ref、输入摘要、状态、summary、evidence_refs、原生结果引用与错误分类。
检查结果区分 passed、findings、failed、unavailable、not_applicable；目标侧行为验证单独记录实测结论。
错误分为配置缺失、暂时不可达、输入不适用、执行失败；是否能重试由合同与当前运行事实决定。

注册表由后端装配选择适配实现，不接受普通用户上传任意 Python 模块动态加载。
同类扩展只增加适配、登记与样例；新增业务语义才扩展 Tool 和结果组件。
执行环境沿用当前 owner 的运行边界，薄适配不获取 Docker 或部署权限来绕开正常安装路径。

### 11.5 成本与后台批次

预算同时覆盖交互 Run 与 cron 到期任务；调度准入在创建 Agent 前检查，不能只靠 UI 控制并发。
后台额度不足则延后并显示原因，前台仍可查询和停止；已经运行的后台任务不默认被强杀。
记录 deadline、迭代/试验次数与实际 usage，耗尽后停在明确待办；不使用自动无限续跑规避预算。

后台批次标记 evidence window、collection cursor、processed cursor 和所使用证据快照引用。
只有批次产物持久化成功后推进 processed cursor；失败保留相同证据供重试。
日级与周级可共享来源引用但各有学习目标和处理游标；周级不默认为重读全部 transcript。

## 12. 实施工作包与验收矩阵

以下按依赖推进；状态以第 14 节和自动化/生产验收为准。

| 工作包 | 主要交付 | 出口条件 |
|---|---|---|
| A：共享 Hermes 底座 | 已实现共用 API-only 宿主、客户端、预算和 Team 薄绑定 | 发布时验证独立状态；对话运行不重启 |
| B：建设闭环 | 已实现版本代次、准备、目标验证、送审和生效回执投影 | 外部 Agent 契约测试覆盖同一 TeamOps 入口 |
| C：目标与结果页面 | 已实现一句话创建、两栏结果/助手、阶段投影、内联审核和刷新恢复 | 以 `mattpocock/skills` 生产记录做最终验收 |
| D：异构工具扩展 | 已实现 Source/Checker/Execution 注册合同与组件目录协议 | GitHub Skill 包固定单组件；下一来源不改业务页面 |
| E：学习与治理联动 | 已实现日/周增量批次、推荐入建设和统一审核 | 保持既有回归并在发布检查中验证 |

A 与 B 的设计实现可解耦推进，C 依赖 B 的真实命令；首条端到端链路优先于扩大工具数量。
实际文件移动遵循第 7 节，只收拢 Hermes；本轮不创建 Goal/Project 常驻服务。

必须验证的异常与边界：

1. 重复提交开始请求只产生一条建设；启动 Hermes 失败后重试不丢目标、不新建重复 Session。
2. Agent 运行期间用户修改目标，旧 Run 不能覆盖新约束；刷新可恢复最新状态和待决问题。
3. 相同来源不同适配生成不同改动版本；旧验证与旧 Draft 不错误满足新改动。
4. Team 建设身份能准备/提交，不能批准；页面审核身份按现有权限完成决定。
5. Provider 超时先查运行；重试不产生可避免的重复外部操作；取消不支持时明确显示。
6. 审核批准但尚未应用时显示待生效；应用失败保留审核决定和真实失败原因。
7. 三种工作引入/优化/装备调整均可用；其中一项由外部 Hand 发起并交给 Team Hermes 接续。
8. 后台失败后重试相同批次；重复推荐关联已有记录；日/周学习不争用未隔离的优化工作目录。
9. 只读页面/轮询不发起 LLM；记录空闲与运行峰值资源，以及一次完整建设的人操作次数和 usage。

文档与代码收尾：更新 Hermes README、运行描述、源锁/构建引用、布局测试及旧导入；
保留历史数据读取与溯源，不保留两份运行实现。发布使用已支持的 --only，按变更服务逐项验收。
不执行 DERP 操作，不因共享代码升级重启对话实例；对话采用新版本留给单独安排。

## 13. 本设计依据

当前代码：`oc_app/capabilities/team/ops.py`、`oc_app/modules/team/application/acquisition.py`、
`learning.py`、`providers/discovery/sources.py`、`providers/capability_checks.py`、
`cockpit/web-next/src/surfaces/operations/team-acquisition.tsx`、`hermes/resource_agents/`、
`hermes/instances/team/`、`hermes/api/resource_agent_client.py`、`oc_app/capabilities/{goal,project}/role.py`。

当前能力边界：`docs/design/10-application/capabilities.md`。
已有来源：`docs/reference/team-sources/sources.yaml`。
前轮产品研究：`docs/research/teamops-vertical-agent-product-patterns.md`；本轮基于本地实现作设计判断，
未新增对第三方产品当前功能、工具成熟度或可用性的断言。

## 14. 首个发布切片实施状态

本轮已实现并进入发布验证的部分：

- `hermes/resource_agents` 提供共享 API-only 宿主，`hermes/api/resource_agent_client.py` 提供共享传输；
  Team 的提示、记录映射和身份校验位于 `hermes/instances/team`；迁移后的旧 `hermes/team_ops` 与
  `hermes/api/team_ops_client.py` 兼容入口已删除，并由布局测试防止重新出现。
- 一句话开始会先幂等保存记录，再启动隔离的 Team Hermes；记录保存 active run，刷新可以恢复。
- 建设记录使用 revision、controller generation 和有序事件；补充要求、暂停、继续均作用于原记录。
- `prepare-capability-change` 生成结构化版本改动，`record-target-validation` 绑定真实目标 Hand 回执，
  `submit-capability-change` 只在当前改动有通过证据后创建 Draft；Team 建设身份不能决定 Draft。
- 来源和检查器由装配时注册表选择。npm Registry 是新增的同类来源适配，Cockpit 无需品牌分支或页面修改。
- 能力建设页使用自然语言目标、五段证据轨和结果/助手两栏；改动、验证和 Draft 回执直接显示在结果侧。
- ready 学习批次可复用同一证据快照重试，处理成功后再推进 seen evidence；推荐进入建设时直接启动同一
  Team Hermes 流程并使用推荐 ID 幂等。
- Team Hermes 的 API-only 启动现在主动发现 MCP；Team 与对话 Hermes 统一升级至上游 v0.21.0，
  使用其原生 MCP 2 客户端和 Session/Run API；OC 仅保留运行归属回执和有序、可续传 Tool 追踪两项
  边界清晰的扩展。OC App 在自己的应用镜像中
  独立锁定 MCP 2 依赖，两个 Python 运行环境仍彼此隔离。
  `oc-app` 未实际注册任何工具时，身份显示工具面不可用，Run 在模型创建前以 503 拒绝。
- Team Hermes 运行工具缩窄为 `web` 与 `oc-app`：前者处理开放网络，后者把结果写入固定节点协议；不再向
  模型提供 terminal/file/code execution，也不会让模型读取进程内 Team 凭证。
- `oc-app` 工具集内部再收窄为 `team`/`team/ops` Role。`contexture_discover`、MCP Prompt/Resource 导航、
  其他一级资源引用均被 Team 实例拒绝；这个策略位于 `hermes/instances/team`，不影响对话 Hermes。
- 首条生产样例在优化前共发生 7 次模型调用、129749 tokens；主要增长来自连续 Session 历史和每次返回
  完整建设记录。当前真实记录的持久化 JSON 从 19767 bytes 投影为 9018 bytes，37 个 Skill 的选择 ID、
  名称和来源版本仍完整保留。收窄发布后的独立生产诊断记录
  `ta_ca7181a5d31b56a46fe82045` 已完成：一次 Run、40703 tokens，较首条样例下降约 69%，实际只调用
  TeamOps 的读取、展开和类型化结束路径，没有公网、候选、改动或 Draft。该轨迹也暴露了剩余成本：展开
  `team/ops/develop` 返回约 15 KB，并产生一次参数重试；后续优化应复用已披露结构和压缩卡片，不能以删除
  完整 Team 树或 TeamOps 管理分支换取成本。
- GitHub 仓库中的多个 `SKILL.md` 会先投影为组件目录，再只固定用户选择的组件文件、commit 和 digest。
  `mattpocock/skills` 是该合同的首条生产验收样例，页面提供包内搜索并默认收起长尾组件。

已验证真实 Team MCP 工具发现、受限后的模型工具轨迹与 usage，以及 `mattpocock/skills` 的 37 项组件目录；
当前任务停在选择具体 Skill，没有安装或送审。发布完成前仍需验证用户选定组件后的目标运行、批准、应用
和分发生效回执。对应回执未到齐前页面不得显示“已生效”。
