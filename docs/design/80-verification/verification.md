---
doc: design
title: "验证策略"
status: current
summary: "验证从纯规则、模块边界、Contexture 编译和生成物漂移逐级扩展到 Kanboard、Work 租约与真实模型旅程。"
canon: verification
last_reconciled: "2026-11-10"
owns: [architecture-gates]
acceptance_questions:
  - "离线规则、模块契约、编译检查、部署探针与真实模型旅程如何分层？"
  - "哪几道漂移闸保证 capability ledger、Role map 与运行声明一致？"
  - "人工 Task 与 Agent 领取的 automatic Task 两条用户线分别如何验收？"
  - "真实模型测试必须记录哪些 token、cost 与语义证据？"
  - "失败报告怎样区分基础设施、接口合同和回答语义？"
---

# 验证策略

术语索引：[Application](../glossary.md#application)、[Contexture](../glossary.md#contexture)、
[Domain](../glossary.md#domain)、[Hand](../glossary.md#hand)、[Role](../glossary.md#role)。

```text
Domain / Application selftests
  → module layout and dependency gates
    → Runtime + Architecture Contexture compile/inspect
      → Human HTTP and authentication contracts
        → capability ledger + dual MCP role-map drift checks
          → Kanboard / Work lease and dispatch integration tests
            → install / live Hand / real-model E2E
```

`agent_interface_gate` 提供 offline、install、live、hand、release 档位并写脱敏 receipt。每个架构 gate 都要
有红例，证明非法依赖、悬空 source、错误路由或漂移产物会失败。外层绿色不能覆盖内层断点。

关键当前闸包括：194 个 Runtime Tool 与能力账本一致；Architecture source contract 均存在且 Runtime ref
可解析；双 MCP Role 图谱与设计页由同一生成器产生；仓库卫生闸禁止退役的并行执行栈重新进入运行代码。

Agent 领取线由 `oc_app/tests/check_work_leases.py` 与 `check_work_lease_composition.py` 验证：同一 Task 只能有一份
未结束租约、汇报续租并返回人的指令、提问后等待不被回收、缺证据的提交被退回、到期回收后重新派发、连续过期后阻塞。
人工 Task 线由 J03 从 Cockpit 验证。

代码锚点：`tools/verification/agent_interface_gate.py:1`、
`tools/architecture/check_oc_app_architecture.py:1`、`tools/architecture/check_oc_app_contracts.py:1`、
`tools/architecture/generate_mcp_role_map.py:1`。
