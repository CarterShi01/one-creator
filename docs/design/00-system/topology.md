---
doc: design
title: "系统拓扑与部署单元"
status: current
summary: "OC App 是唯一服务进程，Work 管 Task 与执行租约；Agent 在自己的环境里运行并主动连接 OC。"
canon_ref: system
last_reconciled: "2026-11-10"
owns: [runtime-topology]
---

# 系统拓扑与部署单元

术语索引：[Hand](../glossary.md#hand)、[Task Lease](../glossary.md#task-lease)。

| 单元 | 唯一责任 |
|---|---|
| OC App | Project、身份权限、Goal/Team/Memory、跨系统引用，以及租约回收与唤醒 Message |
| OC Work（Object DB） | Project Task、状态、依赖 DAG、执行租约与进展时间线 |
| HTTPS edge | 私有云部署时在 443 终止 TLS 并转发到 OC App；本地部署没有 |
| Cockpit | OC 业务视图、Task 进展与问答、派发暂停与 Agent 卡片 |
| External Agent | 自有模型、会话、Workspace、MCP、Connector、凭据与定时任务；主动调用公开 OC 合同 |
| Storage | OC 自有字节的位置、介质和恢复边界 |

```text
Human / Agent
     │
     ├── OC App ── Project 与业务能力
     ├── Cockpit ── Task 看板 / DAG / 进展与问答 / 派发总览
     └── External Agent ── OC MCP work/claim ──► next-task / report-progress / submit-task

OC App ── Message（work.dispatch.*）── 通知适配器 ──► Agent 或人
```

OC 不在用户机器上安装运行时，也不启动或接管 Agent 会话。Agent 经 MCP 领取 Task 并持租约执行；
人在 Cockpit 经 `/v1/work/lease` 看进展、回答问题、暂停或停止，经 `/v1/work/dispatch` 看派发总览、
暂停全部或单个项目的派发。停止在持有者下一次调用 OC 时生效。

原生运行时只运行 `oc-app`；私有云部署再加 `edge`（Caddy，占 443）。旧实例的 placement 文件与密钥照常
读入，不再使用的部分被忽略；`data/omnigent`、`data/prefect` 不再创建，也不删除。

`ops/environments/core.yaml` 选择 owner-local runtime fragments，`ops/generate_runtime.py` 生成开发机上的
Compose。Task 只保存 Team Profile 与派生的 Agent 种类；哪个 Agent 执行由 Agent 在 `register-agent` 时
声明的项目决定。机器绝对路径不进入 Task，目录身份仍由 Project Binding 证明。

Core 不启动、发现或调用任何特定外部 Agent；Agent 软件包拥有自己的构建、配置、运行和恢复入口。

关键锚点：`oc_app/runtime/compose.yaml`、`deployment/native/build_bundle.py`、
`oc_app/hosts/service/dispatch_sweeper.py`、`oc_app/modules/work/application/leases.py`。
