---
doc: design
title: "端到端与真实模型验证"
status: current
summary: "E2E 覆盖 Contexture 网关、Human HTTP、Kanboard Task、Omnigent Task Session、Prefect attempt、Workbench 与真实模型回答。"
canon_ref: verification
last_reconciled: "2026-09-08"
owns: [e2e]
---

# 端到端与真实模型验证

术语索引：[Role](../glossary.md#role)、[authority](../glossary.md#authority)、
[Host](../glossary.md#host)、[Task Context](../glossary.md#task-context)。

Contract 不需要模型；capability/boundary 从部署态公开 wire 验证能力面和权限负例；Golden full 从真实
Provider 验证三条用户旅程并汇总脱敏证据。每次运行使用独立 report directory。

Agent 旅程只依赖 `contexture_discover/open/invoke/invoke_read_only`，按 Role path 渐进打开。工作链路 E2E
覆盖 Kanboard Task/DAG/CAS、Task Session start/attach/release、Omnigent live Session/usage、Prefect attempt
幂等与 HITL resume，以及 ordinary/root execution 的服务端选择、Publication disclosure、list/selected-read、
跨 Task 隔离和真实 Session 取值。
自动旅程先完成 Project Binding、确认 ProjectWorkspace、建立 disabled Runner 并在 live probe 后启用，
再显式启用 Project Policy；验证 attempt 的 Workspace/Runner/Machine/Agent/Host revision 快照和 binding
来源，结束后恢复 Policy、禁用 Runner。基础设施证据通过部署内部的 Prefect 标准 API 读取，不为测试发布
第二个宿主控制端口。
Workbench 在 desktop/mobile 验证直连 Runtime origin，且不经过 Cockpit API。

Founder Communication 的运行旅程还要验证：无人值守 Session 提问时 publish 先于 block/suspend；Legacy 与 Next
从同一 `signal_id` 显示；action ref 回到同一 Workbench；回答后 resume 先于 resolve；Bus、Panel 与日志中没有
prompt/transcript。Operations/Notebook 条件需覆盖持续异常不重复与明确恢复，Idea Top3 只传版本和 ref，旧 Lark
直发保持零调用。

Cockpit Next 的当前 release gate 覆盖桌面 Web 与 390px 可安装移动 Web：28 个 Surface、61 个 Action、54
条稳定路由、核心写入 receipt、键盘/focus return、200% 有效缩放、reduced motion、CJK 长文本、零
critical/serious Axe、普通路由不加载 Cytoscape，以及候选发布/故障注入/原子回退。原生 iOS/Windows
延期，不计作通过；正式域名切换批准是独立的 Founder 人工门。

真实模型测试必须显式 opt-in，记录 token/cost 和脱敏 tool receipt，同时断言回答内容而非只看退出码。
报告区分 infrastructure、tool contract 与 semantic assertion failure；报告是证据，不是业务 authority。

Task 协作与知识提升的发布门禁还必须证明：关联的人工 Session 在激活前保持普通现场，激活后收到同一 Task
Context 合同和带版本回执；不同 Agent/Machine/时刻续做仍通过稳定 ref 读取直接上游 findings；缺少 findings
或验收通过行时服务端拒绝 done；候选正文只在 Task Context，Founder 决策从“今日”直达 Project 队列，Desk
原子落盘或 Project Git manifest/commit receipt 完成后保留完整 provenance。

代码锚点：`oc_app/tests/check_work.py:1`、`oc_app/tests/check_work_context.py:1`、`oc_app/tests/check_task_sessions.py:1`、
`oc_app/tests/check_task_automation.py:1`、`e2e/golden/automation.py:1`、
`tools/verification/agent_interface_gate.py:1`。
