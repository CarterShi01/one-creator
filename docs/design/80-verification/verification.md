---
doc: design
title: "验证策略"
status: current
summary: "验证从纯规则、模块边界、Contexture 编译和生成物漂移逐级扩展到 Kanboard、Omnigent、Prefect 与真实模型旅程。"
canon: verification
last_reconciled: "2026-08-30"
owns: [architecture-gates]
---

# 验证策略

```text
Domain / Application selftests
  → module layout and dependency gates
    → Runtime + Architecture Contexture compile/inspect
      → Human HTTP and authentication contracts
        → capability ledger + dual MCP role-map drift checks
          → Kanboard / Task Session / Automation integration tests
            → install / live Hand / real-model E2E
```

`agent_interface_gate` 提供 offline、install、live、hand、release 档位并写脱敏 receipt。每个架构 gate 都要
有红例，证明非法依赖、悬空 source、错误路由或漂移产物会失败。外层绿色不能覆盖内层断点。

关键当前闸包括：199 个 Runtime Tool 与能力账本一致；Architecture source contract 均存在且 Runtime ref
可解析；双 MCP Role 图谱与设计页由同一生成器产生；已删除的 WorkItem/Execution/Runner 路径不能重新进入
Runtime 或 current design。

代码锚点：`tools/verification/agent_interface_gate.py:1`、
`tools/architecture/check_oc_app_architecture.py:1`、`tools/architecture/check_oc_app_contracts.py:1`、
`tools/architecture/generate_mcp_role_map.py:1`。
