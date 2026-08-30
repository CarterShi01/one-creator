---
doc: design
title: "端到端与真实模型验证"
status: current
summary: "E2E 覆盖 Contexture 网关、Human HTTP、Kanboard Task、Omnigent Task Session、Prefect attempt、Workbench 与真实模型回答。"
canon_ref: verification
last_reconciled: "2026-08-30"
owns: [e2e]
---

# 端到端与真实模型验证

offline 不需要网络或模型；install 验证目标树和 MCP registration；live 启动真实 Host；hand 从真实宿主调用
Contexture 网关；release 汇总发布证据。每档使用独立 report directory。

Agent 旅程只依赖 `contexture_discover/open/invoke/invoke_read_only`，按 Role path 渐进打开。工作链路 E2E
覆盖 Kanboard Task/DAG/CAS、Task Session start/attach/release、Omnigent live Session/usage、Prefect attempt
幂等与 HITL resume。Workbench 在 desktop/mobile 验证直连 Runtime origin，且不经过 Cockpit API。

真实模型测试必须显式 opt-in，记录 token/cost 和脱敏 tool receipt，同时断言回答内容而非只看退出码。
报告区分 infrastructure、tool contract 与 semantic assertion failure；报告是证据，不是业务 authority。

代码锚点：`oc_app/tests/check_work_domain.py:1`、`oc_app/tests/check_task_sessions.py:1`、
`oc_app/tests/check_task_automation.py:1`、`e2e/journeys/live-real-e2e.sh:1`、
`tools/verification/agent_interface_gate.py:1`。
