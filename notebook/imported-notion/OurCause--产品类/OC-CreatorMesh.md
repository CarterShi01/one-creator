---
title: "OC-CreatorMesh"
notion_id: "35c08ef2-b670-80d9-a229-fa9fa850a607"
source_url: "https://app.notion.com/p/OC-CreatorMesh-35c08ef2b67080d9a229fa9fa850a607"
created: "2026-05-10"
last_edited: "2026-05-17"
imported: "2026-06-08"
tags: [imported-notion, "ourcause/OurCause--产品类"]
status: material
---

# OC-CreatorMesh
#######################
Current Status
1. 提交v0.0.1之后，暂停更新，先打磨非常精细的垂直agent项目，定期不断把方法沉淀到这个里面。
1. 它没有claude-code最佳实践，我要把最佳实践先在小的项目上打磨好。
#######################
相对稳定下来的一个结构：

triggers
= 外部世界进入系统
runtime
= 运行时执行循环
creation
= 方法论与语义中枢
knowledge
= 软性知识与 skill 资产
agents
= 角色化执行主体
workflows
= 稳定套路 / 可复用流程定义
runners + connectors
= 物理能力
governance + storage + outputs
= 执行支撑基础设施
** 
1. triggers+runtime：
  1. 处理loop。
  1. 长线的，关于session、context的harness
1. agent, knowledge, workflows: 
  1. 是软件沉淀。
  1. 需要持续沉淀，并且不断合并同类型，以及不断进行层次抽象。
  1. 分为个人私有，和共有。
  1. 对于共有部分，triggers里面的自发思考机制，可以进行AI自我迭代，不断升级，这个是未来的事情。
  1. 需要“决策抽象等级，决策边界”，这个放在哪里比较好？？？ 它属于方法论里面的
1. runners+connectors：
  1. 是物理沉淀。
  1. 在于边界不断的延伸。
1. governance + storage + outputs 
  1. 系统的公共支持
