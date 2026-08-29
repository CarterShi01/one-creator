---
doc: design
title: "OC App 应用架构"
status: current
summary: "OC App 以 Contexture 为能力框架，以分层 owner Module 为业务内核，由一个惰性组合根编译出共享对象图和多个协议投影。"
canon: application
last_reconciled: "2026-08-29"
acceptance_questions:
  - "Contexture 在 OC App 中提供哪些机制，又明确不负责什么？"
  - "Capability、Module API、Application、Domain 与 Adapter 的依赖方向是什么？"
  - "一个请求怎样取得身份并进入共享 ApplicationServices 对象图？"
  - "为什么应用只编译一次，同时仍能提供三种入站协议？"
  - "新增业务能力时应该按什么结构放置并接受哪些边界约束？"
---

# OC App 应用架构

术语索引：[Role](../glossary.md#role)、[Telemetry](../glossary.md#telemetry)、[Application](../glossary.md#application)、[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[principal](../glossary.md#principal)、[Runner](../glossary.md#runner)、[WorkItem](../glossary.md#workitem)、[Object DB](../glossary.md#object-db)。

OC App 把两种结构叠在一起：Contexture 的能力树回答“Agent 能发现和调用什么”，业务模块回答
“调用后应该发生什么”。两者在 Module API 处相接。术语见
[Contexture](../glossary.md#contexture)、[Capability](../glossary.md#capability)、
[Module API](../glossary.md#module-api) 和 [owner Module](../glossary.md#owner-module)。

## 1. 分层与依赖方向

```text
Capability / HTTP / Machine API        入站翻译、schema、协议错误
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
          outbound Port ◄── Adapter     Object DB、文件、Git、Kanboard、Hermes…
```

外层可以依赖内层公开合同，内层不反向依赖协议或具体 I/O。一个模块访问另一个模块时，依赖目标的
API Protocol，而不是导入目标的 Application、Domain 或 Adapter。

## 2. Contexture 是应用框架

`oc_app.bootstrap.application.app` 是唯一惰性 `Contexture` 应用声明。它登记根 Role、共享
`ApplicationServices` Channels、Prompt 和 Resource。导入该对象不会打开数据库或网络连接；
`compile_application` 在 Host 构建时解析能力树、校验声明并建立运行索引。

Contexture 负责能力模型、对象生命周期、依赖注入、请求身份上下文、渐进披露和 MCP 网关。它不持有
OC 数据库，不定义 WorkItem 状态机，不替模块做资源授权，也不运行 Agent planner。框架源码与设计可从
[`Contexture 项目`](https://github.com/CarterShi01/Contexture) 继续阅读；本仓以
`pyproject.toml:19` 的 sibling path 锁定开发依赖。

Role 的边界不限于线上业务模块。它严格表示 Agent 需要识别、进入和选择的稳定责任，因此
`hermes`、`distribution`、`external` 与 `infra` 和 Goal/Project/WorkItem 使用同一套 Role/Skill/Tool
表达。Application 只是技术组合根，不进入语义图；cron job、容器副本、连接和 Session 等实例继续作为
Tool 返回的数据，不能按实例扩大 Role 树。

## 3. 应用对象图

`ApplicationServices` 一次构造全部 Module Application、Repository Adapter 和跨模块 Port。
Repository 保持惰性，Contexture 的 `check/list/inspect` 不需要生产存储。每个请求通过
`caller_from_current_principal` 读取调用期身份；测试构造参数只为不启动 Host 的隔离测试服务。

业务 Role 与 Hermes/Infra/Distribution/External 等系统 Role 共享唯一的渐进 Disclosure。普通 `open`
仍只进入一层责任分支；不知道责任 ref 时用 `architecture/search` 搜索，确定候选后用
`architecture/inspect` 查看 `parent/members/uses/dependents`。现场健康、版本、连接、队列和实例状态由
具体 Role 的 read-only Tool 返回。Contexture Runtime
自动记录最小 Node 使用统计，但 Telemetry 不进入 Disclosure。Architecture Tool 在调用期读取
`current_graph()`，查询的就是正在服务自己的 Index，不存在第二份 system-model 生成物或漂移门。
Operations 只是 OC 对象图中的系统责任 Role，不是另一套应用、MCP 或披露模型。

## 4. 新能力的落点

新增一类业务事实时建立 `oc_app/modules/<name>/{api,application,domain,adapters}`，再建立同名
`oc_app/capabilities/<name>` 声明 Agent 入口。需要人面或 Runner 合同才在相应 adapter 增路由。
如果只是跨模块查询，不新建聚合模块；在发起方 Application 注入目标 Module API。

代码锚点：

- `oc_app/bootstrap/application.py:46`：Contexture 根应用。
- `oc_app/bootstrap/services.py:55`：共享对象图。
- `oc_app/bootstrap/service.py:17`：一次编译与三面挂载。
- `oc_app/modules/workitem/api/facade.py:8`：公开 API 示例。
- `oc_app/modules/workitem/domain/entities.py:1`：纯业务层示例。
