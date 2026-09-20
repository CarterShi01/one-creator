# TeamOps 垂直 Agent 工作台：产品实践与设计取舍

> ⚠️ 历史调研档：本文保留产品研究和设计映射，不作为当前 TeamOps 合同。

调研日期：2026-09-05。依据官方产品文档和工程文章；这不是产品采购比较，也不是引入新 Agent 框架的决定。
公开文档能证明产品提供某种机制，不能据此证明它在 OC 的效果、部署成本或每项功能的成熟度。
下文区分已有企业产品、开源基础设施与研究原型，所有 TeamOps 映射均为本项目的设计建议。

## 1. 值得借鉴的实践

### ServiceNow：把 Agent 放到正在处理的业务对象里

官方 in-product agentic AI 文档描述：在业务记录表单和 workspace 内展示 AI Workflows；用户能查看当前与
历史执行、步骤结果、引用来源，回答问题、批准下一步和取消运行，AI 修改字段也有标记。
这是与 Team 一级资源最接近的产品形态。
[官方说明](https://www.servicenow.com/docs/r/intelligent-experiences/in-product-agentic-ai.html)

**用于 TeamOps：** 从当前 Role/Skill/Tool 或一次运营事项进入，页面保存目标和产物关联。
自然语言、明确按钮和外部 Agent 的调用均作用于这个对象。首屏回答「改谁、做到了哪里、还缺什么」，
不是先要求用户选择一个聊天会话。

**不照搬：** ServiceNow 的业务数据库、流程引擎和 Agent 配置模型。OC 的 Contexture 和 owner Module 已有这些边界。

本轮追加核验其具体信息架构：Horizon 区分应用入口、列表与记录详情；记录内可放关联内容、活动历史和上下文侧栏。
长周期、单项聚焦的工作适合面包屑进入，多项并发高吞吐工作才更需要可同时打开的记录 Tab。
[Horizon 页面组织](https://horizon.servicenow.com/workspace/basics/creating-an-experience)
[Horizon 导航结构](https://horizon.servicenow.com/workspace/basics/structure)

AI Control Tower 的 Activity Center 集中呈现治理待办与 AI 推荐，支持直接解决或转到相应位置推进。
[Activity Center](https://www.servicenow.com/docs/r/intelligent-experiences/aict-activity-center.html)
这给 TeamOps 的启发是「统一审核队列 + 关联建设过程」，并非照搬其企业工单、职责分派或资产数据库。

### Salesforce Agentforce：把规则执行与模型判断的边界明确下来

Agent Script 的 hybrid reasoning 将可编程条件、动作顺序与自然语言指令组合；规则路径执行代码，
需要解释和判断的部分才交给模型。其官方架构文档也区分了流程编写、编译和运行。
[官方架构说明](https://architect.salesforce.com/docs/architect/fundamentals/guide/hybrid-reasoning-agentforce-builder-agent-script)

**用于 TeamOps：** Skill 指导 Agent 寻找和适配方案；Tool/Application 执行参数检查、权限、版本与采纳条件。
已选择候选后的「扫描」「比较」「停止」可直接走 API。开放式发现可以改变步骤，治理条件仍明确执行。

**不照搬：** 自建 Agent Script、图编译器或第二份 Role 模型；不要把每一步规则都写进 Hermes 专属 prompt。

### Microsoft Copilot Studio：同一次执行提供对话与活动图两种视图

官方活动页支持 Transcript + Map 和单独 Map，节点可查看输入、输出、错误与耗时；活动可来自对话或事件。
这些文档主要面向构建者的测试与诊断，不直接等同终端用户的工作界面，且文档列明某些活动不进入图。
[Review agent activity](https://learn.microsoft.com/en-us/microsoft-copilot-studio/authoring-review-activity)

**用于 TeamOps：** 将业务阶段图、产物和助手对话同步展示。普通视图聚合成「检查现状」「收集方案」「验证」；
原始 Tool 调用留在展开后的活动详情。其他 Hand Agent 执行 TeamOps 也产生同样的业务活动投影。

**不照搬：** 把平台构建者的拖拽编排器当成日常运营页，或向普通用户铺满底层 trace。

### LangGraph：等待与恢复要成为显式的执行语义

官方 interrupts 支持暂停后以相同 thread ID 继续、输入校验和人工编辑。恢复时中断节点会从头执行，
因此节点内副作用必须考虑幂等，不能假定“恢复”天然保证只执行一次。
[Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
[Durable execution](https://docs.langchain.com/oss/python/langgraph/durable-execution)

**用于 TeamOps：** 问题和回应绑定具体请求；刷新不重启任务；超时先查询执行回执，再决定能否重试。
暂停协调与终止已有外部任务分开表达。使用 Hermes 和 Provider 已有机制，先补薄的业务关联。

**不照搬：** 为获得中断按钮迁移到 LangGraph；不能把其持久恢复能力当成 Hermes 目前已经具备的能力。

### AG-UI / CopilotKit：文本、工具事件和状态同步是不同通道

AG-UI 定义了消息、工具调用和结果、状态快照及增量等事件。尤其 ToolCallEnd 可能只意味着参数发送结束，
不能据此认为外部工作已完成；StateSnapshot/StateDelta 是客户端同步手段。
[官方事件合同](https://docs.ag-ui.com/concepts/events)

**用于 TeamOps：** 从结构化事实更新候选卡、产物和阶段；用消息流提供解释。共享的是经授权的状态投影，
前端和 Agent 的写入都经过 OC API。选择候选、比较报告和待决问题使用固定组件。

**不照搬：** 把 Agent 输出的 JSON patch 直接用于修改 Team 声明；协议本身不提供业务授权、持久化或并发控制。
先保留现有 React 和原生事件连接；出现复用收益后再评估 SDK/协议适配。

### Magentic-UI：共同计划、途中接手、再交回 Agent

微软将它明确称为开源研究原型，提供可编辑计划、协作执行、动作检查与成功计划复用；其用户协作机制
值得参考，但不能归为已验证的企业运行底座。
[Microsoft Research](https://www.microsoft.com/en-us/research/blog/magentic-ui-an-experimental-human-centered-web-agent/)

**用于 TeamOps：** 用户能修改目标和候选选择、暂停自动推进、完成局部工作，再交回同一个事项。
成功经验经现有 Team 治理沉淀为 Skill，避免另建一套永久“计划模板”知识库。

**不照搬：** 默认引入多 Agent 编排、每个步骤都要求确认，或直接把运行计划自动升级成正式 Skill。

### Anthropic：以可验证结果决定复杂度

其工程文章区分固定 workflow 与动态 Agent，建议按任务需要组合简单模式；评测文章则区分执行 transcript
与环境中的实际 outcome，建议以适合任务的程序、模型或人工判定检查结果。
[Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
[Demystifying evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)

**用于 TeamOps：** 先用真实团队运营例子验证组合是否有效，再扩 Provider 和界面能力；Agent 一轮完成、
候选检查通过、Draft 批准、声明部署和最终能力有效分别展示，不以回答文字代替最终结果。

## 2. 本项目的产品选择

以上实践共同支持的是「围绕业务对象的人与 Agent 协作工作台」。这是设计综合，不是某厂商对 OC 的结论。
采用一个可往返的业务过程视图，默认不提供拖拽式通用流程编辑器。

### 2.1 三类视图各有职责

后续 Founder 澄清：下表只划分展示职责，不代表页面导航。Team 三级 Tab 使用「能力全景／能力建设／审核／任务」，
后台日/周历史 Session 学习作为任务场景，审核汇聚主动建设与后台推荐。完整场景关系见
[工作台设计](../briefs/team-discovery-workbench-implementation.md#场景与信息架构主动建设后台发掘统一审核)。
业务过程用于事项/批次详情，执行诊断作为各入口共享的下钻视图。

| 视图 | 用户正在做什么 | TeamOps 中的位置 |
|---|---|---|
| 能力定义 | 看有哪些职责、方法、操作与来源绑定 | 现有能力全景与节点详情 |
| 业务过程 | 推进一次引入、优化或调整，查看候选和证据 | 能力建设中以具体目标命名的记录，首期核心 |
| 执行诊断 | 查 Provider 运行、输入输出、失败和耗时 | 各记录内的搜索记录、验证结果、学习记录与失败原因 |

「过程视图」显示实际走过和计划中的业务步骤，允许分支；它不是第二套执行引擎。
计划只是意图。后端回执才能将一步标为成功；模型可说明理由，但不能自己授予通过状态。

### 2.2 一次运营，三种推进方式

- 其他 Hand Agent：读同样的 TeamOps Skill，调用同样的 Tool；操作结果在工作台可见。
- 团队 Hermes：同样使用 TeamOps；默认带当前事项上下文，并把原生会话交互接到页面。
- 人直接操作：选择候选、修改参数、执行检查、评审，通过同一应用 API 生效。

团队 Hermes 是默认协调执行者，不是管理声明。用户也可以只操作页面，或把事项交给另一 Agent。
没有登录工作台时，外部 Agent 仍能完整使用 TeamOps，不依赖浏览器存活。

### 2.3 阶段稳定，执行路径灵活

默认入口围绕用户意图：引入外部能力、优化现有能力、调整角色装备、排查能力问题。
TeamOps 的五类职责负责组织方法，不能强制每项运营都经过五个节点。

```text
引入外部能力
检查已有声明和历史收集 → 发现/提取候选 → 按需适配 → 适用检查与目标运行时验证 → 送审
                        ↘ 没有增量价值：记录理由，结束
优化已有 Skill
选择已审任务集 → 上游优化器运行 → current/candidate 比较 → 送审
调整已有装备
检查目标 Role 与已有能力 → 检查绑定和影响范围 → 复用有效证据/必要回归 → 送审
```

用既有、有界应用命令推进。运行中的计划可以修改；新的结果只能满足与其输入版本对应的阶段。

### 2.4 前端布局

```text
团队 / 能力建设 / 为 Researcher 接入资料核验能力
目标：researcher    当前：比较方案    [暂停自动推进] [更多]
┌──────────┬─────────────────────────────┬─────────────────┐
│ 建设列表 │ 过程：现状 ✓ → 来源 ✓ → 比较 ● │ 团队助手        │
│          │                             │                 │
│ 当前建设 │ 候选方案 / 适配改动 / 验证结果  │ 当前依据与建议  │
│ 其他事项 │                             │ [补充要求____]  │
│          │ A：已有收集    B：公开市场     │                 │
│          │ 文件与依赖    文件与依赖      │ 待你决定        │
│          │ 已知限制      已知限制        │ 选择方案 A / B  │
│          │ [比较证据] [选用] [继续搜索]   │ 或继续收集      │
│          │                             │                 │
│          │ ▸ 搜索记录与来源文件          │                 │
└──────────┴─────────────────────────────┴─────────────────┘
```

首屏优先目标、当前阶段、产物差异与下一步。Provider 名称放来源和执行详情，必要时在高级选项指定。
待决问题由同一个请求驱动，在助手和阶段上定位到同一位置，不出现两个独立确认结果。
窄屏按「工作区 / 助手」切换；刷新回到同一事项和选中产物。

### 2.5 人介入的具体含义

| 动作 | 应有行为 |
|---|---|
| 补充要求 | 保存事项约束变更，通知协调 Agent 重新读取；未提交编辑不进入 Agent 上下文 |
| 选择另一个候选 | 更新选择；旧试验保留为历史，与新选择相关的未完成步骤重算 |
| 暂停自动推进 | 停止接纳下一步自动动作；已有外部 Run 明确显示仍在运行或正在停止 |
| 人接手执行一步 | 相同命令返回相同结构化产物，Agent 恢复时读取结果，不重做 |
| 回答问题 | 绑定 pending request ID 和当前上下文；旧问题过期后不能误答新问题 |
| 重试 | 先确认旧运行状态；产生新的 attempt 或复用已有回执，不能丢失原错误 |
| 继续交给 Agent | 读取最新事项与执行引用，从当前有效进度继续，保留更换执行者的记录 |

通常的搜索、预览和已授权检查直接执行。只有缺少必要信息、需要实际选择或既有权限边界要求时才中断。
安全提示和确认频率不能取代明确的业务条件，也不应让日常工作变成逐步点头。

## 3. 最小技术增量与边界

- **事项记录**：为现有 Run、候选和 Draft 增加可关联的轻量运营记录；不新增 Team Blueprint、角色数据库、
  通用工作项系统或工作流 DSL。来源、产物和调用关联由实际动作自动写入，不依赖 Agent 主动讲述日志。
- **共享命令**：Contexture Tool 和 Human HTTP 调用同一 TeamOpsApplication；长链路动作携带已校验的
  operation_ref。只读查询不强制创建事项，单次操作可以直接使用。
- **状态同步**：初始快照、业务版本、事件游标；重新连接先补足业务快照。聊天消息与原生运行事件留在 Provider，
  OC 只保存自己拥有的业务变更和关联。没有上游重放能力时如实显示实时日志缺口。
- **并发**：人和 Agent 的变更检查业务 revision；同一事项只允许一个自动推进者，暂停/接手改变控制代次。
  Agent 失去推进权后旧请求不能再发起写步骤；已完成且输入仍有效的工具结果仍可保留。
- **执行**：Hermes 原生负责会话、工具循环和在线交互；第三方 Provider 原生负责算法、长任务和日程。
  若没有原生可靠恢复，显示中断并从有效业务产物续办，不宣称任意进程中断都能精确续跑。
- **隔离**：复用现有镜像，团队 Hermes 独立常驻 API/Home。候选试验使用目标 Hand 与受限环境，不继承
  管理 Agent 的写凭证。对话 Tab Resident 连接和运行不改。

已有 Resident Assistant 的 event、stop、clarify、message 接口可作为合同参考，不能直接复用其 Session 实例。
AG-UI 值得做接口映射评估；它不代替 MCP 的能力接口。LangGraph/Dify/Magentic-UI 暂不成为新运行依赖。
未来若已有运行时的恢复缺口持续成为主要成本，再对可替换适配方案做具体实验，而非先堆框架。

## 4. 先验证什么

首期用三项真实工作验收：从已收集来源引入一个 Skill、用 SkillOpt 优化一个已有 Skill、给一个 Role 调整已有装备。
同时验证同一事项能够从外部 Hand Agent 发起、在页面看到、人介入，然后由团队 Hermes 继续。

不以工具数量或聊天轮数评价成功，记录：

1. 从提出需求到出现可评审产物的时间，包括人实际投入的时间；
2. 目标运行时 current/baseline 与 candidate 的任务表现及回归结果；
3. 失败能否局部恢复，是否出现重复执行或旧结果误用于新版本；
4. 人能否看清等待原因并继续，不需要翻原始日志；
5. 三种入口是否复用同样的权限、操作和产物合同；
6. Team 环境空闲与负载资源占用、启动/恢复耗时、持久状态增长，不影响 Resident。

通过这一组具体例子后再扩展 Provider 和流程类型。平台化范围跟随真实复用，不预先承诺所有一级资源使用
同一套业务流水线。
