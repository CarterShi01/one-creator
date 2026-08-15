---
doc: design
title: "系统目录功能视图 — Domain、双投影、Distribution 与运行底座"
status: current
summary: "源码按 Domain 真相、Brain/Agent Profile 双投影、Distribution 交付和独立运行底座分组；生产数据始终位于仓外 Storage。"
canon: system-directory-functional-view
adrs: ["0113", "0112", "0110", "0103", "0102", "0101", "0099", "0098"]
last_reconciled: "2026-08-15"
---

# 系统目录功能视图

## 0. 两棵树

```text
one-creator/       产品源码、声明、协议与可重建发布物
OC_STORAGE_ROOT/   生产数据 custody、Provider Home、ledger 与 cache
```

源码树不能吸收运行数据，Storage 也不能成为安装器源码或业务 owner。

## 1. 源码树

```text
one-creator/
├── domain/                                  Domain 元协议与 Surface 编译
├── architecture/ goal/ infra/ project/
│   project-intent/ team/ workitem/          typed Manager Domains
├── desk/ memory/ notebook/                  轻量 Resource Domains
├── brain-mcp/                               机器可调用面与运行安全边界
├── agent-profile/                           System/Business Agent 身份发布
├── distribution/                            target package、oc、安装与回滚
├── runner/                                  独立自动执行 component
├── storage/                                 custody/address/backup 基础设施
├── cockpit/                                 人的全局工作面
├── workflows/                               可复用 DAG 声明
├── external/ vendor/                        第三方服务 glue / 钉版本源码
├── docs/ tools/ e2e/ .github/               Canon、工具、验收与 CI
└── docker-compose.yml                       主栈标准发现位
```

## 2. 顶层职责

| 模块 | Authority | 明确不拥有 |
|---|---|---|
| Domain | 业务事实、操作语义、Resource identity | MCP transport、Agent 文件 |
| Brain MCP | wire schema、认证、授权、审计、跨域用例 | Business Role、用户安装 |
| Agent Profile | System/Business Profile release | endpoint、secret、target path |
| Distribution | CC/Codex/Hermes package 与 installed state | Domain/Team truth、内部服务部署 |
| Runner | Supervisor/Driver/checkpoint/HITL 恢复 | Card/lease authority、基础 join |
| Storage | address、medium、custody、backup/restore | 领域状态解释 |
| Cockpit | exception-first 人机投影 | 业务 authority |

Brain 与 Agent Profile 平级，Distribution 是共同下游。Runner 是独立二级安装能力。

## 3. Team 的位置

Team 是普通 Domain，保存 Business Role/Skill/Resource/Binding/Hand applicability。它不物化其他 Domain
的 System Role，不注册 MCP，不拥有 command/hook 或用户 home。TeamManager 自身可生成 team-builder
System Profile；业务名册另生成 Business Profiles。

## 4. 接触面

| 接触面 | 用户/Agent 看见什么 |
|---|---|
| `cockpit/` | 人的全局异常、审批和有限 mutation |
| Brain MCP | tools/resources/templates 的真实 wire |
| Agent target plugin/profile | 身份、Skill、entrypoint 与 MCP 客户端配置 |
| `oc` | join/sync/doctor/runner/run |
| Runner node | 经 Brain policy 放行的 mode-a 工作 |

## 5. 生产数据树

```text
$OC_STORAGE_ROOT/
├── durable/git/{platform,projects,global,ledgers,exports}/
├── durable/desks/<principal>/
├── state/tenants/<principal>/oc.db
├── providers/hermes/home/
├── recovery/legacy/providers/hermes/
├── cache/
└── derived/indexes/
```

Provider Home 是运行介质，不是 Team truth；Distribution 只接管 ledger 明确列出的文件，用户 config、
credential、session 与 memory 保持不动。
