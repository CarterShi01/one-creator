---
id: "0164"
title: "普通 Agent 只在人让它去时领取任务；OC 不提供任何让 Agent 自我唤醒的途径"
status: accepted
date: 2026-11-20
decision: "删除 Agent 自我唤醒这一整条路：唤醒等级只剩 resident（OC 自动驾驶）与 human（其余所有 Agent）；register-agent 不再接受 heartbeat_minutes 与 detail，next-task 不再接受 wake 与 heartbeat_minutes；删除“叫一声”可达性探测（work/ping-agent Tool 与 /v1/work/agents/ping 路由）及其存储字段的读写；接入合同不再包含 wake_levels、heartbeat、capability_tiers、entry_targets 与各 Agent 的 wake 声明，dispatch 段只列出领取任务所用的 Tool 并写明“仅当你的用户让你去领时”。界面不再显示唤醒方式、查看频率、实测响应和“叫一声”。普通 Agent 手动领取（人说一句“去 OC 领任务”）与 OC 自动驾驶的自动领取保持不变。"
why: "接入一个 Agent 的本质是一次 MCP 连接。让 Agent 自己设定时任务、钩子或经厂商消息被叫醒，是“让任务自动到达 Agent”，属于自动化，不属于接入；把它绑在接入指引里，使一次连接变成了一串需要 Agent 自行摸索的步骤，也让“已连接”与“能自动干活”混为一谈。创始人 2026-11-20 裁决：这条路删干净，自动化统一归 OC 自动驾驶。"
deciders: [founder, architect]
tags: [agent, work, lease, wake, setup-contract, automation]
project: "one-creator"
depends_on: ["0155", "0163"]
related_to: ["0161"]
design_refs: ["40-runtime/agent-adapters", "40-runtime/task-automation-runtime", "20-modules/work"]
supersedes: null
superseded_by: null
---

# 0164. 普通 Agent 只在人让它去时领取任务

## 决策

1. **两种情况**：`resident` 是 OC 自动驾驶，在线时自己领取并启动 Agent；`human` 是其余所有 Agent，
   由人告诉它去领。名册上分别显示“自动领取 · OC 自动驾驶”和“由你提醒”。
2. **删除**：
   - 唤醒等级 `events / provider / channel / session / heartbeat`；
   - `register-agent` 的 `heartbeat_minutes`、`detail`，`next-task` 的 `wake`、`heartbeat_minutes`；
   - `work/ping-agent`、`POST /v1/work/agents/ping` 以及探测、延迟、周期相关的视图字段
     （`heartbeat_minutes`、`probe_pending`、`last_wake_latency_seconds`、`wake_detail`、状态 `periodic`）；
   - `hands/adapters/entrypoints.json`（能力档、接入目标、唤醒声明）及其解析；
   - 接入合同的 `capability_tiers`、`entry_targets`、`agents[].wake`、`dispatch.wake_levels / steps / heartbeat / one_tap`；
   - 三处界面中的唤醒方式、查看频率、实测响应、“叫一声”。
3. **保留**：
   - 租约协议与 `work/claim/*` 的其余 Tool：普通 Agent 手动领取、OC 自动驾驶自动领取都靠它；
   - `work.dispatch.*` Message：它是给人的提醒（有任务、无人领取、等你回答、阻塞、完成）；
   - Agent 通知发布器与厂商适配器（`oc_app/modules/notifications`、`integrations/agent_adapters`）：
     自动化的中控席位唤醒仍在使用（ADR 0161），不再作为普通 Agent 的接入能力对外展示；
   - 接入合同中的 `autopilot` 段：工作区“添加机器”读取它，移出需要另一个读取入口，留待处理自动驾驶形态时一并决定。

## 兼容

- 无数据迁移。已存储的在场记录里的旧唤醒等级读作 `human`，旧探测字段不再读写。
- 仍向 `register-agent` / `next-task` 传已删除参数的旧 Agent 会收到参数错误；它们只需按新指引去掉这些参数。
  已安装的 OC 自动驾驶只传 `agent / wake=resident / machine / …`，不受影响。
- 前端合同校验器仍能读取旧服务端的合同，并丢弃其中关于唤醒的全部内容。
- MCP Tool 由 297 个减为 296 个；Runtime 图节点由 441 个减为 440 个；人类 REST 路由由 139 条减为 138 条。

## 验证

- `oc_app/tests/check_work_leases.py`、`check_work_autopilot.py`、`check_work_lease_composition.py`
- `oc_app/tests/test_agent_entry_adapters.py`、`test_agent_setup_entry.py`
- `oc_app/tests/check_routing_surface.py`、`check_single_facade_host.py`、`test_graph_managed.py`、`test_runtime_instruction_reviews.py`
- `frontend/workspace` 单元测试；`frontend/web/ui-contract` 的 `setup`、`agent-adapters`、`smoke`（Agent 部分）
