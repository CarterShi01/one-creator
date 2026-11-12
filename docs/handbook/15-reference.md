# 速查表与术语

## 页面入口

| 要做什么 | 页面 |
| --- | --- |
| 处理需要我的事项、恢复工作 | 今天 |
| 与外部 Agent 协作 | Agent 自己的客户端；OC 中查看对应 Project/Work |
| 管理用户 Schedule | 自动化 |
| 查看 Information 能力与渠道 | 系统 → 信息集成 |
| 恢复 Session、处理自动执行 | 工作台 → 运行中心 |
| 进入上游 Agent Web 现场 | 工作台 → 执行现场 |
| 查看 Project 层级、Type、Tag、Resource 和 Task | 空间 → Project |
| 管理团队能力与角色 | 空间 → Team |
| 查看任务与运行现场 | 空间 → Work |
| 查看系统结构和 Role Map | 空间 → 架构 |
| 接入 Agent、通知、机器、程序和成员 | 系统 → 接入与权限 |
| 查看来源、存储和连接诊断 | 系统 → 健康 |

## 交给 Agent 的动作

页面上的按钮只复制一句话；把它发给你的 Agent 即可。自然语言始终有效，这些句子只是省得你自己组织语言。

| 页面 | 按钮 | 复制出的话 | 是否写入 |
| --- | --- | --- | ---: |
| 项目 | 存入 | 请用 OC 的 project/save，把这次对话里值得留下的内容存进项目「…」。 | 确认后 |
| 项目 | 整理 | 请用 OC 的 project/organize 整理项目「…」的资料。 | 确认后 |
| 项目 | 合并 | 请用 OC 的 project/merge 合并项目「…」里重复的资料。 | 确认后 |
| 项目 | 提炼 | 请用 OC 的 project/distill，从项目「…」里提炼可以复用的经验。 | 确认后 |
| 项目列表 | 新建项目 | 请用 OC 的 project/create 帮我新建一个项目。 | 确认后 |
| 工作 | 规划 | 请用 OC 的 work/plan 帮我把一件事拆成任务。 | 确认后 |
| 工作 | 等我处理的 | 请用 OC 的 work/next 告诉我现在有哪些事在等我处理。 | 否 |
| 工作（任务详情） | 讲讲结果 | 请用 OC 的 work/explain 给我讲讲任务「…」的结果。 | 否 |
| 工作 | 整理 | 请用 OC 的 work/tidy 整理我的任务。 | 确认后 |
| 团队 | 问问团队 | 请用 OC 的 team/consult 帮我看看这件事适合由谁来做。 | 否 |
| 团队 | 沉淀能力 | 请用 OC 的 team/capture，把这次用到的方法沉淀成团队能力。 | 只产生草案 |
| 消息 | 审阅 | 请用 OC 的 message/review 带我过一遍还没处理的消息。 | 按你的决定 |
| Agent | 盘点 | 请用 OC 的 agent/inventory 盘点你自己：你会什么、连着什么、有哪些定时任务，并记到 OC。 | 确认后 |
| Agent | 看全部 | 请用 OC 的 agent/overview 告诉我现在有哪些 Agent 连着 OC、各自在做什么。 | 否 |

## 核心术语

| 术语 | 用户应该怎样理解 |
| --- | --- |
| Project | 一项长期业务/工程对象，连接方向、工作、知识和工作目录 |
| Project Type | 强制行为类型；每个 Type 必须解析到同名 Team Role，所有 Type Role 都必须参与操作 |
| Tag | Project 的无行为轻量分类，如 `focus`、`category:product`；只用于筛选和描述 |
| Resource | Project 目录中的文件或文件夹，承载目标、约束、资料和长期结论 |
| Workspace | Project 在某台机器上的已确认真实目录 |
| Task | 可独立推进、恢复和验收的一项工作 |
| Root Task | 一件完整工作的最终汇点；项目看板上的一张卡 |
| Task DAG | Root 的全部上游 Task 和真实依赖 |
| Task Context | spec、brief、notes、inherited、findings、acceptance 等执行材料 |
| Agent | 稳定的执行者配置，如 Codex、Claude、Pi |
| Machine | 账号已接入的一台真实机器 |
| Session | 一次可恢复的 Agent 工作现场，由运行 Provider 持有 |
| Attempt | 一次自动 Task 调度尝试，由 Prefect 持有 |
| External Agent | 用户选择的模型与执行内环；自有 Session、Workspace、MCP 和 Connector |
| connected | Agent 已通过 MCP 连接 OC；OC 不能主动唤醒或控制它 |
| notified | Agent 在 connected 基础上可收到 OC Message 提醒；仍不代表 Session 受管 |
| managed | OC 可通过声明的 Session Provider 创建和控制受管 Agent Session |
| Team | 组织可复用的角色、能力和协作资源，不是 Project 的替代品 |
| Team Resource | Team 下的 Skill、规则或能力资料；不形成独立顶层对象 |
| receipt | 一次写入、绑定、批准或运行的不可变证据摘要 |
| authority | 某类事实唯一可以最终裁决的系统 |

## 谁拥有哪类事实

| 事实 | Authority |
| --- | --- |
| 账号、权限、凭据台账 | OC Account |
| Project、Type、Tag、层级与 Resource | Project owner；Type 行为来自 Team Role |
| Team 与 Team Resource | Team owner |
| Task 生命周期、状态、依赖 | OC Work |
| Task Context 的物理文件 | Project Resource；生命周期由 Work owner 管理 |
| 自动调度、暂停、重试 | Prefect |
| Agent、Host、Session、实时用量 | Omnigent 等 Hands Provider |
| Agent Session、模型、MCP 与 scheduler 现场 | 对应外部 Agent Provider |
| Git 代码和仓库文档 | Project Git |

Session 的实时内容始终由 Hands Provider 持有；OC 只保存恢复所需的关联引用，并在需要协作跟踪时保存 Task 绑定。未绑定团队 Task 的 Session 按当前账号的 Host 身份隔离，即使已有 Project 上下文也仍是个人现场；绑定团队 Task 后才在团队范围共享。

## 状态用语

| 页面状态 | 含义 |
| --- | --- |
| 空 | Authority 可达，并明确没有对象 |
| 未知 | 证据不足，不能判断 |
| 不可达 | 当前无法读取 Authority，事实可能仍存在 |
| 异常 | 已读取到明确失败或不变量不成立 |
| 尚未确认 | 对象已发现，但绑定/readiness 尚未通过 |
| 可恢复 | 历史现场仍可继续，不等于正在运行 |

## Agent 接入完成标准

| 状态 | 最短验证 |
| --- | --- |
| MCP 已连接 | 新 Agent Session 能读取一个当前账号获准的 OC 对象 |
| 通知已连接 | 测试 Message 到达目标 Agent，且 Agent 能通过 MCP 读取同一引用 |
| Session 已受管 | 受管机器和 Agent 在线，声明的 Session 可以创建并恢复 |

## 安全红线

- 不把 Cookie、Authorization、密码、邀请码、token 或完整 Provider 原文写进 Git、截图和聊天。
- 不手写 Project 锚、机器路径或运行 identity。
- 不用浏览器缓存、日志、snapshot 或 transcript 代替业务 Authority。
- 不在失败后盲目重试创建；先按 ref 回读，避免重复 Project、Task、Attempt 或 Session。

## 下一步

- 不确定从哪里开始时回到[手册索引](README.md)；第一次使用走[最短完整闭环](00-start-here.md)，日常使用回到[“今天”](06-daily-loop.md)。
