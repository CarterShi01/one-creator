---
doc: runbook
title: "Omnigent Task Automation"
status: current
summary: "运行和验证 Kanboard → Prefect → Omnigent 的自动 Task 链路。"
last_reconciled: "2026-08-31"
---

# Omnigent Task Automation

## 边界

- Kanboard：Task、状态、评论、dependency DAG。
- Prefect：dispatcher、execute flow、retry、timeout、suspend/resume。
- Omnigent：registered Agent、Host/Harness、Session、transcript、usage 和 Workbench。
- Automation：Project 自动化准入与 Automation Lane。
- OC Object DB：policy/lane、`task_session_binding` 与 `automation_attempt_binding` 的引用和协调关系。

## 配置

```bash
OC_HANDS_PROVIDER=omnigent
OC_OMNIGENT_INTERNAL_URL=http://omnigent-server:8000
OC_OMNIGENT_API_TOKEN_FILE=
OC_OMNIGENT_AUTH_FILE=/var/lib/one-creator/storage/providers/omnigent/auth/auth_tokens.json
OC_PREFECT_POSTGRES_PASSWORD=<independent-random-secret>
OC_AUTOMATION_PLACEMENTS_JSON='{"core":{"provider_host_ref":"<host-id>","workspace":"/absolute/workspace"}}'
```

Prefect Server 使用独立的 `oc-prefect-postgres` 数据库；SQLite 只适合单进程开发，不能承载
dispatcher、reconciler 与 Task flow 的并发轮询。数据库仍只保存 Prefect attempt/state，Task 与 DAG
权威继续在 Kanboard。

长期 worker 使用 Omnigent 官方 `auth_tokens.json`：以精确 `OC_OMNIGENT_INTERNAL_URL` 为 key，
在同名 `auth_tokens.lock` 下通过 `/oauth/token` 续期并 0600 原子轮换。静态 token file 只用于
短时 canary；两者不能同时配置。凭据必须专用、受限且可撤销。新 automatic Task 只写 `lane_ref`；Lane
指向 registered Agent 和 logical placement，由上述部署配置解析。`hand_ref + host_selector` 只供存量 canary
迁移兼容。不要把 token、Host path 或 transcript 写入 Task。

先建立 disabled Lane，再 probe Agent/Host/placement；确认 ready 后启用 Lane，并显式启用 Project policy。
旧 allow-list 只用于一次性比对和迁移：

```bash
python -m automation.migrate_projects                 # dry-run
python -m automation.migrate_projects --lane <lane> --apply
python -m automation.migrate_bindings                 # dry-run
python -m automation.migrate_bindings --apply
```

## 启动

```bash
docker compose --profile work-v1 up -d oc-kanboard oc-prefect oc-work-automation
docker compose ps oc-kanboard oc-prefect oc-work-automation
```

服务会注册 `oc-work-task/execute-task`、`oc-work-dispatch/scan-ready`、
`oc-work-hitl-reconciler/resume-human-waits`。Project 必须先在 OC 注册，否则 dispatcher 失败关闭，
不会用数据库外键错误制造半条关联。resident dispatcher 只读 enabled Project policy，不读取
`OC_AUTOMATION_PROJECTS` fallback。

## 回归

1. 创建 dependency Task 并完成。
2. 创建 automatic Task，选择已启用 Lane 和唯一预期回复。
3. 等待 Task 从 ready → running → done。
4. 核对 Prefect flow Completed、Omnigent Session idle、assistant 输出、非零 token 与费用。
5. 核对 OC 只有 Task/flow/Session refs，没有 transcript 或复制的 lifecycle。

刚投递 event 时 Session 可能短暂仍为 idle。自动化必须同时看到 Omnigent 模型 usage 才能完成 Task；
零 usage 的 idle 继续等待，failed/cancelled 阻塞，elicitation 暂停 Prefect。

## 恢复

同一 Task revision 的 idempotency key 会恢复既有 attempt 和 Session。需要重跑时先通过 Kanboard 修改
Task 产生新 revision；不要手工复制 Session、改 Prefect DB 或绕过 Task CAS。
