---
id: "0147"
title: "Automation Runner 可按 Team Profile 区分同 Hand 的执行通道"
status: superseded
date: 2026-10-30
decision: "Automation Runner 增加可选 profile 绑定；automatic Task 仍只冻结 Team Profile 与 Hand，不保存 Runner 或 Agent。派发时先按 ProjectWorkspace + Hand 找到候选，再优先选择与 Task Profile 精确绑定的 Runner；只有不存在精确绑定时才使用存量无 profile 的通用 Runner。同一 Machine + Hand + Profile 最多一个 enabled Runner，无 profile 的通用槽也最多一个。"
why: "一台机器可同时拥有后台 Copilot/Claude 与日常 VS Code 工作区 Copilot/Claude；两组通道分别共享同一个 Hand，却需要不同 Omnigent Agent。原 Machine + Hand 唯一约束无法表达四条通路，切换 Project default 或禁用既有 Runner 会破坏已验收通道，而把 Runner/Agent 写进 Task 又会泄漏物理放置。Profile 已是用户选择的业务执行身份，因此它是最窄且可理解的区分维度。"
design_refs: [system, application, capabilities, composition, context, modules, governance, cockpit, e2e]
deciders: [founder, architect]
tags: [automation, runner, profile, omnigent, prefect, routing, vscode]
project: "one-creator"
depends_on: ["0129"]
related_to: ["0119", "0126", "0141"]
superseded_by: "0154"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0154](0154-agents-pull-work-under-a-lease-and-omnigent-exits.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

> 2026-11-10 由 [ADR 0154](0154-agents-pull-work-under-a-lease-and-omnigent-exits.md) 取代：Omnigent 与 Prefect 已删除，自动 Task 由 Agent 经 MCP 持租约领取；OC 不运行自动化。

# 0147. Automation Runner 可按 Team Profile 区分同 Hand 的执行通道

## 决策

```text
automatic Task(Profile + Hand)
            │
ProjectWorkspace(Project → Machine + workspace)
            │
            ├─ exact Profile Runner ──→ registered Agent
            └─ otherwise generic Hand Runner ──→ registered Agent
```

1. `AutomationRunner.profile` 是可选的 Team Profile 名，不是新的物理放置字段。
2. 创建或修改绑定时，Profile 必须存在且声明的 Hand 必须等于 Runner Hand。
3. 同一 `Machine + Hand + Profile` 最多一个 enabled Runner；`profile=null` 是独立的通用槽，仍最多一个。
4. 有 Profile 的 automatic Task 必须先选精确绑定；没有精确绑定时才允许使用通用槽，以保持存量 Task 和 Runner 兼容。
5. 同一 Profile 出现多个候选、候选不可用或 Agent harness 不兼容时失败关闭，不按优先级、名称或 Project default 猜测。
6. Task、Kanboard 和计划 API 不增加 Runner/Agent 字段。Project default 只服务没有显式 Hand 的旧式直接路线。
7. Cockpit 把 Profile 呈现为用户可选择的执行身份；Hand 保留为高级兼容合同，不要求普通用户理解 Runner 内部术语。

## 迁移

- 既有 Runner 不迁移，缺失 `profile` 读取为 `null`，继续承担通用 Hand 槽。
- 需要同 Hand 多通道时，新建专属 Profile 与 Profile-scoped Runner；不禁用已通过验收的通用槽。
- 首批专属身份是 `copilot-vscode-operator` 与 `claude-vscode-operator`，分别绑定日常 Windows/VS Code 工作区 Agent。

## 后果

- 好：四条通路可在同一 Machine 同时 enabled，Task 仍不携带基础设施细节。
- 好：用户在计划时选择有含义的执行身份，派发结果唯一且可审计。
- 代价：Runner readiness 与 Cockpit 投影多一个可选字段，控制面需要验证 Profile/Hand 一致性。
- 风险：误把通用槽当成精确槽会造成隐式回退；因此 resolver 的“精确优先、通用兜底”必须有回归测试。
