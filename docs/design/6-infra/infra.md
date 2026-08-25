---
doc: design
title: "基础设施 — 期望拓扑、断言与规程"
status: current
domains: [infra]
canon: infra
owns: [infra]
summary: "Infra Module 从仓内 YAML 装载 Machine、Component、HandSeat、Expectation 与 Procedure，Domain 派生 typed graph 并做跨引用校验；运行时只有一个查询能力。"
acceptance_questions:
  - "系统期望跑在哪些机器和组件上？"
  - "怎样表达一个对象应由哪些检查看守？"
  - "拓扑关系为什么是派生边而不是第二张关系表？"
  - "Infra 与 Activity、Ops 的边界是什么？"
  - "运行时通过哪一个 Module API 查询声明图？"
last_reconciled: "2026-08-25"
---

# 基础设施

术语：[Adapter](../glossary.md#adapter) · [Application](../glossary.md#application) ·
[Capability](../glossary.md#capability) · [Hand](../glossary.md#hand) · [Team](../glossary.md#team)

## 这一枝解决什么问题

机器、容器、账号、定时任务与执行席位的期望状态散落时，故障往往直到恢复或发布时才暴露。
Infra 把“应该有什么”和“怎样证明它还好着”声明成可验证图，同时保留 Compose、crontab、云服务等
原生 authority。

## 声明图

声明位于 `oc_app/modules/infra/adapters/declaration_data/core/`：

| 表 | 内容 |
|---|---|
| `machines.yaml` | 物理与虚拟主机 |
| `components.yaml` | 服务、机制、硬件、账号与端点 |
| `hands.yaml` | 某 Hand kind 在某机器上的部署席位（HandSeat） |
| `expectations.yaml` | 可对节点执行的健康断言 |
| `procedures.yaml` | 可验证终态、produces 与 exemplar |
| `known-gaps.yaml` | 明确存在但尚未闭合的缺口 |

Adapter 负责 YAML/schema 解码；`oc_app/modules/infra/domain/graph.py:1` 负责唯一性、闭集、跨表引用与
typed edge；Application 负责 overview/traverse/procedure diff 等查询。关系从节点引用派生，不另存第二张
边表。

Expectation 是独立对象，所以一个节点可以有零到多条检查；零条明确表示“没人看着”，而不是一条空
检查。Procedure 声明 `produces`，完成差集是 `produces - current graph`；它描述可验证终态，不执行
部署脚本。

## 零运行时写口

Infra 只有 `infra/query` 一个只读 Capability，见 `oc_app/capabilities/infra/role.py:8`。容器、cron、
账号和网络各有原生 authority；变更应形成声明/部署 diff，经 Ops 应用，再由 Activity/Doctor 观测，
不能通过 Infra API 改 YAML 后声称机器已改变。

Infra 的 `HandSeat` 是期望部署实例；Team 的 Hand 是 runtime kind；Activity 的 AgentNode 是带 TTL 的
实测 presence。三者用稳定 ref 关联，不能互相替代。

## 验证与运行

```bash
python3 tools/infra/validate.py
python3 tools/infra/gen_system_view.py
python3 ops/observe/doctor.py
bash ops/deploy/up.sh
```

前两项验证声明与派生图；Doctor 读取宿主事实；deploy 调用原生机制。观测结果属于 Activity 或
`ops/.state`，不是 Infra 声明的反向写入。

实现锚点：`oc_app/modules/infra/adapters/declaration_data/core/machines.yaml:1`、
`oc_app/modules/infra/domain/graph.py:1`、`oc_app/modules/infra/application/service.py:1`、
`oc_app/capabilities/infra/role.py:8`。
