---
id: "0140"
title: "Team 外部 MCP 由原生 Role、固定合同和单一 AgentGatewayChannel 承载"
status: accepted
date: 2026-09-20
decision: "Hand 只连接 OC Contexture MCP；Team 原生 Role 用 typed Tool 披露能力，并以非 Domain、非 Resource 的 McpBinding 声明其外部 MCP 实现。OC 的 AgentGatewayChannel 集中持有每个 binding 的 session、重连、合同校验与状态；agentgateway 负责路由、双向认证、精确工具授权、代理和 telemetry。进程内 Application Service 直接调用，不经过 Channel 或 agentgateway。"
why: "外部 MCP 会持续增加；让每个 Hand 直接维护全部 endpoint、token 和工具目录会形成 Hand×MCP 集成面，并绕开 Team 的职责索引。另一方面，内部 goal/project/team/memory API 没有远端连接生命周期，把它们叫 Channel 会混淆业务对象图和通信通道。固定合同与统一连接管理能在保持静态 Contexture 图的同时隔离单个外部故障和 schema drift。"
design_refs: [application, modules, interfaces, runtime, operations]
deciders: [founder, architect]
tags: [team, mcp, agentgateway, channel, contexture, external-tools]
depends_on: ["0118"]
related_to: ["0044", "0047", "0060"]
supersedes: ["0060"]
superseded_by: null
---

# 0140. Team 外部 MCP 由原生 Role、固定合同和单一 AgentGatewayChannel 承载

## 决策

```text
Hand → OC App MCP → Team Role → typed Tool
     → AgentGatewayChannel → agentgateway → leaf MCP
```

- `ApplicationServices` 是 MCP 与 Human HTTP 共用的同进程对象图，不继承 `Channels`。
- `OcApplicationRuntime(Channels)` 是 Contexture 唯一生命周期 handle；当前只打开
  `AgentGatewayChannel`。
- `McpBinding` 保存 binding/target/route、合同 digest、Role ref 与 exposure，不是 Contexture Node、
  OC Domain、Team Resource 或 Machine。
- 原生外部工具由真实 `initialize/tools/list` snapshot 生成；Contexture 的
  `ExplicitSchemaBinding` 用同一份 JSON Schema 披露并校验调用。
- 每个 binding 使用稳定的 `/bindings/<id>` 单 target 路由，避免 target 前缀改变原生工具名；网关规则
  精确列出合同内工具。
- OC→agentgateway 使用独立 Bearer；叶子凭据只在 agentgateway substrate 配置中引用。
- GitHub 使用按 digest 固定的官方 HTTP leaf；15 个 wire tools 支撑 20 个稳定 OC curated tools，PAT 由
  agentgateway 作为该 target 的 backend Bearer 注入。
- 单个 leaf 不可达或合同漂移不会阻止 OC core 启动；对应 Tool 保持静态可发现，但调用 fail closed。
- System/Connections 的 External Tools 只读视图投影声明与内存运行状态，不新增长期状态表。

## Channel 使用边界

同进程 API/Repository 直接调用。集中托管的外部 MCP 走上述唯一 Channel。必须咬住 Hand 本机
checkout/IDE/session 的 MCP 由 Hand 管理。非 MCP 后台只有在存在共享连接池、长连接、刷新或重连生命周期
时才建立专用 `XxxChannel`；普通短 HTTP 使用 typed adapter/client。

## 业务与基础设施正交

`windows-vps-operation` 是 Team 能力，`machine://windows-vps` 是机器身份，a-browser/a-win/a-cu 是外部
MCP 实现，三者不形成归属替代。三个 MCP 统一位于该 Profile 的 browser/windows-ui/computer-use 子 Role；
本轮完整开放合同工具，不建立普通/特权目录。

`HumanAgentCoIntent` 是独立业务 Role。其生产工具只能从带 Bearer 的真实 Cointent 合同生成；当前合同由
Beijing 部署的生产端点认证采集，四个 Contexture 原生入口通过 `native-all` binding 只挂在该 Role 下。
