# 术语表

OC 专有名词只在这里定义一次；章节负责解释机制和边界。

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
线上业务模块；Hands、Infrastructure 等经业务决策接受的稳定产品抽象也可以是 Role。Hermes、Distribution、
External、Storage、Cockpit、Operations 等技术来源、交付或部署目录不会仅因存在而成为 Role；
进程、任务、连接和数据库行等运行实例也只是 Tool 返回的数据或部署事实。

### Telemetry

Contexture Runtime 对 Role/Skill 进入和 Tool 调用自动记录的旁路使用证据，首版只有 call count、error count
和 last-used time。它不进入 Disclosure，不代表对象健康，也不能反向影响 Agent 路由；当前没有公开的
通用 Telemetry Tool。

### Project Feature

Project 对 `tasks`、`intent` 等可选业务能力的闭集开关。持久化/API 字段名为 `components`，
领域类型称 `ProjectFeatures`；它不是部署单元。

### Deployed Unit

Operations 内部聚合的物理部署记录，地址暂沿用 `deployed-unit://core/...`。`owner_ref` 是待架构稳定后重新校准的
归属提示，不保证解析为 Contexture Role。它不是 Contexture 节点，也不进入 Disclosure。

### Runtime Placement

Project 的当前可写执行目录与稳定 Machine 的关系。`ProjectWorkspace` 由 Project 拥有，移动后必须经
同一 Project、Machine、root fingerprint 的 Project Binding 回执重新确认。Task 不保存 placement。

### Root Task

一件完整工作的最终集成与整体验收 Task，也是其 Kanboard 原生依赖 DAG 中没有下游的唯一汇点。
Root 不是容器、父卡或持久归属字段；它和成员关系都从 `blocks / is blocked by` 依赖边实时推导。

### Task DAG

一个 Root Task 及其全部传递上游依赖组成的闭合工作图。节点都是普通 Kanboard Task，边只有原生业务
依赖；OC 不另存成员数组、事项对象或第二张 DAG。现行完整合同见
[`20-modules/work.md`](20-modules/work.md)。

### Task Context

Memory 拥有的 Task 范围 Markdown 执行记录，以
`memory://project/<project>/tasks/<task>/context` 寻址。Work 按 Kanboard DAG 管理 `spec/brief/inherited`
并控制生命周期；Task Context 自身不拥有状态、DAG 或 Session。其 trust 为 working/archived，不自动等于
可供未来任务默认相信的长期知识。

### Project Document Policy

Project 对 product、design、adr、research、runbook、reference 六文种的 revisioned 路由声明。每个文种
可以关闭，或单写到中央私有 Desk / 已确认 ProjectWorkspace 的原生 Git；不允许双写镜像。

### Automation Runner

中心 Automation Worker 可调度的一项 `Machine + Hand → registered Agent` 资源。Runner 是准入、状态与
并发记录，不是独立进程，也不领取不在该 Machine 的 Project。现场 Host/Harness/Session 仍以 Runtime
Provider 为权威。

### Substrate

被至少两个产品域消费、没有业务 authority、具有独立合同与生命周期的共享技术底座。当前包括 Machine
catalog、inference router、tool access、connectivity 与 telemetry ingest。Substrate 不是 `common/`；
owner-local `runtime.yaml` 不编译为 Contexture Role。

### Managed Unit

Distribution 安装到机器并用 owned-file ledger 管理生命周期的 OC Client 交付单元。
它不是业务 Capability，也不是 Deployed Unit。历史安装账本中的 `component` 字段和 `components/` 路径只
作为磁盘兼容格式保留。

### owner Module

独占解释一类业务事实的模块，目录为 `oc_app/modules/<name>`。它通过自己的 Module API 对外，内部按
Application、Domain、Adapter 分层。一个事实可以有多个投影，但只能有一个 owner。

### Module API

owner Module 在 `api/` 暴露的进程内业务合同：稳定的 Command、Query、DTO 和公开错误。它不是 HTTP，
也不暴露 Application、Domain、Repository 或 Provider 实现类型。

### Application

模块内组织用例的层，负责授权、事务边界、幂等、跨对象定序、补偿和 outbound Port；调用 Domain
执行纯业务规则。

### Domain

模块内不依赖框架或 I/O 的业务层，包含实体、值对象、状态机、不变量和政策。

### Adapter

把入站协议翻译到 Module API，或把 Application Port 接到 Object DB、文件、Git、Kanboard、Prefect、
Hermes 等具体技术的边缘实现。Adapter 翻译形状，不决定业务政策。

### Host

拥有一个进程的启动、监听、生命周期、传输安全、认证、health 和协议 mount 的运行容器。Host 不拥有
业务事实；对象图由 Bootstrap 装配。

### principal

Host 验证 credential 后绑定到单次请求的身份主体，包含 subject、scope 和 claims。认证形成 principal，
owner Module 再根据它和业务对象执行授权。

### authority

对一类事实有最终解释权的系统或 owner。OC 自有数据库/文件、Kanboard、Prefect、Notebook 或 Hermes
都可分别成为 authority；cache、projection、observation 和 recovery evidence 不是第二 authority。

### projection

从 authority 即时或定期派生的接收者视图，例如 Cockpit Snapshot 或搜索索引。
Projection 可缓存、可重建，不能接受绕过 owner 的业务写。

### Hand

实际执行工作的 Agent runtime。Claude Code、Codex 和 Hermes 是平级、可替换的 Hand kind。

### Hands Plane

OC 的一级产品责任域，代码位于 `hands/`。它管理 Host、Harness、Session live control 与 Task Session
binding；OC App 中的 `HandsRole` 只是面向人和 Agent 的稳定 facade。Project Task、依赖 DAG 与完成状态
属于 Kanboard Work，不属于 Hands。

### Runtime Provider

拥有 Agent Session、Host/Harness readiness、terminal、transcript、文件、usage 与 live status 的外部
authority。当前实现为固定源码版本的 Omnigent。OC 只通过公开 API 读取现场事实或执行授权管理动作，
不挂 Provider DB/artifact，也不复制正文。

### Object DB

`OC_STORAGE_ROOT/state/oc.db` 的共享 SQLite 介质。表的业务语义仍分别属于 owner Module；共享文件不
允许模块跨过 API 读取彼此私有表。

### Storage Catalog

逻辑 store id 到物理根、scope、backend、custody、durability 与 recovery 策略的版本化地址簿。它管理
字节位置和恢复边界，不解释业务语义。

### canon

一个设计分区的总述章节。Canon 只描述当前状态；决策原因属于 ADR，尚未实现的设计属于 brief。
