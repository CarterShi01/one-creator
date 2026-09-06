---
doc: design
title: "Cron Hermes：隔离调度实例与定时任务操作台"
status: implementing
last_reconciled: "2026-09-06"
owners: [hermes/instances/cron, oc_app/modules/schedule, cockpit/web-next]
---

# 目标

恢复一条可长期维护的无人值守工作链：人或 Agent 通过 OC Schedule 合同创建任务，独立 Cron Hermes
保存定义、到期触发、运行 Session 和输出，Cockpit 展示未来班次、运行时间线与人工接管。Conversation
Hermes 只承担对话和外部事件，不再兼任调度器。

# 运行关系

```mermaid
flowchart LR
  Human[Cockpit 定时任务] --> Panel[Panel cron.action]
  Other[其他 Agent] --> Schedule[OC App Schedule Role/API]
  Panel --> Schedule
  Schedule --> Cron[Cron Hermes :8645]
  Cron --> Store[(独立 Cron Home)]
  Cron --> Contexture[OC App Contexture]
  Contexture --> Team[Team / TeamOps Roles]
  Contexture --> Work[Work Role / Project Tasks]
  Cron --> Web[Web toolset]
```

Cron Hermes 复用 `one-creator/hermes-agent:cc` 和 pinned `/opt/hermes`，不复制底座镜像。它只新增
`provider.hermes-cron.home`，其中包含 Cron 自己的配置、原生 jobs、Session、运行输出和少量缓存。
模型进程只在任务到期或人工立即运行时工作；常驻进程只维持 API、ticker 与 MCP 连接。

# 边界

- `hermes/instances/cron` 拥有物理调度实例、Schedule Provider seam 和系统任务 manifest。
- `oc_app/modules/schedule` 拥有 principal 授权、Job 归属与稳定产品合同。
- `cockpit` 只展示和提交封闭动作，不读取 Home。
- Cron Agent 的 OC MCP 工具只允许 Contexture 的 `team/*` 与 `work/*`。外部异构检索使用 Hermes web；
  业务变更仍经过明确 Role Tool。
- Team 自己的后台学习仍由 Team Hermes 负责，不迁入通用 Cron。

# 迁移与恢复

部署时 `cron-schedules` hook 依次执行：

1. 把 `instances/cron/system_jobs/jobs.json` reconcile 到 Cron Home；
2. 把这些 source-controlled Job 绑定到 OC 的 `system:cron` 可见性记录；
3. 暂停 Conversation Home 中仍启用的旧 Job，保留旧定义与输出供取证。

当前声明包含三条链：

- `cron-runtime-audit`：无模型检查 OC App 网络、源码导入与 Home 写入；
- `idea-top3-lark`：已有确定性业务脚本，补齐 `substrate` 等源码挂载；
- `teamops-weekly-review`：低推理强度打开 TeamOps/Work Role，发现一项有证据的能力复用缺口，并以周级
  idempotency key 创建或复用 Project Task。

旧的 `oc-learning-report`、reflux 和 Workflow notebook producer 明确保持退役，不因恢复 Cron 被重新激活。

# Cockpit 操作流程

默认页按“调度身份 → 未来 24 小时执行轨道 → 即将执行 → 需要人工介入”组织。打开单项任务后展示
下一次动作、立即运行/暂停、四项运行事实、错误诊断、任务意图和运行时间线。新建流程只要求名称、
任务意图和常用节奏；原始 cron、投递与模型覆盖在高级设置中渐进披露。

# 验证门槛

- Cron identity 显示 `instance_id=cron`、ticker alive、OC App tool plane ready；
- manifest 三项任务可幂等 reconcile；
- Schedule API 的 list/detail/runs/output/mutation 与错误映射通过；
- `cron-runtime-audit` 至少一次 `ok`；
- `teamops-weekly-review` 至少一次真实完成，并留下 Role 证据和 Project Task；
- Panel/Web TypeScript、Automation Playwright 流程、runtime generator 和部署计划检查通过；
- 部署选择不得包含或重启 DERP。
