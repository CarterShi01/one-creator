---
doc: design
title: "系统拓扑与部署单元"
status: current
summary: "Kanboard 管工作，Prefect 管调度，Omnigent 管执行现场，OC 管业务与引用关系。"
canon_ref: system
last_reconciled: "2026-08-30"
owns: [runtime-topology]
---

# 系统拓扑与部署单元

术语索引：[Host](../glossary.md#host)。

| 单元 | 唯一责任 |
|---|---|
| OC App | Project、身份权限、Goal/Team/Memory 与跨系统引用 |
| Kanboard | Project Task、状态和依赖 DAG |
| Prefect | automatic Task 的 flow、重试、超时、暂停和恢复 |
| Omnigent Server | Agent、Host、Harness、Session、现场、用量和 Workbench |
| Omnigent Host | 机器侧 Harness、workspace 和 Session 执行 |
| Cockpit | OC 业务视图、Resident Hermes 助理入口和 Omnigent Workbench 入口 |
| Resident Hermes | Cockpit 助理 native Session、cron、IM/webhook；业务写仍调用 OC App |
| Storage | OC 自有字节的位置、介质和恢复边界 |

```text
Human / Agent
     │
     ├── OC App ── Project 与业务能力
     ├── Cockpit ── Task 看板 / DAG
     │      └── OC App Assistant ── Resident Hermes native Session
     └── Workbench ──direct── Omnigent Session 现场

Kanboard Task ── Prefect Flow Run ── Omnigent Session ── Host/Harness
       └──────────── OC 只保存 opaque ref join ───────────┘
```

OC App 不再暴露 Runner Machine API，也不向执行节点下发自研 claim。自动化服务主动读取
Kanboard、提交 Prefect deployment、调用 Omnigent HTTP API，并将最终 Task 状态写回 Kanboard。
Workbench 的 transcript、terminal、files 和实时控制直接留在 Omnigent 边界。

`ops/environments/core.yaml` 选择 owner-local runtime fragments，
`ops/generate_runtime.py` 生成最终 Compose。逻辑 `host_selector` 只在部署配置中解析为 Host 和
workspace，机器绝对路径不进入 Task。

关键锚点：`oc_app/runtime/compose.yaml`、`automation/runtime/compose.yaml`、
`automation/prefect_flows.py`、`hands/providers/omnigent/provider.py`。