User UI / 用户心智接口
（由 Creation 中的 5 个核心用户概念支撑：Quest / Object / Action / Output / Review）
用户看到的不是底层复杂架构，而是：
我在追问什么、我在维护什么、下一步做什么、产出了什么、如何复盘更新。
↓
triggers / 交互入口层
负责接收内外部交互输入：
用户输入、Thought、Message、按钮操作、系统事件、外部回调、定时触发等。
它的职责是把“外部世界发生了什么”转成 CreatorMesh 可以处理的触发信号。
↓
runtime / 运行时执行循环
负责让系统真正跑起来，是 LLM loop + execution harness。
它不是世界观中枢，而是运行 Creation 方法论的执行环境。
├── session / context：会话与上下文容器
│   维护当前用户、当前 Quest、激活对象、历史消息、工具结果、上下文摘要、运行状态。
│   它决定这一轮 LLM 到底“知道什么”。
├── LLM loop：模型循环
│   负责多轮推理、调用模型、接收模型输出、判断是否继续调用工具或返回结果。
│   这是 agentic 系统真正的运行核心。
├── tool invocation：工具调用网关
│   负责把模型或 Agent 的工具调用请求，安全地转发给 runners / connectors / outputs 等底层能力。
├── pause / resume：暂停与恢复
│   支持 Human Review、等待用户确认、异步任务恢复、长任务继续执行。
└── permission gate：权限与安全闸门
在产生外部副作用之前检查权限、审批状态、安全策略和执行边界。
具体规则可以由 governance 提供，但 runtime 负责在执行路径中拦截。
↓
creation / 方法论中枢
CreatorMesh 的世界观和问题处理骨架。
它负责理解问题、澄清意图、构建对象、生成行动、吸收反馈。
它不是简单 domain model，而是系统的“认知方法论核心”。
├── Quest：核心追问 / 主体意志
│   表示用户真正想推进的长期问题，比如“我如何用 AI 放大个人创造力？”
│   它是价值锚点。
├── Object：长期对象 / 可维护对象
│   表示值得持续维护和演化的东西，比如一本书、一个项目、职业规划、知识领域、学生、客户、代码仓库。
├── Relation：对象关系
│   表示对象之间如何支撑、依赖、生成、应用、冲突或演化。
│   它让系统从“文件集合”变成“对象网络”。
├── Action：下一步行动
│   表示为了推进某个 Quest 或 Object，当前应该做什么。
│   它是从理解走向执行的桥。
├── ArtifactRef：产物引用
│   表示已经产生的文档、代码、表格、邮件、PPT、计划、报告等产物。
│   它记录产物从哪里来、服务哪个对象、是否经过审核。
└── Feedback：反馈与复盘
表示产物或行动有没有用、现实是否改变、对象是否需要更新、Quest 是否需要修正。
它让系统产生长期复利。
↓
knowledge + agents + workflows / 能力与方法资产层
knowledge / 软性知识
包括行业知识、专业经验、原则、案例、上下文、方法论、prompt pattern、skills、质量 checklist。
它提供“怎么想”和“依据什么判断”。
agents / 执行主体
角色化的执行抓手，比如 Research Agent、Code Agent、Writing Agent、Career Agent、Teaching Agent。
它负责拿着 knowledge 和 tools 去完成具体任务。
workflows / 稳定套路
用户长期沉淀下来的固定处理流程。
它不是枚举所有 tool-specific 场景，而是稳定的做事模式，比如 Weekly Review、Idea Evaluation、Book Note Distillation、Project Planning。
↓
runners + connectors + governance + storage + outputs / 物理能力与基础设施层
runners / 执行环境
负责真正执行任务，比如 Claude Code、脚本、命令行、人类执行器、未来的 Codex / OpenHands / Aider 等。
connectors / 外部系统连接器
负责连接 Notion、GitHub、Gmail、Calendar、MCP Server、数据库、文件系统等外部工具。
governance / 治理与审批
负责权限、安全、成本控制、审批策略、外部副作用控制。
它提供规则，runtime 在执行时调用这些规则。
storage / 状态持久化
负责保存 Quest、Object、Session、Action、Artifact、Feedback、运行日志、审计记录等长期状态。
outputs / 产物生成与写回
负责把系统结果变成真实产物，比如文档、代码、PPT、Markdown、Notion 页面、PR、邮件草稿等。
##################
全景理想图
User UI / 用户心智接口
（由 Creation 中的 5 个核心用户概念支撑：Quest / Object / Action / Output / Review）
用户看到的不是底层复杂架构，而是：
我在追问什么？
我在维护什么？
下一步做什么？
产出了什么？
如何复盘更新？
├── Quest View / 核心追问视图
│   用户看到自己的长期问题、目标方向、当前状态和下一步行动。
│
├── Object View / 对象视图
│   用户看到自己维护的项目、知识、计划、笔记、学生、客户、代码仓库等长期对象。
│
├── Action View / 行动视图
│   用户看到每个对象下一步可以推进什么。
│
├── Output View / 产物视图
│   用户看到文档、代码、PPT、邮件、计划、报告等结果。
│
└── Review View / 复盘视图
用户反馈产物是否有用、行动是否推进现实、对象是否需要更新。
↓
triggers / 交互入口层
负责接收内外部交互输入。
它的职责是把“外部世界发生了什么”转成 CreatorMesh 可以处理的触发信号。
├── User Input / 用户输入
│   用户主动输入的问题、想法、命令、补充说明。
│
├── Thought / 内部想法
│   用户自己产生的灵感、反思、计划、观察、判断。
│
├── Message / 外部消息
│   外部触发的信息，比如客户消息、合作反馈、邮件、任务请求、聊天内容。
│
├── User Action / 用户操作
│   UI 上的按钮点击、确认、拒绝、修改、重新生成等操作。
│
├── System Signal / 系统信号
│   定时任务、周期性复盘、状态变化、自动触发条件。
│
├── External Event / 外部事件
│   来自 Notion、GitHub、Gmail、Calendar、MCP Server 等外部系统的回调或变化。
│
└── Input Normalization / 输入标准化
把不同来源的输入整理成统一的 TriggerEvent / Thought / Message / Signal。
原 core / intake 的输入原语和标准化职责可以逐步合并到这里。
↓
runtime / 运行时执行循环
负责让系统真正跑起来，是 LLM loop + execution harness。
它不是世界观中枢，而是运行 Creation 方法论的执行环境。
├── Runtime Session / 运行时会话
│   [placeholder] 维护一次任务、一次对话、一次执行链路的运行时状态。
│   [placeholder] 包括 sessionId、当前用户、当前 Quest、当前 Object、当前 run、历史消息、工具结果。
│
├── Context Manager / 上下文管理器
│   [placeholder] 决定这一轮 LLM 到底“知道什么”。
│   [placeholder] 负责选择当前 Quest、相关 Objects、相关 Knowledge、历史摘要、工具结果、用户偏好。
│
├── Context Builder / 上下文组装器
│   [placeholder] 把 Quest、Object、Knowledge、Session History、TriggerEvent 组装成当前模型输入。
│
├── Context Compression / 上下文压缩
│   [placeholder] 当历史过长时，压缩旧对话、工具结果、对象状态，保留关键语义。
│
├── LLM Loop / 模型循环
│   [placeholder] 负责多轮推理、调用模型、接收模型输出、判断是否继续调用工具或返回结果。
│   [placeholder] 这是 agentic 系统真正的运行核心。
│
├── Tool Invocation Gateway / 工具调用网关
│   [placeholder] 把模型或 Agent 的工具调用请求，安全转发给 capabilities / outputs / storage。
│
├── Pause / Resume / 暂停与恢复
│   支持 Human Review、等待用户确认、异步任务恢复、长任务继续执行。
│
├── Permission Gate / 权限与安全闸门
│   在产生外部副作用之前检查权限、审批状态、安全策略和执行边界。
│   具体规则由 governance 提供，但 runtime 负责在执行路径中拦截。
│
├── Runtime Event Log / 运行事件日志
│   [placeholder] 记录每一次模型响应、工具调用、权限判断、暂停恢复、用户确认、错误和产物生成。
│
└── Runtime Recovery / 运行恢复
[placeholder] 支持长任务中断后恢复、跨设备继续、失败后重试。
↓
creation / 方法论中枢
CreatorMesh 的世界观和问题处理骨架。
它负责理解问题、澄清意图、构建对象、生成行动、吸收反馈。
它不是简单 domain model，而是系统的“认知方法论核心”。
├── Subject / 主体
│   [placeholder] 表示意志来源，可以是个人、团队、组织、家庭、项目组。
│   [placeholder] Subject 决定“谁在追问，谁定义价值”。
│
├── Desire / Will / 主体意志
│   [placeholder] 表示用户最原始的欲望、困惑、目标冲动。
│   [placeholder] 例如：我想获得更自由的人生；我想用 AI 放大个人创造力。
│
├── Quest / 核心追问
│   表示用户真正想推进的长期问题。
│   例如：“我如何用 AI 放大个人创造力？”
│   它是价值锚点。
│
├── Value Criteria / 价值标准
│   [placeholder] 定义什么叫“有用”“值得”“更接近目标”。
│   [placeholder] 例如收入、自由度、家庭稳定、技术复利、产品可持续性。
│
├── Language Grounding / 语言现实锚定
│   [placeholder] 把抽象语言落到现实对象。
│   [placeholder] 例如“自由”要落到身份、收入、时间、地点、家庭、职业路径等现实指代。
│
├── Object / 长期对象
│   表示值得持续维护和演化的东西。
│   例如一本书、一个项目、职业规划、知识领域、学生、客户、代码仓库。
│
├── Object Property / 对象属性
│   [placeholder] 属性决定对象是什么。
│   [placeholder] 例如书籍对象有作者、章节、概念、摘录、反思；职业规划对象有目标、约束、路线、风险。
│
├── Object State / 对象状态
│   [placeholder] 表示对象当前成熟度。
│   [placeholder] 例如 captured、structured、actionable、active、validated、archived。
│
├── Object Interface / 对象接口
│   [placeholder] 表示对象能接收什么输入、能输出什么、能执行哪些动作、是否需要审核。
│
├── Relation / 对象关系
│   表示对象之间如何支撑、依赖、生成、应用、冲突或演化。
│   它让系统从“文件集合”变成“对象网络”。
│
├── Causal Value Chain / 因果价值链
│   [placeholder] 表示一个对象、行动或产物如何通过因果链服务 Quest。
│   [placeholder] 例如：书籍笔记 → 提炼原则 → 改变职业判断 → 生成行动计划 → 现实反馈。
│
├── Approximation Tree / 分层逼近树
│   [placeholder] 把复杂 Quest 拆成层级结构。
│   [placeholder] 根目标 → 子方向 → 对象 → 行动 → 当前叶子节点。
│
├── Action / 下一步行动
│   表示为了推进某个 Quest 或 Object，当前应该做什么。
│   它是从理解走向执行的桥。
│
├── Decision / 决策记录
│   [placeholder] 可以作为 Object、ArtifactRef 或 Feedback 的一种形态。
│   [placeholder] 用于记录选项、判断标准、依据、结果和后续影响。
│
├── ArtifactRef / 产物引用
│   表示已经产生的文档、代码、表格、邮件、PPT、计划、报告等产物。
│   它记录产物从哪里来、服务哪个对象、是否经过审核。
│
├── Feedback / 反馈与复盘
│   表示产物或行动有没有用、现实是否改变、对象是否需要更新、Quest 是否需要修正。
│   它让系统产生长期复利。
│
├── Object Event / 对象事件
│   [placeholder] 记录对象的演化历史。
│   [placeholder] 例如创建、更新属性、增加关系、生成产物、收到反馈、状态变化。
│
├── Artifact Lineage / 产物谱系
│   [placeholder] 记录一个产物由哪个 Quest、Object、Action、Agent、Knowledge、Capability 产生。
│
└── Creation Methodology / 创造方法论骨架
[placeholder] 包括对象化、接口化、因果化、分层逼近、行动化、产物化、反馈演化。
↓
knowledge / 软性知识层
负责提供“怎么想”和“依据什么判断”。
它不是 storage，也不是简单笔记库，而是可被 creation、agents、workflows 调用的认知资产。
├── Domain Knowledge / 行业知识
│   包括销售、法律、教育、医疗、软件工程、创业、职业规划等领域知识。
│
├── Principles / 原则
│   用户或系统沉淀出来的判断原则、设计原则、行动原则。
│
├── Skills / 技能
│   作为 knowledge 的一种。
│   例如职业路线比较 skill、读书原则提炼 skill、代码 review skill、签证材料整理 skill。
│
├── Patterns / 模式
│   反复有效的思考模式、写作模式、分析模式、执行模式。
│
├── Examples / 案例
│   成功案例、失败案例、用户历史案例、行业样例。
│
├── Checklists / 检查清单
│   质量检查、交付检查、风险检查、代码检查、材料检查。
│
├── Rubrics / 评价标准
│   用于评估产物质量、学习效果、项目可行性、职业路线优劣。
│
├── Prompt Patterns / 提示模式
│   可复用的 prompt 结构，但不等同于整个 knowledge。
│
├── Context Briefs / 上下文摘要
│   [placeholder] 可复用背景摘要，可以来自 creation artifact，也可以成为 knowledge 资产。
│
└── Knowledge Evolution / 知识迭代
[placeholder] 从使用结果和反馈中总结更好的 skill、原则、checklist、方法论。
↓
agents / 执行主体层
角色化的执行抓手。
Agent 不是世界观中枢，而是拿着 knowledge 和 capabilities 去完成具体任务的主体。
├── Research Agent / 研究 Agent
│   负责资料收集、信息整理、市场研究、背景调研。
│
├── Code Agent / 编码 Agent
│   负责代码阅读、修改、测试、PR 总结、Claude Code 调用。
│
├── Writing Agent / 写作 Agent
│   负责文档、邮件、报告、README、SOP、课程材料生成。
│
├── Review Agent / 审核 Agent
│   负责检查质量、发现漏洞、提出修改意见。
│
├── Career Agent / 职业规划 Agent
│   [placeholder] 负责职业路线、海外路径、简历、求职策略等任务。
│
├── Teaching Agent / 教学 Agent
│   [placeholder] 负责课程设计、学生分析、教案生成、课后反馈。
│
├── Product Agent / 产品 Agent
│   [placeholder] 负责需求分析、MVP 规划、用户流程、产品定位。
│
└── Agent Capability Binding / Agent 能力绑定
[placeholder] 定义 Agent 可调用哪些 knowledge、workflow、capability，以及是否需要 runtime approval。
↓
workflows / 稳定套路层
用户长期沉淀下来的固定处理流程。
它不是枚举所有 tool-specific 场景，而是稳定的做事模式。
├── Weekly Review / 周复盘
│   稳定复盘近期 Thought、Message、Action、Artifact、Feedback。
│
├── Idea Evaluation / 想法评估
│   把一个想法转成 Object，评估可行性、价值、风险、下一步。
│
├── Book Note Distillation / 读书笔记提炼
│   从书籍笔记中提炼概念、原则、反思、行动清单。
│
├── Project Planning / 项目规划
│   把 Quest 或 Object 拆成计划、任务、里程碑、产物。
│
├── Career Decision Review / 职业决策复盘
│   [placeholder] 对职业路线、国家选择、项目申请、工作机会进行结构化比较。
│
├── Lesson Plan Generation / 教案生成
│   [placeholder] 面向英语老师或教育场景的稳定备课流程。
│
├── Code Change Review / 代码变更复盘
│   [placeholder] 对代码修改、测试、PR、风险进行稳定检查。
│
└── Workflow Registry / 稳定流程注册表
[placeholder] 存放用户确认有效、值得复用的流程。
↓
capabilities / 可调用物理能力层
负责管理 CreatorMesh 可以调用的物理能力和外部能力。
它是手和工具箱，不是大脑。
├── runners / 执行环境能力
│   负责真正执行任务。
│
│   ├── Claude Code Runner
│   │   通过 Claude Code 执行代码阅读、规划、修改、测试等任务。
│   │
│   ├── Script Runner
│   │   [placeholder] 执行本地脚本、命令、自动化任务。
│   │
│   ├── Human Runner
│   │   [placeholder] 当某一步必须由人完成时，作为可等待的人类执行能力。
│   │
│   ├── Codex Runner
│   │   [placeholder] 未来接入 Codex 类执行环境。
│   │
│   └── OpenHands / Aider Runner
│       [placeholder] 未来接入其他开源 coding agent 执行环境。
│
├── connectors / 外部系统连接能力
│   负责连接外部工具、平台、数据源。
│
│   ├── Notion Connector
│   │   读写 Notion 页面、块、搜索结果等。
│   │
│   ├── GitHub Connector
│   │   [placeholder] 读写 repo、issue、PR、commit、review。
│   │
│   ├── Gmail Connector
│   │   [placeholder] 读取邮件、生成草稿、发送或归档邮件。
│   │
│   ├── Calendar Connector
│   │   [placeholder] 读取日程、创建事件、处理提醒。
│   │
│   ├── File System Connector
│   │   [placeholder] 读取和写入本地文件。
│   │
│   ├── Database Connector
│   │   [placeholder] 连接数据库或本地结构化数据。
│   │
│   └── MCP Connector
│       [placeholder] 未来通过 MCP 接入长尾工具生态。
│
└── models / 模型能力
[placeholder] 未来的 model-provider / inference 能力层。
[placeholder] 包括 Claude、GPT、Gemini、本地 LLM、embedding、reranker、vision model 等。
[placeholder] 注意：models 不是系统大脑。Creation 是世界观，runtime 是 LLM loop，models 只是推理能力提供者。
↓
governance / 治理与审批层
负责权限、安全、成本控制、审批策略、外部副作用控制。
它提供规则，runtime 在执行路径中调用这些规则。
├── Permission Policy / 权限策略
│   定义 safe-read、write、execute、external-side-effect、destructive 等权限等级。
│
├── Approval Policy / 审批策略
│   决定哪些操作需要 Human Review。
│
├── Safety Boundary / 安全边界
│   防止危险操作、破坏性操作、未授权外部副作用。
│
├── Cost Control / 成本控制
│   [placeholder] 限制模型调用、工具调用、外部服务成本。
│
├── Audit Policy / 审计策略
│   [placeholder] 记录关键决策、工具调用、审批记录。
│
└── Governance Evaluator / 治理评估器
根据操作类型、权限、上下文和审批状态，判断是否允许执行。
↓
storage / 状态持久化层
负责保存长期状态、运行状态、对象图、产物和反馈。
它不定义语义，只负责可靠保存。
├── Quest Store / Quest 存储
│   [placeholder] 保存用户长期追问。
│
├── Object Store / 对象存储
│   [placeholder] 保存 CreatorObject、属性、状态。
│
├── Relation Store / 关系存储
│   [placeholder] 保存对象关系图。
│
├── Action Store / 行动存储
│   [placeholder] 保存待执行、执行中、已完成行动。
│
├── Artifact Store / 产物引用存储
│   [placeholder] 保存 ArtifactRef 和产物元信息。
│
├── Feedback Store / 反馈存储
│   [placeholder] 保存用户复盘、现实结果、评价信号。
│
├── Session Store / 会话存储
│   [placeholder] 保存 runtime session、context summary、run state。
│
├── Event Log Store / 事件日志存储
│   [placeholder] 保存运行事件、对象事件、工具调用记录。
│
└── Audit Store / 审计存储
[placeholder] 保存治理和权限相关审计记录。
↓
outputs / 产物生成与写回层
负责把系统结果变成真实产物。
outputs 负责 materialization，connectors 负责外部系统同步或写入。
├── Document Output / 文档产物
│   Markdown、PDF、Word、README、设计文档、申请材料。
│
├── Code Output / 代码产物
│   patch、diff、commit message、PR description、测试报告。
│
├── Slide Output / 幻灯片产物
│   [placeholder] PPT、课程课件、汇报材料。
│
├── Email / Message Draft Output
│   [placeholder] 邮件草稿、客户回复、消息回复。
│
├── Table / Report Output
│   [placeholder] 路线比较表、评分表、项目计划、复盘报告。
│
├── Image / Visual Output
│   [placeholder] 图示、流程图、课程视觉材料。
│
├── External Write-back Payload
│   [placeholder] 准备写入 Notion、GitHub、Gmail、Calendar 等系统的 payload。
│
└── Artifact Materializer / 产物实体化器
[placeholder] 把 creation/runtime 的结果转换为可保存、可查看、可交付的产物。
↓
shared / 通用工具层
只放小型、无业务语义、无架构中心化风险的工具函数。
├── ids / ID 工具
│   UUID、短 ID、命名辅助。
│
├── time / 时间工具
│   时间戳、日期格式化。
│
├── errors / 错误工具
│   通用错误包装和分类。
│
├── validation / 校验工具
│   简单输入校验。
│
└── testing helpers / 测试辅助
轻量测试工具，不包含产品语义。


