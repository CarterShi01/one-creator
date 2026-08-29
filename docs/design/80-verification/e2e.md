---
doc: design
title: "端到端与真实模型验证"
status: current
summary: "E2E 同时覆盖统一 Host、Bearer 身份、Contexture 四网关、安装后的真实 Hand、Runner 机器轴和真实模型回答内容，并保存可审计报告。"
canon_ref: verification
last_reconciled: "2026-08-29"
owns: [e2e]
---

# 端到端与真实模型验证

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[Host](../glossary.md#host)、[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)、[Runner](../glossary.md#runner)。

## 1. 收据档位

`agent_interface_gate` 将验证拆成 offline、install、live、hand、release。offline 不需要网络或模型；
install 验证目标树与 MCP registration；live 启动真实 Host；hand 从真实宿主调用 Contexture 网关；
release 汇总发布所需证据。每档写独立 report directory。

## 2. Contexture Agent 旅程

E2E 不再假设每项业务能力是常驻 MCP tool。真实 Hand 只能看见
`contexture_discover/open/invoke/invoke_read_only` 四个网关，再按 Role path 逐层打开并调用。Bearer token
来自 `OC_APP_TOKEN` / E2E 专用环境变量，测试不得把 credential 写入报告。

## 3. Runner 轴

Runner journey 覆盖 heartbeat、claims、context、block、complete，校验机器 identity、project scope、
幂等重放、Card 状态和 run receipt。它同时检查 Prefect/Driver/workspace 链路，不能用 mock MCP 结果
代替机器协议。

Omnigent lane 还覆盖 Runtime create/get/interrupt/archive scope、intent send fence、binding CAS、Runner
直连 snapshot/SSE/items、多轮 HITL restart，以及 Activity linked/unlinked truth partition。Workbench E2E
在 desktop/mobile 断言 iframe 直接命中 Runtime origin、保留顶层登录出口且不调用 Cockpit API。

## 4. 真实模型成本测试

`live-real-e2e.sh` 在显式 opt-in 下调用真实模型，记录所有 LLM/tool 调用和 token 成本，并验证回答内容
而不只是进程退出码。J1 等 journey 断言模型确实通过 Contexture 网关读取正确能力、理解边界并产出
所需语义。默认验证档不产生模型费用。

## 5. 报告纪律

报告保存输入模式、revision、时间、命令、状态和脱敏收据；模型测试区分 infrastructure failure、tool
contract failure 与 semantic assertion failure。报告目录是证据，不是业务 authority，也不提交临时
credential。

代码锚点：`e2e/journeys/live-real-e2e.sh:1`、`e2e/journeys/j1-do-real-llm.sh:1`、
`e2e/lib/llm.sh:1`、`e2e/runner/r0-idempotent-producer.sh:1`、
`tools/verification/agent_interface_gate.py:1`。
