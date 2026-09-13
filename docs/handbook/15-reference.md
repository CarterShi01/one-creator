# 速查表与术语

## 页面入口

| 要做什么 | 页面 |
| --- | --- |
| 处理需要我的事项、恢复工作 | 今天 |
| 与常驻助理对话 | 助理 → 对话 |
| 管理用户 Schedule | 助理 → 自动化 |
| 查看 Resident/Information 连接 | 助理 → 能力与连接 |
| 恢复 Session、处理自动执行 | 工作台 → 运行中心 |
| 进入上游 Agent Web 现场 | 工作台 → 执行现场 |
| 查看 Area / Goal / Project / Task | 空间 |
| 管理个人文件和 Notebook | 知识 |
| 接入机器、程序、成员 | 系统 → 连接 |
| 查看来源、存储和连接状态 | 系统 → 健康 |
| 查看基础设施与架构 Role Map | 系统/空间 → 基础设施或架构 |

## Agent 快捷入口

自然语言始终有效；下面是高级用户的稳定快捷方式。

| 入口 | 用途 | 是否写入 |
| --- | --- | ---: |
| `/oc` | Client status、upgrade、repair、leave | 视子命令 |
| `/ocgoal` | 查看/治理 Area、Goal、focus | 查看默认只读 |
| `/project` | 查看、创建、绑定、同步 Project | 预览确认后 |
| `/ask` | 落地前检查目标、约束和重复 | 否 |
| `/do` | 直接完成或规划 Task/DAG | 预览确认后 |
| `/next` | 列真正需要人的事项 | 否 |
| `/work` | 查看和管理 Task/DAG | 视子命令 |
| `/result` | 按 Task/Attempt/Session 解释结果 | 否 |
| `/learn` | 将本次经验分流到正确落点 | 明确确认后 |
| `/team` | 查询 Team、咨询、议事和 draft | 咨询只读 |

## 核心术语

| 术语 | 用户应该怎样理解 |
| --- | --- |
| Project | 一项长期业务/工程对象，连接方向、工作、知识和工作目录 |
| Workspace | Project 在某台机器上的已确认真实目录 |
| Task | 可独立推进、恢复和验收的一项工作 |
| Root Task | 一件完整工作的最终汇点；项目看板上的一张卡 |
| Task DAG | Root 的全部上游 Task 和真实依赖 |
| Task Context | spec、brief、notes、inherited、findings、acceptance 等执行材料 |
| Agent | 稳定的执行者配置，如 Codex、Claude、Pi |
| Machine | 账号已接入的一台真实机器 |
| Session | 一次可恢复的 Agent 工作现场，由运行 Provider 持有 |
| Attempt | 一次自动 Task 调度尝试，由 Prefect 持有 |
| Resident Assistant | 长驻的 Hermes 助理，用于对话、事件和 Schedule |
| Desk | 个人未分类文件空间，不属于某个 Project |
| Notebook | 带来源的原始或半整理资料 |
| Memory | 会改变后续行为的短结论和约定 |
| Team Profile | 可复用职责/能力声明，不是用户账号或临时 Squad |
| receipt | 一次写入、绑定、批准或运行的不可变证据摘要 |
| authority | 某类事实唯一可以最终裁决的系统 |

## 谁拥有哪类事实

| 事实 | Authority |
| --- | --- |
| 账号、权限、凭据台账 | OC Account |
| Project、Goal、Team 业务声明 | 对应 OC owner Module |
| Task、状态、依赖 | Kanboard |
| Task Context / OC-owned 文件 | OC Storage / Memory owner |
| 自动调度、暂停、重试 | Prefect |
| Agent、Host、Session、实时用量 | Omnigent 等 Hands Provider |
| Resident Conversation 和 cron 现场 | Hermes Provider |
| Notebook 正文 | Notebook owner |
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

## 安全红线

- 不把 Cookie、Authorization、密码、邀请码、token 或完整 Provider 原文写进 Git、截图和聊天。
- 不手写 Project 锚、机器路径或运行 identity。
- 不用浏览器缓存、日志、snapshot 或 transcript 代替业务 Authority。
- 不在失败后盲目重试创建；先按 ref 回读，避免重复 Project、Task、Attempt 或 Session。

## 下一步

- 不确定从哪里开始时回到[手册索引](README.md)；第一次使用走[最短完整闭环](00-start-here.md)，日常使用回到[“今天”](06-daily-loop.md)。
