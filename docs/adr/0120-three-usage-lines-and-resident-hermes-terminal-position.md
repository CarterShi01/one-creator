---
id: "0120"
title: "OC 三条使用主线路与 Hermes 终态：交互 Hand、Runner 自动执行、Resident Provider"
status: accepted
date: 2026-08-28
decision: "把 OC 的终态固定为三条共享同一 OC App 业务门面的使用主线路：①其他机器上的 Hermes/Claude Code/Codex 作为交互式 Hand 经 MCP 使用逻辑工作空间；②Runner 在执行节点领取任务、驱动选定 Hand 并经 Machine API 回报；③唯一 Resident Hermes 常驻处理 cron、外部事件和 Cockpit Action Chat，Cockpit 与 WebUI 共用同一 Agent/Home/SOUL/记忆/会话/完整工具面。Hermes 在前两条是可选 Hand，在第三条是常驻 Provider；任何线路都不得让 Hermes、Runner 或 Cockpit 成为第二业务 authority。"
why: "Contexture 与单一门面迁移已经把业务语义集中到 OC App，但历史文档仍混用『Hermes 是大脑』『Cockpit bot 是主机 orchestrator』『Runner 是另一套执行中心』等不兼容表述，并且迁移时把原先依靠同镜像进程内导入的 Hermes cron 接缝漏掉。三条主线路把用户实际使用方式、进程生命周期和 authority 分开：交互、自动执行、常驻响应可以使用不同进程和协议，却读取同一逻辑工作空间并由 owner Module 解释事实。"
design_refs: [system, flows, topology, runtime, task-automation-runtime, integrations]
deciders: [founder, architect]
tags: [architecture, usage-lines, hand, runner, hermes, resident-provider, cockpit, schedule]
project: "one-creator"
supersedes: ["0016", "0088"]
superseded_by: null
depends_on: ["0044", "0113", "0117", "0119"]
related_to: ["0048", "0084", "0091"]
---

# 0120. OC 三条使用主线路与 Hermes 终态

> **一句话(Y-statement)**：在 OC App 已成为唯一业务门面、但 Hermes-centric 历史设计与迁移后的
> 多进程实现仍混杂的背景下，面对“用户到底怎样使用 OC、Hermes 是否应拥有全部执行和业务事实”的
> 问题，我们决定把终态固定为**交互 Hand、Runner 自动执行、Resident Hermes**三条主线路，放弃
> “Hermes 是业务大脑”“Runner 是第二控制面”和“Cockpit bot 直接控制主机”的表述，以获得一个共享
> 逻辑工作空间、三种清晰生命周期的模型，接受 Provider 需要稳定远程适配接口和逐线端到端验收的代价。

## 1. 三条主线路

| 主线路 | 用户入口与生命周期 | Hermes 的位置 | 业务接触面 |
|---|---|---|---|
| 交互式 Hand | 用户在任意受管机器上与 Agent 同步工作 | 与 Claude Code、Codex 平级的可选 Hand | Contexture MCP → OC App Module API |
| Runner 自动执行 | Runner 常驻领取，按任务建立隔离 workspace 并驱动 Hand | 可选执行 Provider；不代替 Runner 监督器 | Runner Machine API → OC App Module API |
| Resident Hermes | 长驻等待 cron、IM/webhook 和 Cockpit Action Chat | 必选常驻 Provider，可按 profile/故障域拆成多个进程 | Provider Adapter / AgentRun → OC App Module API |

这里的“三条”是**使用和运行线路**，不是三套数据系统，也不是三个互相竞争的 Hermes。第一、第二条可
更换 Hand kind；第三条之所以固定为 Hermes，是因为它提供 Provider-native 会话、平台 adapter、cron
时钟与长驻事件循环。

## 2. 不变量

1. **OC App 是业务真相的唯一解释门面。** Goal、Project、WorkItem、Team、Schedule ownership 等由
   owner Module 解释；三条线路只能调用公开 capability/API。
2. **逻辑中心化不等于单库吞并。** Storage、Kanboard、Prefect、Notebook 和 Hermes Home 可以分别
   持有登记过的物理 authority，但客户端不绕过 OC App 拼接它们。
