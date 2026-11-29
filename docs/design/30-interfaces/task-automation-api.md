---
doc: design
title: "Work 领取、租约与自动执行接口"
status: current
summary: "Agent 经 work/claim 持租约执行，人经 Work 与 HTTP 查看并控制；独立 Autopilot 使用同一任务权威驱动自己的会话。"
canon_ref: interfaces
last_reconciled: "2026-11-23"
owns: [automation-interface]
---

# Work 领取、租约与自动执行接口

术语索引：[Project](../glossary.md#project)。

自动执行使用 Work 的原生 Task 和
[Task Lease](../glossary.md#task-lease)，
不通过另一套命令、任务状态或会话数据库改变业务权威。

## Agent 侧：`work/claim`

| 完整 Tool ref | 含义 |
|---|---|
| `work/claim/register-agent` | 声明种类与可选项目；OC 自动驾驶另报机器能力 |
| `work/claim/next-task` | 领取匹配的 automatic Task，或返回 none/busy/paused 等原因 |
| `work/claim/claim-task` | 显式领取一个就绪的 manual 或 automatic Task |
| `work/claim/report-progress` | 汇报、续期并取得控制意图 |
| `work/claim/check-lease` | 不加时间线条目地保活并读取控制 |
| `work/claim/ask-human` | 保存问题并进入等待人 |
| `work/claim/submit-task` | 检查结果和验收材料后提交 |
| `work/claim/release-task` | 主动释放，说明原因 |

Tool 通过 Runtime MCP 的 gateway invoke 调用，不是八个额外的平铺 wire tools。
返回的租约 Token 是持有证明，不展示、共享或放进普通上下文。
执行引用由 Work 返回，打开 `work/task-execution` 或 `work/root-task-execution`，
发布 findings/acceptance 后再提交。

## 租约规则

服务端校验当前身份、Task 权限、依赖、执行种类、材料和独占持有。
每次进度/检查返回控制，Agent 必须遵守 continue/pause/stop 与 note；
人设置成功只证明控制意图已保存，不证明外部会话已经响应。
等待人要按合同保活；超时和多次到期由 sweeper 回收/升级。
默认值与允许配置见 Work 租约政策，不由客户端自行计算。

Task 可以无 Project。注册中的非空 projects 能收窄默认领取；
省略或空 projects 均不能当成“绝不领取任何项目”的安全白名单。
一切实际候选仍经过当前写权限检查。

## 人侧与独立 worker

人通过 `/v1/work/lease`、`/v1/work/dispatch` 查看，
经 `/v1/work/lease/control`、`answer` 和 dispatch pause 操作对应公开面（立即清扫只由服务内的派发清扫线程执行）。
这些入口不接纳 Agent 的租约 Token 代替人类认证。

Autopilot 是独立进程：`wake=resident` 注册 machine/capacity/version/schedules，
以 machine/slot 轮询并运行适配的 unattended Task，会启动/停止自身环境的 Agent 会话。
它的安装与一次性注册由 Account/Distribution 的专门合同准入；
普通 MCP [Hand](../glossary.md#hand) 接入不等于安装 Autopilot。
Automation 的 reports 组件记录 Agent 上报的自动化，不能据记录推导出服务器有 cron 控制 API。

## 领取与规划入口

Work 的 Message 提醒人有任务可领；普通 Agent 在人让它去领时调用 `work/claim/next-task`。
[Wake Level](../glossary.md#wake-level) 只区分 OC 自动驾驶与其余 Agent。
规划使用 `work/planning/context`、`validate-plan`、`commit-plan`，
详见 [规划合同](../20-modules/work-planning-two-stage-disclosure.md)。

## 代码证据

- `oc_app/capabilities/work/claim.py:1`：八个领取工具。
- `oc_app/modules/work/application/leases.py:1`：持有、控制和回收。
- `oc_app/modules/work/policies/task_lease.py:1`：默认租约与唤醒政策。
- `oc_app/http_api/routes.py:1`：人侧租约与派发路由。
- `oc_app/capabilities/work/planning_role.py:1`：规划工具。
- `autopilot/oc_autopilot/driver.py:1`：独立执行驱动。
