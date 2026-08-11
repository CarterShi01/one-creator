---
doc: design
title: "OC 能力地图 — 四层主干与横切基座"
status: current
summary: "OC 的主干是交互手与座舱、Brain 控制中心、业务域、Storage 托管底座四层;Provider、Context、Identity、Observability 是横切边界,不再把 Hermes 当成系统母体。"
canon: capability-map
adrs: ["0113", "0112", "0110", "0109", "0100", "0099", "0098", "0091", "0081", "0062"]
last_reconciled: "2026-08-12"
---

# OC 能力地图

## 1. 四层主干

| 层 | 更佳名称 | 核心问题 | 主要构件 |
|---|---|---|---|
| L1 | Interaction & Hands | 人从哪里下意图,哪只手真正执行 | CLI、Cockpit、Claude Code、Codex、Hermes Agent |
| L2 | Brain Control Plane | 怎样鉴权、编排、暴露、聚合与审计 | Brain MCP `app/usecases/domains/kernel` |
| L3 | Business Domains | 系统认识哪些一级业务概念 | Goal、Project、Team、WorkItem、Execution、Memory、Context、Infra… |
| L4 | Storage Custody Plane | 字节住哪、用什么介质、怎样备份恢复 | Catalog、Central Desk、durable Git、SQLite、Provider Home、snapshot |

依赖方向是 `L1 → L2 → L3 → L4`。L4 不能反向 import 业务域,
L3 不能直接绕过 L2 向外部手暴露未审计写面。

## 2. 横切面

| 横切面 | 能力 | 边界 |
|---|---|---|
| Identity/Tenancy | principal、role、hand、project 可见性 | 物理 principal 隔离与业务 project 归属不混为一轴 |
| Context | Source 寻址、exposure、生命周期 | 不复制 source truth |
| Provider | 外部引擎/手的原生运行环境 | 可托管,不吞并其私有格式 |
| Observability | audit、usage、health、run event | 观测不回写业务真相 |
| Backup/Recovery | Git、SQLite backup/export、snapshot、restore | 备份副本绝不是正常读源 |

## 3. 业务域能力

| 能力群 | 一级对象 | 主要执行/存储 |
|---|---|---|
| 定方向 | Area、Goal、Project、Project Intent | repo 声明 + Storage project runtime |
| 配班底 | Role、Capability、Hand、Squad | Team as-code + Storage project/team runtime |
| 管工作 | WorkItem、Context、Artifact、Record | principal `oc.db` + `work.unit` + project repo |
| 跑执行 | Card、DAG、Lease、Run | Backlog Markdown + principal `oc.db` |
| 做沉淀 | Global/Project Memory、Notebook、Learning | Storage durable Git + Notebook repo |
| 养系统 | Machine、Component、Health、Usage | Infra as-code + ledgers + Doctor |
| 对外互动 | Gateway、cron、IM、发布 | Hermes Provider + 受控出境门 |

## 4. Hermes 重新定位

Hermes 只有两个系统身份:

1. **Hermes Hand**：与 Claude Code/Codex 平级，按 Role/Profile 执行推理和工具调用；
2. **Resident Agent Provider**：常驻承接 Gateway、外部事件、cron 与临时 Agent Run，并维护
   Provider 原生 session/private memory/profile。

Provider 原生状态 owner 是第二个身份的存储责任，不是第三种系统身份。WebUI/Studio 是入口，镜像与
容器是部署载体，也都不是身份。

明确的否定闭集：Hermes 不是 Brain、业务编排 authority、Workflow owner、Card/DAG/Kanban authority、
OC Memory owner 或 Storage owner。它触发业务工作时必须回到 Brain MCP/领域公开面；它作为 Hand 执行
持久任务时必须使用与其他 Hand 相同的 `work_*`/lease/Backlog 链。

这个特性使它的 Home 需纳入 Storage custody,但不赋予它 Project、Memory、Card 或 OC 全局数据的
authority。`provider.hermes.home` 是 Provider 私有状态边界,不是 OC 通用 Home。

## 5. 当前健康判据

不用主观完成度百分比判能力是否存在,而用可重复门:

- Domain Manifest / schema / generated index 一致;
- Brain surface inventory 与人格权限闭集一致;
- Storage Layout、path-boundary、migration、snapshot/restore 自检通过;
- Infra Doctor 与 Storage Doctor 报告具体 gate,不把“代码存在”当成“生产已激活”;
- 备份必须有远端/快照回执与可恢复演练,不只看本地目录。

## 关键不变量

- 业务模块是一级公民,Storage 是托管者,不是超级业务域。
- Brain 是唯一统一控制面,但不复制各域 truth。
- 手可替换,Provider 私有状态可迁移,业务数据不随某只手绑定。
- 所有物理地址通过 Storage Catalog,所有业务语义通过 Domain 公开面。
