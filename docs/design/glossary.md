# 术语表

OC 专有名词只在这里定义一次；章节负责解释机制和边界。

### Shared Context Space

共享上下文空间：在人、Agent 和机器之间保有可授权、可接续的主题材料、职责方法与行动事实。
共享通过有权的稳定引用、精确版本和按需预算组合，不等于默认公开、全量塞入上下文或接管执行现场。

### Project

主题上下文目录，组织材料、决策与相关事项。子 Topic 仍是带 parent 的 Project；
普通材料子目录不会自动成为 Project。不要求先有目标、仓库、固定文种、Task 或 Team。
它不是 Agent 的本机执行 Workspace。

### Team

可复用职责与方法的组织，沿用同一原生 Role/Skill 图。通用职责与方法不要求执行 Hand；
Profile 是其中可分配给 Work 的执行子集，不是在线 Agent。
方法引用、执行分配、安装状态、权限与信任是不同关系。

### Contexture

`oc_app` 的应用框架。它提供 Contexture application、Role / Skill / Tool / Resource / Prompt 声明、惰性
编译、依赖注入、请求身份上下文、渐进披露和 MCP 投影。它不持有业务事实、不替业务模块授权、也不运行
Agent loop。项目索引：[`CarterShi01/Contexture`](https://github.com/CarterShi01/Contexture)。

OC 使用同一框架语言构造两套 Application：bound Runtime Index 组合披露与执行，unbound Architecture
Index 只有披露。两者的数据、Index、进程和 MCP session 都独立。

### DisclosureAPI

Contexture 的渐进导航接口，提供 `discover`、`open`、`open_for_person`。Runtime 与 Architecture 分别在
自己的 Index 上构造它；共享接口类型不意味着共享数据或索引。

### ExecutionAPI

Contexture 的执行接口，提供 `invoke_read_only`、`invoke`、`read_for_host`。只有 bound Runtime
Application 可以构造；Architecture Application 从结构上没有该接口。

### Capability

Agent 可发现的 Contexture Role、Skill、Tool、Resource 或 Prompt 声明。Capability 负责导航、说明、
schema 与调用翻译；业务语义属于同名 owner Module。

### Role

Agent 需要识别、进入和选择的稳定责任边界；它可以拥有 child Role、Skill 和 Tool。Role 不只表示人格或
线上业务模块；Hands、Infrastructure 等经业务决策接受的稳定产品抽象也可以是 Role。供应商 Agent、Distribution、
External、Storage、Cockpit、Operations 等技术来源、交付或部署目录不会仅因存在而成为 Role；
进程、任务、连接和数据库行等运行实例也只是 Tool 返回的数据或部署事实。

### Skill

Contexture Role 内的一组连贯工作能力，承载该工作的说明、Tool、Resource 与渐进披露边界。
Skill 不是 Agent 软件包，也不拥有独立数据库或执行进程。

### Resource

Contexture 可披露和读取的材料声明。它描述取得上下文的合同，不自动成为数据 authority。
Project Resource 与 Work Task Context 仍分别由各自 owner 决定路径、权限与生命周期。

### Telemetry

Contexture Runtime 对 Role/Skill 进入和 Tool 调用自动记录的旁路使用证据，包括 call count、error count
和 last-used time。它不进入 Disclosure，不代表对象健康，也不能反向影响 Agent 路由；当前没有公开的
通用 Telemetry Tool。

### Deployed Unit

Operations 内部聚合的物理部署记录，地址为 `deployed-unit://core/...`。`owner_ref` 是归属提示，不保证
解析为 Contexture Role。它不是 Contexture 节点，也不进入 Disclosure。

### Root Task

一件完整工作的稳定身份、最终集成与整体验收 Task，与成员使用同一种 Task 模型。
`affair_root_id` 指向自己或所属 Root，归属不再从依赖推导。
拆分保留 Root ID、URL 和评论；只读整体进展不是另一套事项状态机。

### Task DAG

同一类 Work Task 的执行前置图。事项成员与依赖分开，前置可约束一步或整件事；
共享前置不会被吸收进所依赖事项。Root 隐含等待自身成员完成，循环检测计入这个等待。
OC 不另造 WorkItem 或第二张 DAG。现行完整合同见
[`20-modules/work.md`](20-modules/work.md)。

### Task Context

Work 控制生命周期的 Task 范围 Markdown 执行记录，以
`work://task/<task>/context/<doc>` 寻址。正文落在 `OC_LOCAL_CONTENT_ROOT/content/work/<task>/context`；
该根默认是 `OC_STORAGE_ROOT/content`，因此默认物理路径确有两层 `content`。Task Context 不属于 Project。
Work 按 Task DAG 管理 `spec/brief/inherited`；Task Context 自身不拥有状态、DAG 或租约。
其 trust 为 working/archived，不自动等于可供其它任务默认相信的长期知识。

### Context Binding

一次工作明确选择的来源 ref、精确 version、required 与 usage；引用 Project 资料、Task Context 或 Team 方法，
不复制正文。候选发现、版本固定与按预算读取是不同步骤；必需缺口不能用空内容或最新版冒充成功。

### Task Lease

Work 授予一个 Agent 对一个 Task 的排他执行权。Agent 经 MCP `work/claim` 的 `next-task` 或 `claim-task`
领取，得到只返回一次的令牌；之后的 `report-progress`、`ask-human`、`submit-task`、`release-task` 都凭令牌
进行。每个 Task 至多一份未结束租约，每次汇报按政策续约并返回人的当前指令
（continue / pause / wait / stop）。等待人的回答有独立期限，不是无限等待；到期、连续失败与人的停止分别
走 Work 的回收、阻塞或撤销规则。自动 Task 只能经有效租约提交完成。默认期限、资格与证据合同只在
[Work](20-modules/work.md)维护。

### Wake Level

谁让 Agent 去领任务，只有两种：`resident` 是 OC 自动驾驶，它在 Agent 所在机器上自己领取并启动 Agent；
`human` 是其余所有 Agent，由人告诉它去领。OC 不提供、也不记录 Agent 自我唤醒的方式
（定时查看、会话钩子、厂商消息、事件订阅）；旧数据里的这些取值一律读作 `human`。

### Substrate

被至少两个产品域消费、没有业务 authority、具有独立合同与生命周期的共享技术底座。当前包括 Machine
catalog、inference router、tool access 与 connectivity。Substrate 不是 `common/`；
owner-local `runtime.yaml` 不编译为 Contexture Role。

### Managed Unit

Distribution 安装到机器并用 owned-file ledger 管理生命周期的 OC Client 交付单元。
它不是业务 Capability，也不是 Deployed Unit。安装账本使用的 `component` 字段和 `components/` 路径是磁盘
格式，不表示业务模块或执行权威。

### owner Module

独占解释一类业务事实的模块，目录为 `oc_app/modules/<name>`，共十个。它通过自己的 Module API 对外，内部按
Application、Domain、Adapter 分层；较大的模块（Automation、System）先按组件分子包，组件内部再分层。一个事实可以有多个投影，但只能有一个 owner。

### Module API

owner Module 在 `api/` 暴露的进程内业务合同：稳定的 Command、Query、DTO 和公开错误。它不是 HTTP，
也不暴露 Application、Domain、Repository 或 Provider 实现类型。

### Application

模块内组织用例的层，负责授权、事务边界、幂等、跨对象定序、补偿和 outbound Port；调用 Domain
执行纯业务规则。

### Domain

模块内不依赖框架或 I/O 的业务层，包含实体、值对象、状态机、不变量和政策。

### Adapter

把入站协议翻译到 Module API，或把 Application Port 接到 Object DB、文件、Git、通知渠道
等具体技术的边缘实现。Adapter 翻译形状，不决定业务政策。

### Host

拥有一个进程的启动、监听、生命周期、传输安全、认证、health 和协议 mount 的运行容器。Host 不拥有
业务事实；对象图由 Bootstrap 装配。

### principal

Host 验证 credential 后绑定到单次请求的身份主体，包含 subject、scope 和 claims。认证形成 principal，
owner Module 再根据它和业务对象执行授权。

### authority

对一类事实有最终解释权的系统或 owner。OC 自有数据库/文件、外部 Provider 或外部 Agent
都可分别成为 authority；cache、projection、observation 和 recovery evidence 不是第二 authority。

### projection

从 authority 即时或定期派生的接收者视图，例如 Cockpit Snapshot 或搜索索引。
Projection 可缓存、可重建，不能接受绕过 owner 的业务写。

### Hand

实际执行工作的 Agent runtime。Claude Code、Codex 和其他外部 Agent 是平级、可替换的 Hand kind。

### Hands Plane

代码位于 `hands/` 的 Agent 接入目录。`hands/adapters/agents.json` 只记录 Agent 种类的身份
（`oc.agent-adapters/2`），`hands/adapters/entrypoints.py` 只给出领取任务所用的 Tool 引用。OC 不管理 Agent 的会话或运行时；Project Task、依赖 DAG、租约与完成状态
属于 Work。

### Object DB

`OC_STORAGE_ROOT/state/oc.db` 的共享 SQLite 介质。表的业务语义仍分别属于 owner Module；共享文件不
允许模块跨过 API 读取彼此私有表。

### Storage Catalog

逻辑 store id 到物理根、scope、backend、custody、durability 与 recovery 策略的版本化地址簿。它管理
字节位置和恢复边界，不解释业务语义。

### canon

一个设计分区的总述章节。Canon 只描述当前状态；决策原因属于 ADR，尚未实现的设计属于 brief。
