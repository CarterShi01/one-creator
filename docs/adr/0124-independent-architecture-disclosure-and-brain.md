---
id: "0124"
title: "以独立只披露 Application 恢复 Architecture/Brain 决策面"
status: accepted
date: 2026-08-29
decision: "Architecture/Brain 以 OC App 内独立声明、独立 source contract、独立 unbound Index 和独立 MCP 服务恢复。它按产品责任组织，Provider 只在责任分支深层披露；只有 discover/open 与人选 Prompt，不拥有 Channels、Resource、ExecutionAPI 或 Runtime MCP。"
why: "ADR 0123 正确暂停了由 external/ops 等目录派生的全景树，但 Agent 仍需要读取系统结构并参与架构决策。Contexture 0.9 已能从底层构造一条无 Binding 的渐进披露通路，因此无需恢复超级 Architecture Role、搜索 Tool 或共享 Runtime Index。"
design_refs: [application, modules, mcp, security, runtime, authorities, hand-installation, verification]
deciders: [founder, architect]
tags: [architecture, brain, contexture, disclosure, isolation, provider-boundary]
project: "one-creator"
supersedes: ["0123"]
superseded_by: null
depends_on: ["0122", "0123"]
related_to: ["0119", "0120"]
---

# 0124. 以独立只披露 Application 恢复 Architecture/Brain 决策面

> **演化说明（ADR 0125）**：本文的双 Application、双数据、unbound Index、独立凭证和渐进披露机制继续
> 有效；其中 Hand/Session 与 Resident Hermes 的责任内容已由 ADR 0125 细化，当前披露树以 Hands Plane
> 和独立 Resident Hermes ownership 为准。

> **一句话（Y-statement）**：在产品责任与物理执行边界已经稳定、Contexture 又能从构造期去除执行
> 能力后，我们决定用**独立数据、独立 unbound Index、独立 MCP 与独立凭证**恢复 Architecture/Brain，
> 以让 Agent 渐进读取并参与架构判断，同时接受维护显式 source contract 和 release 差异门的成本。

## 1. 数据模型

Architecture 的唯一根为 `one-creator-system`，第一层只展示稳定责任：产品方向、Hand 管理、工作生命周期、
知识上下文和部署边界。Brain 是根下的决策 Skill。`external`、`operations`、`distribution`、`storage`、
`runner`、`cockpit`、`hermes` 不得成为顶层 Role。

- Hand Management 的人/Agent 抽象属于 OC Account + Team + Hands facade；Host/Harness/Session 的具体管理
  属于 Hands Plane。Resident Hermes 是独立常驻产品责任，其 Provider 事实只在该责任深层披露。
- Work Execution 属于 OC WorkPlan + Execution；Kanboard 拥有 Card/DAG，Prefect 拥有 durable flow。
- Hands Control 拥有 placement、binding、control receipt 与 reconcile；Omnigent 拥有 Provider 物理 Session
  现场。WorkExecution 只拥有业务 ordering、HITL、结果与验收。
- Notebook/Memory 属于知识合同；SilverBullet 只是外部内容 authority/implementation。
- Operations 维护显式 Deployed Unit 投影，但部署单元、进程和目录都不产生产品 Role。

这些分支可以通过稳定 ref 关联，但不会被合成一个宽泛 Runtime，也不为视觉对称创建平级目录。

## 2. 来源与差异门

每个节点必须在 `oc_app.architecture.sources` 指向 owner、分类和明确来源。重叠的 Runtime 能力只用已发布
的 `oc.mcp-client-manifest/2` 校验 ref 存在；Architecture 编译器不得 import Runtime compiled Application
或 Index。来源文件消失、Runtime ref 漂移、节点没有 source、出现禁用顶层 Role，均阻止 Architecture
release，但不阻止现有 Runtime service。

## 3. 渐进与 Provider 披露

`discover` 只显示 `one-creator-system`；打开根才看到责任分支；打开具体责任后才看到 Omnigent、Prefect、
Kanboard、Hermes 或 SilverBullet。Provider 节点使用既有 Tool 类型表达结构事实，但 unbound Index 不为其
生成 `input_schema`、`read_only` execution facet 或 Binding。

## 4. Brain 合同

`brain` Prompt 只打开 Architecture Index 中的 Brain Skill。输出必须分为 facts、inferences、options、
trade-offs、risks、verification、decision-needed，并给出使用的 architecture refs。它不报告 live health，
不调用 Tool，不写 ADR，不 commit/push/deploy，也不隐式把建议交给 Hands Control 或 Runtime 执行面。

## 5. 进程、身份与启用

Architecture 是独立 `:8933` 进程和 `/architecture/mcp` 外部路由，只有 discover/open 与 Prompt；Runtime
继续在 `:8932 /mcp` 提供四个 gateway、Resource 与业务执行。Architecture credential 使用
`credential_kind=architecture`、`scope=oc:architecture`，不得进入 Runtime；Hand credential 也不得进入
Architecture。严格 Brain profile 只安装 `oc-architecture`，不安装 `oc-app`。

Contexture 自身只能限制这条 MCP 的 OC 执行能力；宿主 shell/filesystem 权限仍由目标 Agent sandbox/profile
负责。本 ADR 在实现、认证、Distribution 和故障隔离 Gate 全绿后取代 ADR 0123 的暂停状态。