################
***经验教训：
1. gpt非常容易再设计代码框架时，被你现在的思路带偏。
1. 一开始一定要想清楚，你产品要解决的问题，和其他产品的差异化，核心优势，然后才能一步步逼近你真正的架构，而不是被gpt牵着鼻子走去设计。
1. 让你的CreatorMesh拥有批判性思维非常重要，可以写在核心skil里面。

####################
把7*24作为一个具体领域的实现，并融合进去
1. gpt 完成了7*24 初版的设计，并且把代码直接更新到了CreatorMesh中。
1. 回到Claude：
```c++
>>融合
在claude code的构建下，这两个项目会不会分叉越来越远，因为我是中途改了方向。 前一个我是要给不同角色的人设计通用的AI agent架构，设想非常大。 后一个我是从实用的角度出发，首先

作为一个开发者，我要打通7*24小时不停的为我拆成熟的商业计划书Idea，作为一个超级个体（相当于一个小团队），承担不同的角色，进行设计和开发迭代，并且是逐渐的扩展。

我当初之所以把后一个代码的项目，决定直接放在这个项目下，是觉得，他最终会演化成第一个刚开始的设想，最终在架构上会趋于统一。  所以我直接基于这个项目，进行了转向并开发。

但是我现在最担心的是，开发后一个想法的过程中，实际代码是和前一个中设计的目录结构完全隔离的，未来重构要花很大的成本。 我不知道该怎么解决这个问题。

我现在的想法是，能够通过文档或者其他方式，尽可能的融合两者的理念，并且在后续的claude code持续迭代过程中，架构上能趋于重合。 你有什么好的建议

❯ /model opusplan

⎿  Set model to Opus in plan mode, else Sonnet

❯ 不仅要有个Map，项目整体的蓝图计划，包括文档介绍，也要融合，相当于phase1启动做的事，是从实际开始从0到1逐渐增加。是一个领域的具体实现。

而之前做的事，是顶层设计，考虑到未来很多需求去规划的框架。 所以我想让你完成上面1和2的同时，把已有的所有doc再梳理一遍，看看有没有精简融合的，以及需要更新的。

同理，对目前的md凡是影响到每次claude code分析的文档型，一并帮我做了。
---------------------------
● 提交完成。234b4cb，30 个文件，317 增 / 311 删。

  完成汇总：
     
  ┌──────┬───────────────────────────────────────────────────────────────────────────────────────┐
  │ 类型 │                                         内容                                          │
  ├──────┼───────────────────────────────────────────────────────────────────────────────────────┤
  │ 新建 │ docs/blueprint.md（北极星）、docs/control-plane/convergence.md（术语对照表）          │
  ├──────┼───────────────────────────────────────────────────────────────────────────────────────┤
  │ 删除 │ AGENTS.md、docs/project-structure.md、docs/vision.md                                  │
  ├──────┼───────────────────────────────────────────────────────────────────────────────────────┤
  │ 重写 │ CLAUDE.md（唯一权威，统一阅读顺序）                                                   │
  ├──────┼───────────────────────────────────────────────────────────────────────────────────────┤
  │ 标记 │ 5 个 DOC-ONLY 模块 + console 加 Status: Planned/Frozen                                │
  ├──────┼───────────────────────────────────────────────────────────────────────────────────────┤
  │ 修复 │ 5 个 README 里的过时模块名 + 3 个活跃 skill 文件里的层级顺序                          │
  ├──────┼───────────────────────────────────────────────────────────────────────────────────────┤
  │ 更新 │ harness 测试（检查 CLAUDE.md + blueprint.md 替代 AGENTS.md）、control-plane/ 目录索引 │
  └──────┴───────────────────────────────────────────────────────────────────────────────────────┘
  
  下次 Claude Code 开任何任务，都会读到统一的 blueprint → progress → convergence 链，Phase 1 命名不会再和 Phase 0 抽象漂移。
--------------------------

>>清理
CreatorMesh这个项目，是我使用ClaudeCode编写的第一个项目，因为对claude code不了解，当时有很多荣誉的设计，比如接口，Readme，自己定义的Progress，还有自己定义的一些skill，比如以下当时天真的设计的harness流程：
Harness成本和质量以及开发迭代的经验：
    1. 核心思路：依据“分层抽象，接口树”思路，做索引压缩。
    2. 具体：前2后4，前2是navigate+plan，后4是：更新Interface+Design+readme+Progress，Skills是可选（积累多次会话才使用）。 》〉 后4总是遗漏，所以有什么方案解决，比如workflow中required node？？？》〉未来试试
    3. 1个逼近设计goal，代替现在的全局goal，从产品角度，一步步逼近（按照产品逼近思路）。然后交给PM agent去独立完成，对么？？？ 》〉》定义我们现在要做什么
    4. 1压缩：要做的 和 已经做的，求DIFF。 总结压缩对齐整个项目目标，生成当前任务推荐，和聚焦新的需求，用于多llm切换和当前目标明确。 其实也是Issues产生的根本。
  现在看，很多都不是必须的。 请你结合你对claude code最佳实践的了解，这里面有哪些是冗余的设计，或者至少在现在这个项目体量是冗余的设计，
  帮我做review瘦身，删除掉不需要的东西。让项目更轻。 让每一行代码都有实际的意义。
  当然，不要动我后来加的phase1的任何代码，以及尽可能不要动之前项目的框架代码
  
----------
完成。409d212，56 个文件变动，删除了 7877 行，新增仅 3 行。

  最终瘦身结果：

  ┌──────────────────────────┬────────────────────────────────────────────┐
  │           类别           │                  删除数量                  │
  ├──────────────────────────┼────────────────────────────────────────────┤
  │ INTERFACE.md + DESIGN.md │ 32 个文件                                  │
  ├──────────────────────────┼────────────────────────────────────────────┤
  │ 冗余 docs                │ 11 个文件                                  │
  ├──────────────────────────┼────────────────────────────────────────────┤
  │ Skills                   │ 6 个（仅保留 creator-progress-maintainer） │
  ├──────────────────────────┼────────────────────────────────────────────┤
  │ templates/               │ 2 个文件                                   │
  ├──────────────────────────┼────────────────────────────────────────────┤
  │ console 历史文档         │ 3 个文件                                   │
  └──────────────────────────┴────────────────────────────────────────────┘
  
  现在项目里每一行文档都有实际意义
  
  ----------------------------
  
```

  ##################
  全局设计探讨
