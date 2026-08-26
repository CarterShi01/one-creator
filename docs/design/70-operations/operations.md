---
doc: design
title: "运维架构"
status: current
summary: "Infra 声明期望状态，Activity 与 health receipt 描述现场，ops 程序执行部署和诊断；声明、观测、操作三者分离。"
canon: operations
last_reconciled: "2026-08-26"
owns: [operations]
acceptance_questions:
  - "Infra 声明、Activity 观测和 Doctor 健康收据分别回答什么？"
  - "生产拓扑和运维程序的声明源在哪里？"
  - "部署、诊断和修复为什么必须分成不同操作？"
  - "健康检查怎样避免请求路径上的重探针和假绿色？"
  - "运维工具可以访问哪些边界，又不能拥有哪些业务规则？"
---

# 运维架构

术语索引：[Domain](../glossary.md#domain)、[Host](../glossary.md#host)、[Hand](../glossary.md#hand)。

运维以“声明的期望—观测的现场—执行的程序”三层组织。Infra Module 解释 Machine、Component、HandSeat、
Expectation、Procedure；Activity Module 解释 AgentNode presence；`ops` 提供部署、观察和维护入口。

## 1. 期望状态

`oc_app/modules/infra/adapters/declaration_data/core` 的 YAML 是机器、组件、席位、期望和程序声明。
Infra Domain 校验引用并派生 typed graph，Architecture 再把其分类进系统图。Compose 是部署实现，不是
组件语义的第二声明。

## 2. 操作面

`ops/deploy` 负责可重复部署，`ops/observe` 负责只读诊断，`ops/migrations` 只放有明确删除条件的一次性
数据/路径变换。修复命令与探针分离：Doctor 默认观察并输出证据，不在检查失败时悄悄改变现场。

## 3. 安全纪律

运维脚本显式解析目标和配置，危险操作先做只读定位；凭据来自环境或受管 secret，不写入仓；业务写
通过 OC App 合同，不能直接改 owner 表。`tools` 属于开发生命周期，生产 Host/Worker 不依赖它。

## 4. 代码锚点

- `oc_app/modules/infra/adapters/declaration_data/core/components.yaml:1`
- `oc_app/modules/infra/domain/graph.py:1`
- `ops/compose/stack.yml:1`
- `ops/deploy/up.sh:1`
- `ops/observe/doctor.py:1`
- `ops/migrations/infra-to-ops-host-paths.sh:1`
