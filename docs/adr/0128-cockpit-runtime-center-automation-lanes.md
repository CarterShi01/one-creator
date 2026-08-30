---
id: "0128"
title: "Cockpit 运行中心采用中心 Worker、Automation Lane 与统一 Task Session"
status: superseded
date: 2026-08-31
deciders: [founder]
tags: [cockpit, automation, omnigent, prefect, session]
decision: "保留唯一中心 Automation Worker；以 Project Automation Policy 控制准入，以 Automation Lane 表达 Agent 与逻辑 placement 的稳定组合；manual 与 automatic Task 共用 Omnigent Session，并只在 OC 保存有来源的引用 binding。"
superseded_by: "0129"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0129](0129-project-workspace-hand-runner-routing.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# ADR 0128 · 运行中心、Lane 与统一 Task Session

> 2026-08-31：Automation Lane 与 Task 选择 Lane 的部分已由
> [ADR 0129](0129-project-workspace-hand-runner-routing.md) 取代。统一 Task Session、中心 Worker、
> Workbench 直连和 authority 边界仍然有效。

## 背景

ADR 0126 已把业务 Task、Agent 现场与耐久尝试分别收敛到 Kanboard、Omnigent 和 Prefect。接下来需要让
Cockpit 能回答三类日常问题：哪些 Project 会被自动消费、资源是否可用、某个 Task 的实际工作现场在哪里。
旧 Activity observed twin 与旧 Runner/claim 协议已经退役，不能为了页面展示重新引入。

## 决策

1. `oc-work-automation` 是唯一长期驻留的 Task 消费者。Project、Agent、Host 都不各自启动 consumer。
2. `ProjectAutomationPolicy` 是自动化准入 authority；disabled Project 不进入扫描集合。
3. `AutomationLane` 是 registered Omnigent Agent 与逻辑 placement selector 的稳定组合。绝对 workspace
   继续只存在于部署侧 placement registry。
4. Lane 的持久状态只有 `enabled|draining|disabled`；`unavailable` 是由 Omnigent/placement 实时计算的状态。
   drain/disable 不取消已有 Attempt。
5. manual 与 automatic Task 使用相同 Omnigent Session 类型。`TaskSessionBinding.origin` 明确记录来源，
   但 OC 不复制 transcript、terminal、files、usage 或 Session 生命周期。
6. manual create 默认只创建空 Session 并打开，不发送首条消息；“用 Task 内容开始”必须是用户显式选择。
7. release 只关闭 Task↔Session active binding，不 archive、delete 或 interrupt Session。
8. Cockpit「运行中心」是多个 authority 的有界、可部分失败联合读模型；「工作台」仍由浏览器直接连接
   Omnigent，Panel 不代理 chat/terminal/file 流量。

## 权限矩阵

| 操作 | Founder/operations | Project member | Automation workload |
|---|---:|---:|---:|
| 查看已授权 Project、Lane、Task execution | 是 | 是，仅授权 Project | 是，仅执行范围 |
| 修改 Lane/Project policy | 是 | 否 | 否 |
| 新建 manual Session | 是 | 同 Project 且有 Omnigent delegation 后 | 否 |
| 关联已有 Session | 是，但仍验证 Session 可见性 | 同 Project且为 Session owner/delegate | 否 |
| 创建 automatic Session | 否（通过 worker） | 否 | 是 |
| release manual binding | 是 | binding creator/授权 Project member | 否 |
| release active automatic binding | 否，需先走控制状态机 | 否 | Attempt 终态后才允许 |

未知 Session 与无权 Session 必须同貌返回；founder global inventory 是显式权限，不是普通用户查询的 fallback。

## 状态与并发

Project policy、Lane 和后续 automation control mode 使用 revision CAS。dispatcher 只有在 Project enabled、
Lane enabled、Lane/Project/global concurrency 均有容量，且同一 Task revision 没有既有 Attempt 时才派发。
任何未知均 fail closed，不自动改选另一 Lane。

automatic control 的后续状态机为：

```text
automation_control → takeover_requested → human_control
human_control → return_requested → automation_control
```

进入人工控制前必须先确认 Prefect suspend；打开 Workbench 和 native HITL 回复本身不等于接管。

## 结果

- Cockpit 新增独立「运行中心」，而现有「工作台」继续负责具体 Session 操作。
- `OC_AUTOMATION_PROJECTS` 只作为一次性迁移输入，dispatcher 最终只读 policy repository。
- Activity、per-Project Runner、per-Agent consumer、runtime relay 和 Session 副本都不进入新实现。
- 实施与验收细节由
  [`cockpit-runtime-center-implementation-plan.md`](../briefs/cockpit-runtime-center-implementation-plan.md)
  约束。
