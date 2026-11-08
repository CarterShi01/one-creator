---
doc: design
title: "OC App 应用架构"
status: current
summary: "OC Runtime 与 Architecture 使用两套独立 Contexture Application：前者绑定业务执行，后者只渐进披露静态架构事实。"
canon: application
last_reconciled: "2026-08-30"
acceptance_questions:
  - "Contexture 在 OC App 中提供哪些机制，又明确不负责什么？"
  - "Capability、Module API、Application、Domain 与 Adapter 的依赖方向是什么？"
  - "一个请求怎样取得身份并进入共享 ApplicationServices 对象图？"
  - "为什么应用只编译一次，同时仍能提供三种入站协议？"
  - "新增业务能力时应该按什么结构放置并接受哪些边界约束？"
---

# OC App 应用架构

术语索引：[Role](../glossary.md#role)、[Telemetry](../glossary.md#telemetry)、[Application](../glossary.md#application)、[DisclosureAPI](../glossary.md#disclosureapi)、[ExecutionAPI](../glossary.md#executionapi)、[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[principal](../glossary.md#principal)、[Object DB](../glossary.md#object-db)。

OC App 把两种结构叠在一起：Contexture 的能力树回答“Agent 能发现和调用什么”，业务模块回答
“调用后应该发生什么”。两者在 Module API 处相接。术语见
[Contexture](../glossary.md#contexture)、[Capability](../glossary.md#capability)、
[Module API](../glossary.md#module-api) 和 [owner Module](../glossary.md#owner-module)。

## 1. 分层与依赖方向

```text
Capability / Human HTTP                入站翻译、schema、协议错误
                 │
                 ▼
             Module API                稳定 Command / Query / DTO 合同
                 │
                 ▼
             Application               授权、用例、事务、幂等、跨对象协调
                 │
                 ▼
               Domain                  实体、值对象、状态机、不变量、政策
                 │
                 ▼
          outbound Port ◄── Adapter     Object DB、文件、Git、Kanboard、外部 authority…
```

外层可以依赖内层公开合同，内层不反向依赖协议或具体 I/O。一个模块访问另一个模块时，依赖目标的
API Protocol，而不是导入目标的 Application、Domain 或 Adapter。

## 2. Contexture 是应用框架

`oc_app.bootstrap.application.app` 是 Runtime 的惰性 `Contexture` 应用声明。它登记根 Role、共享
`ApplicationServices` Channels、Prompt 和 Resource。导入该对象不会打开数据库或网络连接；
`compile_application` 在 Host 构建时解析能力树、校验声明并建立运行索引。

`oc_app.architecture.application.app` 是另一套独立声明。它由独立 source contract 构造自己的数据和
unbound Index，只组合 `DisclosureAPI`，不读取或复制 Runtime Index，也没有 Channels、Resource、Binding
或 `ExecutionAPI`。两面共享 Contexture 语言，不共享声明对象、Index、进程或 MCP session。

Contexture 负责能力模型、对象生命周期、依赖注入、请求身份上下文、渐进披露和 MCP 网关。它不持有
OC 数据库，不定义业务状态机，不替模块做资源授权，也不运行 Agent planner。框架源码与设计可从
[`Contexture 项目`](https://github.com/CarterShi01/Contexture) 继续阅读；本仓以
`pyproject.toml:19` 的 sibling path 锁定开发依赖。

Role 只表达 Agent 需要识别、进入和选择的稳定产品责任。源码来源、第三方归档、部署目录和运行位置不因
存在顶层目录就自动成为 Role；Provider、Storage、Distribution、Cockpit 与 Operations
均由各自的 provider、adapter 或运维结构表达。cron job、容器副本、连接和 Session 等实例也不进入 Role 树。

## 3. 应用对象图

`ApplicationServices` 一次构造全部 Module Application、Repository Adapter 和跨模块 Port。
Repository 保持惰性，Contexture 的 `check/list/inspect` 不需要生产存储。每个请求通过
`caller_from_current_principal` 读取调用期身份；测试构造参数只为不启动 Host 的隔离测试服务。

组合根只挂载当前稳定的产品责任；Infra 暂只披露 Machine 声明与 assurance。现场健康、版本、连接、队列
和实例状态留在专业诊断接口或对应 provider，不为获得全景而复制进 Capability 树。

Runtime 应用继续不编译 Architecture Role，也不发布 search/inspect Tool。Architecture MCP 有两个并列根：
`one-creator-system` 解释产品责任、[authority](../glossary.md#authority) seam 与 Provider 边界，`one-creator-business` 投影 OC App
当前真实业务域。两者都是独立手写的 unbound read model；后者即使引用 Runtime capability，也没有 Binding，
不能调用业务。完整树和逐 Role 功能表由同一生成器同时供给
[MCP Role 全局图谱](../30-interfaces/mcp-role-map.md)与 Cockpit「系统与设置 → 图谱」。Operations 仍可作为
HTTP/诊断使用的内部部署投影，但不是产品 Role，也不向 Architecture 注入 live 状态。

本地候选 graph shadow 接缝在 Architecture 编译边界显式捕获同一 Node Catalog 的 source metadata，
按审阅后的稳定 node ID 放入 `one-creator:node-catalog` 扩展。扩展内部保留原始
`one-creator/source` namespace 与完整 source/owner/classification/key，不将 slash namespace
直接改写为新的业务合同；额外 Host 扩展保留，但不能覆盖该捕获项。lowering 与编译结果均校验这些
惰性事实，没有授权含义。static 默认路径不捕获、不依赖 managed API，也不改变现有 Catalog 字节。
这只证明候选 shadow 的 metadata 保真，不代表 accepted graph 已 seed、发布或完成所有消费者迁移。

Architecture 的 24 个 authored program 另有显式 source-SHA 审阅记录。
`graph_review_instructions=True` 只允许在明确的 shadow contracts/seed manifest 下启用：
同图四个导航 span 绑定为稳定 NodeRef；Business Domain 文案里的 Runtime capability 地址保留为
跨面证据 Text，不能伪造跨图调用。其它只读边界与 Brain 推理纪律保留原文。
源码或 inventory 变化要求重新审阅，静态默认不自动接受；并行 review authority 显式拒绝。
source review 不是 seed/write approval、生产接受或 Runtime 的 141 个 program 已完成审阅的证据。

## 4. 新能力的落点

新增一类业务事实时建立 `oc_app/modules/<name>/{api,application,domain,adapters}`，再建立同名
`oc_app/capabilities/<name>` 声明 Agent 入口。需要人面时才在 Human HTTP adapter 增路由。
如果只是跨模块查询，不新建聚合模块；在发起方 Application 注入目标 Module API。

代码锚点：

- `oc_app/bootstrap/application.py:46`：Contexture 根应用。
- `oc_app/architecture/application.py:1`：独立只披露应用。
- `oc_app/bootstrap/services.py:55`：共享对象图。
- `oc_app/bootstrap/service.py:17`：一次编译与三面挂载。
- `oc_app/modules/work/api/facade.py:1`：公开 API 示例。
- `oc_app/modules/work/domain/graph.py:1`：纯业务规则示例。
