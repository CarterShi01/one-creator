---
doc: runbook
title: "Tenant Access v2 权威切换"
status: current
owner: operations
created: "2026-10-15"
summary: "以停写、完整备份、确定性 plan digest、显式 apply 和恢复演练切换 Account/Project 旧授权证据到 Authorization。"
related:
  - ../adr/0143-tenant-access-v2-separates-authentication-authorization-and-resource-scope.md
  - ../briefs/tenant-access-v2-implementation-plan.md
---

# Tenant Access v2 权威切换

本流程用于已有 Account/Project 数据的部署。新安装由首个 Owner bootstrap 原子激活空 Authorization 并创建
Tenant；不得对非空旧库走 fresh bootstrap。

## 前置条件

- 明确唯一目标 Object DB 和 `OC_TENANT_ID`；默认值 `oc` 不能靠猜测接受。
- 冻结 Account 邀请/状态/权限与 Project 成员写入，并停止会写 Object DB 的 Worker。
- 使用既有 `backup_oc_owned.py` 流程制作根外完整备份，保存可信 manifest digest，并完成空 staging restore。
- 记录当前 release、Object DB checksum、Account 数、active Account 数、Project 数。

## 1. Schema 与只读状态

```bash
.venv/bin/python -m oc_app.hosts.cli.storage_sql upgrade --database /approved/path/oc.db
.venv/bin/python -m oc_app.hosts.cli.storage_sql check --database /approved/path/oc.db
.venv/bin/python -m oc_app.hosts.cli.authorization_cutover status \
  --database /approved/path/oc.db
```

`status` 必须为 `not_started`，或与本次已批准的幂等重试完全一致。未知 active digest、非空但无 receipt 的
Authorization 或 schema/check 失败都要停止。

## 2. Dry-run 与审批

```bash
.venv/bin/python -m oc_app.hosts.cli.authorization_cutover plan \
  --database /approved/path/oc.db \
  --tenant-id approved-tenant > /approved/evidence/tenant-access-plan.json
```

人工核对：

- 至少一个 active Account owner；所有 Account owner（包括暂停账号）都会被完整解释并迁移；
- Account、principal scope、tenant membership、assignment 数量一致；
- 每个 Project owner 最终都能解析为 active Account；历史 `principal://founder` 不作为新账号保留，而是展开为全部 active Account owner；
- `blockers` 为空；
- `unknown_declared_members` 已解释；它们不会静默创建 Principal；
- 迁移政策符合旧共享行为：所有 active Account 显式回填 editor；普通 `owner_ref` 对应主体为 Project owner，历史 `principal://founder` 则把全部 active Account owner 回填为 Project owner；
- 保存 `approved_digest`，审批对象是完整 plan 文件，不是手抄计数。

重复执行 plan 必须得到同一 digest。命令使用源数据的稳定时间生成迁移行，plan 与 apply 可以在不同进程执行。

## 3. Apply

```bash
.venv/bin/python -m oc_app.hosts.cli.authorization_cutover apply \
  --database /approved/path/oc.db \
  --tenant-id approved-tenant \
  --approved-digest <exact-approved-digest>
```

错误 digest、blocker、非空目标、目标漂移或部分旧 Authority 都会拒绝。Account snapshot 先原子激活；Project
import 随后写独立 receipt。若第二步失败，系统处于安全的 fail-closed 部分状态，只能修复 blocker 后用同一
plan 重试，不能启动业务流量或关闭 Authorization。

## 4. 验证与开流量

```bash
.venv/bin/python -m oc_app.hosts.cli.authorization_cutover status \
  --database /approved/path/oc.db
```

确认 authority=`active`、source digest、project import receipt、Tenant/Scope/Membership/Assignment 数量与批准
plan 一致。随后用 Browser Session 与 Hand 分别验证：Owner、普通成员、新成员无 Project、viewer 只读、
跨 principal Desk/Assistant/Message 拒绝、撤权即时生效。真实 Host 默认启用 Authorization；不要在生产设置
`OC_AUTHORIZATION_ENFORCED=0`。

## 5. 回滚边界

在接受首条新 Authorization 写入前，可以停流量并把整套备份恢复到全新 staging，验证 manifest、SQLite
integrity、Authorization scope metadata 和业务引用后，再原子切换旧 release/旧数据库。不得字段级逆向双写，
不得只恢复 Authorization 表，也不得把运行时 fallback 当回滚。一旦产生新 Membership/Capability 写入，恢复
必须是完整数据库恢复加经审核的事件 replay。