3. **Hermes 是 Provider，不是业务 Brain。** Hermes Home 保存配置、会话、cron、技能和凭据；不得
   保存或解释另一套 WorkItem、Card DAG、Goal 或 OC Memory。
4. **Runner 是监督器，不是 Resident session。** Runner 负责领取、隔离、驱动、重试与回报；它可以
   驱动 Hermes，也可以驱动其他 Hand，且不能仅凭本地退出码宣布业务完成。
5. **Cockpit Action Chat 是同步 Resident 路径。** `oc-cockpit` 只是入口标记，不是 Team
   profile 或第二个 Agent。OC App 在服务端将已授权的 target 编译为 run context，交给唯一
   Resident Hermes；它与 WebUI 共用 shell、文件、子 Agent、cron 和 OC App 等完整工具面。
6. **外部交互由 Resident Hermes 单写。** IM/webhook 入站经信息交互官甄别和回复；业务动作回到 OC
   App，出站平台工具经过批准的 gateway。

## 3. 进程落位不是概念分叉

`hermes-agent` 承担唯一 Resident Gateway、原生 cron clock、WebUI 与 Action Chat；不再运行
`hermes-cockpit` 独立 Agent。`hermes-schedule` 在同一 Provider 边界中暴露物理 schedule 的内网
API，`hermes-provider` 投影 provider metadata。它们是窄合同 sidecar，共享受 Storage custody 的
Provider Home，但不是新 Agent，也没有 OC Storage 全根。进程拆分只解决物理调度、
metadata、故障和依赖隔离，不产生新 Agent 身份或业务 authority。

OC App 保持纯应用镜像。Schedule Module 通过私有 Provider API 管理 Hermes cron 和 run-now，不再
导入 Hermes 私有 Python 包。这同时修复 2026-08-24 运行时镜像迁移造成的 cron 能力断线，并避免用
重新继承整个 Hermes 镜像的方式恢复隐式耦合。

## 4. 被取代的旧认知

- ADR 0016 的“OC = Hermes + 薄治理”“Hermes 原生路由拥有整个工作编排”不再成立；保留复用
  Provider-native profile/skill 的原则，但业务能力、路由和真相归 OC App owner Module。
- ADR 0088 保留“Panel 不自建 LLM、Action Chat 固定进入 Resident”的方向；其独立
  `oc-cockpit` profile/进程与能力白名单被“唯一 Resident + 完整工具面 + OC App authority”取代。
- “中心化信息在 OC App 底层存储”统一解释为“经 OC App 访问同一逻辑工作空间”；不要求所有外部
  authority 搬入一个物理数据库。

## 5. 验收

三条线路必须分别保存真实端到端证据：交互 Hand 完成一次 scoped 读写；Runner 完成一次领取、隔离
执行和回报；Resident Hermes 完成一次 Cockpit 对话、一次真实外部消息往返和一次 Schedule
list/create/run-now/status。单元测试、容器 green 或历史日志都不能替代这些最终收据。

## 6. 核心机系统 schedule 的部署归属

> **演化说明（ADR 0125）**：本节保留“由部署 reconciler 安装到 Provider Home、用户 Schedule 与系统
> job 分离”的结论；canonical declaration ownership 已细化为 `hermes/scheduling/system_jobs`，`ops/`
> 只在目标环境中选择并应用，不再拥有 Hermes job 定义。

Hermes Home 中的 cron store 是 Provider-native 运行 authority，但“核心机必须部署哪些系统任务”属于
Operations 期望状态。故系统任务在 `ops/schedules/hermes/` 声明，部署时幂等 reconcile 到 Home；
用户创建的 schedule 仍由 OC Schedule Module 管理。Distribution 只负责把可移植能力安装到某类 Hand，
不拥有核心机器的固定运营任务。cron 到点后若涉及 OC 内部事实，只调用固定 maintenance contract；
Hermes 不获得 founder token，也不直接挂载 OC Storage。

> 注：这是决策档案；当前系统说明以 `docs/design/` 为准。