```javascript
接下来我们要探讨一个问题。                                                                                                                                               
  我是一个独立软件开发者，超级个体。作为一个小型创业团队，需要做的事情，我都要做，而且都想尽可能在CreatorMesh里面自动化，这是我的终极目标。不过现在这个阶段，我们先来讨论  
  ：我有一个项目或者产品创业idea，经过了idea_factory and idea_eval两个模块，最终产出一个大致的想法。                                                                       
  对于产出的idea涉及软件开发的idea，假设我并不清楚一步一步怎么拆解，最终把他变为代码，最终成为一个成熟的产品。 这里面涉及：很多角色的划分. 同时,单单就写代码这一项.        
  我们不可能第一次就把所有的事情想清楚,即使想清楚也不可能一次就把上下文全给claude code,让他一次执行完,这是不现实的. 现实的做法就是                                         
  任务切分,然后逐步可控的迭代逼近最终要的东西. 所以我想和你先探讨要达到这个终极目标的实现方案,和技术可能性以及方法论层面.以及哪些是必要的,我们先从必要的入手开始搭建.      
  我也搜索了一下,开源有他们的方案和思路,具体介绍如下:                                                                                                                      
  ## AI Company Operating System：开源项目参考与可借鉴点                                                                                                                   
                                                                                                                                                                           
  目标不是做一个单纯 coding bot，而是构建一个面向超级个体和小型创业团队的 AI                                                                                               
  公司操作系统。系统要把产品、调研、开发、测试、运营、内容、增长、客服、财务、复盘等职能，拆成可执行、可追踪、可验证、可审查、可沉淀的 workflow。                          
                                                                                                                                                                           
  可以参考以下开源/公开项目的设计思想：                                                                                                                                    
                                                                                                                                                                           
  ### 1. Archon：Workflow-first / 流程显式化                                                                                                                               
                                                                                                                                                                           
  Archon 的核心思想是把 AI coding 流程定义成可重复执行的 workflow，例如 planning、implementation、validation、code review、PR creation，而不是每次靠临场 prompt 让 AI      
  自由发挥。它强调用 YAML workflow 让 AI coding 更确定、更可重复。:contentReference[oaicite:0]{index=0}                                                                    
                                                                                                                                                                           
  可借鉴点：                                                                                                                                                               
  - 把 AI 工作流显式化                                                                                                                                                     
  - 把“计划、实现、验证、审查、PR”拆成阶段                                                                                                                                 
  - 每个 workflow 有固定输入、输出和完成标准                                                                                                                               
  - 不让 AI 无边界自由发挥                                                                                                                                                 
                                                                                                                                                                           
  适合借鉴到：                                                                                                                                                             
  - coding-task workflow                                                                                                                                                   
  - research-task workflow                                                                                                                                                 
  - product-task workflow                                                                                                                                                  
  - review-task workflow                                                                                                                                                   
                                                                                                                                                                           
  ### 2. Stoneforge：多 Agent 编排 + Steward 模式                                                                                                                          
                                                                                                                                                                           
  Stoneforge 定位为开源 multi-agent orchestration platform，用于并行运行 AI coding workflows、自动任务分发和合并管理。它的核心启示是：多 Agent                             
  并行时，需要明确的调度者、执行者和合并/审查角色。:contentReference[oaicite:1]{index=1}                                                                                   
                                                                                                                                                                           
  可借鉴点：                                                                                                                                                               
  - Director / Worker / Steward 分层                                                                                                                                       
  - 多个 agent 可以并行执行不同任务                                                                                                                                        
  - 每个任务需要隔离执行环境                                                                                                                                               
  - 最终合并需要专门的 steward / reviewer 控制                                                                                                                             
  - 不同 agent 不应共享混乱状态                                                                                                                                            
                                                                                                                                                                           
  适合借鉴到：                                                                                                                                                             
  - 多任务调度                                                                                                                                                             
  - 多 repo 管理                                                                                                                                                           
  - AI reviewer                                                                                                                                                            
  - human review gate                                                                                                                                                      
  - merge steward 设计                                                                                                                                                     
                                                                                                                                                                           
  ### 3. Emdash：Agentic Development Environment / 并行开发环境                                                                                                            
                                                                                                                                                                           
  Emdash 是一个开源 Agentic Development Environment，支持多个 coding agents 并行运行，并且让每个 agent 在独立 git worktree 中工作；它还支持本地或通过 SSH 在远程机器上运行 
   agent，并支持 diff review、创建 PR、查看 CI/CD checks。:contentReference[oaicite:2]{index=2}                                                                            
                                                                                                                                                                           
  可借鉴点：                                                                                                                                                               
  - 每个 agent 使用独立 git worktree                                                                                                                                       
  - 支持多个 coding agents 并行处理任务                                                                                                                                    
  - 支持远程服务器执行                                                                                                                                                     
  - 人类通过 diff / PR 做最终 review                                                                                                                                       
  - agent provider 应该可替换，不绑定单一模型                                                                                                                              
                                                                                                                                                                           
  适合借鉴到：                                                                                                                                                             
  - worktree isolation                                                                                                                                                     
  - remote runner                                                                                                                                                          
  - parallel coding tasks                                                                                                                                                  
  - agent provider abstraction                                                                                                                                             
  - diff review UI                                                                                                                                                         
                                                                                                                                                                           
  ### 4. Composio Agent Orchestrator：PR 生命周期自动化                                                                                                                    
                                                                                                                                                                           
  Composio Agent Orchestrator 的定位是管理一组并行 AI coding agents，每个 agent 有自己的 git worktree、branch 和 PR；它还强调当 CI 失败时让 agent 修复，当 reviewer        
  留评论时让 agent 处理，只有需要人类判断时才升级给人。:contentReference[oaicite:3]{index=3}                                                                               
                                                                                                                                                                           
  可借鉴点：                                                                                                                                                               
  - 一个 agent 一个 worktree / branch / PR                                                                                                                                 
  - CI failure 可以自动回流给 agent 修复                                                                                                                                   
  - review comments 可以自动回流给 agent 处理                                                                                                                              
  - 只有关键判断才需要 human escalation                                                                                                                                    
  - task tracker / GitHub / Linear 等外部系统可以抽象化                                                                                                                    
                                                                                                                                                                           
  适合借鉴到：                                                                                                                                                             
  - CI fix loop                                                                                                                                                            
  - review comment fix loop                                                                                                                                                
  - escalation policy                                                                                                                                                      
  - executor abstraction                                                                                                                                                   
  - PR lifecycle management                                                                                                                                                
                                                                                                                                                                           
  ### 5. OpenHands Resolver：Issue → PR 自动修复模式                                                                                                                       
                                                                                                                                                                           
  OpenHands Resolver 的典型模式是根据 GitHub issue 自动解决问题、创建 branch、commit 和 PR。相关讨论中也提到 PR review、CI failure、merge conflict                         
  等后续自动化场景。:contentReference[oaicite:4]{index=4}                                                                                                                  
                                                                                                                                                                           
  可借鉴点：                                                                                                                                                               
  - Issue 是任务入口                                                                                                                                                       
  - Agent 自动理解 issue                                                                                                                                                   
  - Agent 修改代码并创建 PR                                                                                                                                                
  - 后续可以扩展到 PR review / CI 修复 / merge conflict 处理                                                                                                               
  - 适合把 GitHub 当作 agent 工作台                                                                                                                                        
                                                                                                                                                                           
  适合借鉴到：                                                                                                                                                             
  - issue-driven development                                                                                                                                               
  - automatic PR generation                                                                                                                                                
  - issue resolver                                                                                                                                                         
  - bug fix automation                                                                                                                                                     
  - reviewer agent                                                                                                                                                         
                                                                                                                                                                           
  ### 6. Claude Code GitHub Action：Issue / PR Comment 触发执行                                                                                                            
                                                                                                                                                                           
  Claude Code GitHub Action 是通用 GitHub Action，可以在 issue 或 PR 中通过 `@claude`、issue assignment 或显式 prompt                                                      
  触发，回答问题或实现代码修改，并支持多种认证方式。:contentReference[oaicite:5]{index=5}                                                                                  
                                                                                                                                                                           
  可借鉴点：                                                                                                                                                               
  - issue / PR comment 可以作为任务入口                                                                                                                                    
  - agent 可以直接在 GitHub 工作流中运行                                                                                                                                   
  - GitHub Actions 适合作为轻量 executor runtime                                                                                                                           
  - 适合早期借用，而不是一开始自研 executor                                                                                                                                
                                                                                                                                                                           
  适合借鉴到：                                                                                                                                                             
  - Phase 1 executor                                                                                                                                                       
  - GitHub issue/comment trigger                                                                                                                                           
  - coding-task implementation                                                                                                                                             
  - PR update loop                                                                                                                                                         
                                                                                                                                                                           
  ### 7. GitHub Copilot Coding Agent：计划、分支、diff、PR                                                                                                                 
                                                                                                                                                                           
  GitHub Copilot cloud agent 的公开文档强调：agent 可以研究 repository、创建 implementation plan、在 branch 上做代码修改；人类可以 review diff、继续迭代，并在准备好时创建 
   PR。:contentReference[oaicite:6]{index=6}                                                                                                                               
                                                                                                                                                                           
  可借鉴点：                                                                                                                                                               
  - 先理解 repo，再制定实现计划                                                                                                                                            
  - 在独立 branch 上工作                                                                                                                                                   
  - 人类 review diff                                                                                                                                                       
  - 通过 PR 完成交付                                                                                                                                                       
  - coding agent 应嵌入现有 GitHub 工作流，而不是绕开它                                                                                                                    
                                                                                                                                                                           
  适合借鉴到：                                                                                                                                                             
  - plan-before-code                                                                                                                                                       
  - branch isolation                                                                                                                                                       
  - PR-based delivery                                                                                                                                                      
  - human-in-the-loop                                                                                                                                                      
                                                                                                                                                                           
  ### 8. Aider：测试 / lint / 自动修复闭环                                                                                                                                 
                                                                                                                                                                           
  Aider 这类 terminal coding agent 强调自动 lint、自动测试，并能根据 lint/test failure 继续修复问题。:contentReference[oaicite:7]{index=7}                                 
                                                                                                                                                                           
  可借鉴点：                                                                                                                                                               
  - 代码生成后必须跑 lint/test                                                                                                                                             
  - 测试失败应自动回流给 agent 修复                                                                                                                                        
  - agent 不只是写代码，也要处理验证失败                                                                                                                                   
  - validation loop 是 coding-task 的核心                                                                                                                                  
                                                                                                                                                                           
  适合借鉴到：                                                                                                                                                             
  - validation stage                                                                                                                                                       
  - test failure fix loop                                                                                                                                                  
  - local CLI executor                                                                                                                                                     
  - developer-in-terminal workflow                                                                                                                                         
  ## 从开源项目抽象出的共同方法论                                                                                                                                          
                                                                                                                                                                           
  这些项目虽然形态不同，但共同原则高度一致：                                                                                                                               
                                                                                                                                                                           
  1. Workflow-first                                                                                                                                                        
  不要让 AI 随机工作，而是把任务拆成明确阶段：需求、计划、执行、验证、审查、交付、复盘。                                                                                   
                                                                                                                                                                           
  2. Git as External State                                                                                                                                                 
  Git / Issue / Branch / Commit / PR 是 AI 的外部状态层。重要结果必须落盘，可 diff、可回滚、可审计。                                                                       
                                                                                                                                                                           
  3. Isolation by Branch / Worktree                                                                                                                                        
  每个任务必须隔离执行。一个任务对应一个 branch 或 worktree，避免多个 agent 互相污染状态。                                                                                 
                                                                                                                                                                           
  4. PR as Delivery Unit                                                                                                                                                   
  AI 的交付物不是一句“完成了”，而是一个 PR。PR 必须能被人类 review，并包含 summary、changes、validation、risk、linked issue。                                              
                                                                                                                                                                           
  5. Validation Gate                                                                                                                                                       
  实现后必须运行 lint、test、build、type check、smoke test 等验证。验证失败应进入 fix loop。                                                                               
                                                                                                                                                                           
  6. Review Loop                                                                                                                                                           
  PR 不是终点。CI 失败、review comment、人工反馈都应该回流给 agent 继续修复。                                                                                              
                                                                                                                                                                           
  7. Human Gate                                                                                                                                                            
  AI 可以执行和修复，但最终 merge、发布、付款、对外承诺、数据删除等关键动作必须人工确认。                                                                                  
                                                                                                                                                                           
  8. Agent Role Separation                                                                                                                                                 
  不要做一个万能 agent。应拆分为 planner、coder、tester、reviewer、researcher、operator、growth、content、finance 等角色。                                                 
                                                                                                                                                                           
  9. Executor Abstraction                                                                                                                                                  
  不要绑定单一模型或工具。Claude Code、Copilot、Aider、OpenHands、Codex 等都应该只是 executor，可替换。                                                                    
                                                                                                                                                                           
  10. Control Plane First                                                                                                                                                  
  先建设任务调度、状态追踪、结果审查、权限控制、通知和复盘能力，再逐步内化 agent runtime。                                                                                 
  ## Coding-task 细化：需求 → 实现 → 测试 → PR                                                                                                                             
                                                                                                                                                                           
  Coding-task 是 AI 公司操作系统中的开发流水线。它的标准形态如下：                                                                                                         
                                                                                                                                                                           
  1. Structured Requirement                                                                                                                                                
  每个 coding task 必须包含 Objective、Background、Scope、Non-goals、Acceptance Criteria、Validation Commands 和 PR Requirements。                                         
                                                                                                                                                                           
  2. Plan Before Code                                                                                                                                                      
  AI 在写代码前先阅读项目结构、定位相关文件、分析影响范围，并输出 implementation plan。                                                                                    
                                                                                                                                                                           
  3. Isolated Execution                                                                                                                                                    
  一个任务对应一个 issue、一个 branch 或 worktree、一个 run、一个 PR。不得直接修改主分支。                                                                                 
                                                                                                                                                                           
  4. Implementation                                                                                                                                                        
  保持改动小而聚焦，不做 scope 外重构，不引入不必要依赖，不添加未要求的 UI、数据库、调度器或复杂框架。                                                                     
                                                                                                                                                                           
  5. Validation                                                                                                                                                            
  实现后尽可能运行 lint、format、unit test、build、type check、smoke test 或 demo command。无法运行时必须说明原因。                                                        
                                                                                                                                                                           
  6. Commit                                                                                                                                                                
  所有修改通过 commit 固化，不提交 secret、缓存、临时文件或无关格式化改动。                                                                                                
                                                                                                                                                                           
  7. Pull Request                                                                                                                                                          
  AI 的交付物是 PR。PR 必须包含 Summary、Changes、Validation、Risk、Linked Issue、Notes for Reviewer。                                                                     
                                                                                                                                                                           
  8. Review Loop                                                                                                                                                           
  CI 失败、review comment、人工反馈都应回流给 agent 修复。修复应继续提交到同一个 PR 分支。                                                                                 
                                                                                                                                                                           
  9. Human Gate                                                                                                                                                            
  AI 可以实现、测试、修复和提交 PR，但最终 merge、release、deploy 必须由人类确认。                                                                                         
  请你结合以上信息，我们先来探讨 
```
