---
doc: design
title: "身份、授权、团队与审计"
status: current
summary: "Account 管身份凭据，Authorization 管实时资源裁决，Team 管可复用能力与审核草稿，Audit 管收据。"
canon_ref: modules
last_reconciled: "2026-11-12"
owns: [account, authorization, team, audit]
---

# 身份、授权、团队与审计

[principal](../glossary.md#principal) 是请求身份，
[Role](../glossary.md#role) 可指能力树中的责任节点；授权角色和 Team Profile 则有各自的模型，
不能仅因都叫“角色”就混为一张表。
[owner Module](../glossary.md#owner-module) 各自维护对应事实。

## 1. Account

Account 提供账号、外部身份链接、状态、Session epoch、设备授权、Hand 凭据和撤销。
身份来自认证上下文，`AccountActor` 保存 principal、founder 标记及权限事实，
不是某个 Agent 或桌面安装的档案。
人类登录、Client Device、Hand MCP 与 Autopilot 注册具有不同入口和凭据范围。
官方 Home 身份服务与实例 Account 不能因为用户相同就当成同一数据库。

## 2. Authorization

Authorization 提供 Tenant、principal、Membership、Scope、Scope Role 与 capability 的实时裁决，
并为 Project 等 owner 返回可见范围和成员投影。
Account 的账号状态、凭据有效性和 Authorization 的资源权限是两道不同检查。
Tenant 管理权限不产生跨 Project 正文或他人 Message Inbox 的旁路。
用例读取当前裁决，不信任请求体指定的权限。

## 3. Team

Team 的 Profile 是可分配的能力声明；[Hand](../glossary.md#hand) 是执行种类描述，不是在线实例。
规划先读取 Profile description，再检查候选结构，最后将 0/1/N Profile 分配写入 Task。
Profile ref、责任和版本由 Work 保存为分配证据；机器与会话不写进能力定义。

Team 的草稿流程提供创建、列表、读取、Graph review、决策和 dispatch/status；批准必须先有 Graph review，
批准后在同一请求内提交到托管运行图并请求发布。托管图的版本历史、差异与回滚接口（`/v1/graph/history`、
`/v1/graph/diff`、`/v1/graph/revert`）保留，目前没有页面使用，以后接到成员对象的「历史版本」。
能力建设（外部来源搜索、固定、检查、目标验证与送审）与团队「能力建设」「治理」页（含结构体检）已于 2026-11 删除；
草稿只经 MCP（`team/capture`、`team/ops/govern`）和知识同步产生。桌面端目前没有审阅 Draft 的页面。
能力优化（SkillOpt 评测任务集、Skill 演化运行与每日例行任务）已于 2026-11 删除，
OC 不再安装、运行或回读任何 Team 定时任务。**以前用「例行任务」创建过的主机定时条目不会被自动移除**：
SkillOpt 把它们写进了主机的 crontab（Windows 上是计划任务），每条运行 `python -m skillopt_sleep`；
请在主机上用 `crontab -l` 找到这些行并手工删除（Windows 在「任务计划程序」里删除），否则它们会继续按时启动并失败。
代码存在这些操作不等于任一后端支持全部操作：managed Graph 与目标验证
各有显式合同，失败时应返回不支持或不可用，不能把草稿存在显示成已生效。

## 4. Agent 不是 Team Profile

`agent` 入口提供 `inventory`、`overview` 动作，组合读取：
Work 的注册、机器、可达性与持有任务，Resident 的常驻能力/日程/连接报告，
以及 Account 的请求身份。当前盘点过程明确指出技能和工具连接不能仅凭口述就当成已持久保存。
OC App 不保存通用 Agent 聊天会话；独立 Autopilot 的驱动状态属于其执行进程。

## 5. Audit

Audit 的公开面接纳一般收据和 owner-bound 收据，并提供业务及安全收据查询。
收据记录“谁在何种范围执行了什么”，不替 Project、Work 或 Team 改状态。
审计存在不是操作已完成或外部系统已交付的充分证明，必须结合目标 owner 的 readback。

## 代码证据

- `oc_app/modules/account/api/facade.py:1`：身份、凭据和 Session 合同。
- `oc_app/modules/authorization/api/facade.py:1`：授权公开面。
- `oc_app/modules/team/api/facade.py:1`：Profile 和草稿合同。
- `oc_app/capabilities/agent/actions/inventory.md:1`：实际盘点边界。
- `oc_app/modules/audit/api/facade.py:1`：收据公开面。
