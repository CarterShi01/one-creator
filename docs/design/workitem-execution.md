---
doc: design
title: "WorkItem 与执行模型 — Storage Work Unit · Backlog DAG · SQLite 定序"
status: current
summary: "WorkItem 管完整业务改变与整体验收;Storage work.unit 托管 Context/Backlog Card DAG,principal oc.db 托管 WorkItem/lease/run-event。Hermes Kanban 已退役。当前 authority 与物理落点已定,但 WorkItem 单段 board_ref 与 Backlog 两段 slug 冲突导致 root 绑定失败;主路 E2E 修复前不能宣称执行面可用。"
canon: workitem-execution
adrs: ["0113", "0112", "0110", "0081", "0010", "0019", "0044", "0061", "0080", "0084", "0089", "0095", "0096", "0097", "0098", "0099", "0100"]
last_reconciled: "2026-08-12"
---

# WorkItem 与执行模型

> 本章是 WorkItem/Card/DAG/Run 边界的 current Canon。Card 执行机械见
> [`execution-model.md`](execution-model.md)，存储与迁移见 [`storage-plane.md`](storage-plane.md)。
>
> **当前边界：** 本地 Card/DAG authority 是 Backlog markdown，claim/run event 在 `oc.db`。Hermes
> Kanban 已退役且不再是回滚路径。Hermes cron/gateway/worker 仍可用，但只作为 provider/Hand。
>
> **当前可用性门:**WorkItem 生成单段 `kanban://wi_<id>`,Backlog 要求
> `<project>/<unit>` 两段板 slug,root binding 因此落 `failed`。下文的稳态模型是已锁定目标;
> 业务主路尚未达标,见 `docs/TODO.md`。

## 0. 一句话

**WorkItem 回答“这次完整改变为什么做、共享什么、整体怎样验收”；Card/DAG 回答“可独立交接的步骤与
依赖”；lease/run event 回答“谁正在做、这次尝试发生了什么”；Hand 只负责执行。**

## 1. 对象层次

```text
Project
└─ WorkItem                              业务对象（oc.db）
   └─ Work Unit                          Storage 文件 authority 边界
      ├─ Context / reports / outputs
      ├─ Artifact Index
      └─ Backlog root Card + Card DAG    markdown
           └─ Lease / Run Event          oc.db
                └─ Worker Lane           Hermes / CC / Codex / remote
```

| 对象 | 回答 | Authority | 不是什么 |
|---|---|---|---|
| WorkItem | 完整改变、owner、状态、整体成功判据、refs | principal `oc.db.workitem` | 不是一张 Card，不分配给唯一 Agent |
| Work Unit | 这件活的全部长期文件边界 | Storage `work.unit` | 不是 Project repo，也不是 Hand 本地 workspace |
| Card | 一个 Role 可独立执行/交接的步骤 | Backlog markdown | 不复制 WorkItem 整体状态 |
| DAG | Card 依赖与 ready 派生 | Card dependency fields | 不另存 Workflow runtime 图 |
| Lease | 谁在做哪张 Card | `oc.db.work_lease` | 不是 Card status |
| Run Event | 一次尝试的 append-only 事件 | `oc.db.run_event` | 不是 Card body |
| Worker Lane | Card 交给哪类执行体 | Team/Role/Hand 路由 | 不拥有 Card 状态 |
| Artifact | 经整体验收接受的逻辑交付物 | Work Unit Artifact Index 指针 | 不等于任意附件 |

## 2. 两种稳定身份，一个物理单元

```text
workitem://<project>/<wi_id>          # DB 业务对象
work://<project>/<wi_id>-<slug>/...   # Work Unit 与内部文件
```

Catalog 物理位置：

```text
$OC_STORAGE_ROOT/durable/git/projects/<project>/work/<wi_id>-<slug>/
├── context/{spec,plan,acceptance}.md
├── reports/
├── outputs/
├── artifact-index.yaml
└── backlog/
    ├── config.yml
    └── ... markdown cards
```

领域 ref 不含机器、Hand 或绝对路径。`memory_space.unit_dir()` 从 Storage `work.unit` 取得活目录；关单后
可在同一 collection 移入 `_archive/<unit>`，resolver 仍让原 `work://` ref 可读。

未设置 `OC_STORAGE_ROOT` 时 legacy resolver 只服务迁移/测试;生产选择 Storage 后必须同时激活
`memory-work` 与 `oc-core`，禁止 Work Unit 已写新根而 WorkItem DB 仍写旧 Home 的半切状态。
在 `board_ref` 绑定 E2E 转绿前,也禁止以“Storage 地址已对”为由激活生产。

## 3. WorkItem 与 Work Unit 的分工

| `oc.db.workitem`（有界、可查询） | `work.unit`（无界、按地址读） |
|---|---|
| id/ref/project/status/owner/revision | spec/plan/acceptance 正文 |
| ask、ledger、execution policy | reports、outputs |
| Context/root Card/Artifact refs | Artifact Index 文件 |
| planner、binding state | Backlog Card markdown 与 DAG |

WorkItem 不保存 `cards[]`、`roles[]`、`hands[]` 或进度计数。它只保存 root Card/binding ref；成员图和
状态按 Backlog DAG 派生，避免 Card 高频变化回写整个 WorkItem manifest。

`artifact_index_ref` 指向同一 `work://` 单元内文件；WorkItem 转 `accepted` 前必须验证 root Card 已完成、
Artifact Index 属于当前项目/单元且整体 acceptance 成立。

## 4. Card/DAG authority

一个 Work Unit 对应一个 Backlog project，而不是一个 milestone。Card 的稳定字段由 OC adapter 解析，
并在 Backlog 升级时用 CLI `--json` 对账：

- title/body/status/assignee/labels/dependencies 等 Card 内容在 markdown；
- `ready` 由依赖全部终态的 To Do 现算，不写成第二份状态；
- `archived` 由文件/单元归档位置派生；
- Backlog `.locks` 只防单文件并发破坏，不承担跨 Hand claim；
- 所有 Card mutation 经 Brain 单写与进程内串行，外部 Hand 不直接改 Backlog authority。

Hermes `kanban.db`、`task_links`、`task_runs`、dispatcher/bridge 已退出 authority 与恢复路径。

## 5. Lease 与 Run

```text
work_next
  → 领域 visibility/owner 收窄候选
  → work_lease.split_and_acquire(board, card, holder, run_id, ttl)
  → Hand 执行
  → work_signal
       ① verify(holder, run_id)
       ② 写 Card 终态
       ③ append run_event / handoff
```

- 在飞事实只在 lease；领卡不把 Card 改成一份重复的 running truth。
- TTL 过期后另一只 Hand 可领取；原执行者迟到提交由 `verify` 拒绝。
- cancel 是接管动作：归档/取消 Card 并释放 lease，不要求当前操作者先持有该 lease。
- lease store 不可用时 fail closed，一张不派。

## 6. Card mailbox：按协作边，而不是堆文种

WorkItem 内的通信边闭集为：

| 边 | 方向 | 性质 |
|---|---|---|
| `INHERITED` | 上游 Card → 当前 Card | 由上游 `FINDING` 沿直接依赖编译，可重算 |
| `NOTES` | 当前 Hand → 下一只 Hand | append-only 交接续命 |
| `FINDING` | 当前 Hand → 人与下游 | append-only 发现 |
| `ACCEPTANCE` | 执行面 → 人 | 整体验收输入 |

领取 lease 时编译直接依赖的 `FINDING` 为当前 Card `INHERITED`，缺省编译器确定性、可重放、不调模型。
关单时逐条分流 `FINDING` 到 ADR、Design、Project Memory（`learn_deposit`）或 archive；判断权留给人，
不靠硬门逼出敷衍结果。

## 7. Role、Hand 与 Worker Lane

| 概念 | 作用 |
|---|---|
| Role/Profile | 职责、能力包、Card assignee |
| Hand/Engine | 实际执行体：Hermes、Claude Code、Codex、remote |
| Worker Lane | 把当前 principal 可见且匹配 Role 的 Card 交给相应 Hand |

跨 Role 不自动等于跨 Engine；跨 Engine 也不自动进入 A2A。只要本地 Backlog/lease 仍持 authority，远端
Agent 只是执行 leaf，结果经同一 signal/lease guard 回写。只有外部系统真正拥有独立 Task authority 时，
才在 agentgateway 边界按需映射 A2A。

## 8. Workflow 与规划

Workflow Definition 只生成 Card DAG，不持有第二套 runtime 状态。规划者产出结构化 children/dependency，
Brain 校验 assignee、依赖、自环与 scope，再通过一个 Card 写入面落 Backlog。

截至 2026-08-12,authority 已完全迁出 Hermes Kanban,但实现有三条未合缝:
`board_ref` 形状冲突、`plan_tools` 仍直调旧 Hermes DB、Workflow 旧 graph writer 已退役。
其中第一条让每个 WorkItem root binding 失败,是生产 Storage activation 的硬门。
这不改变 Storage Catalog/备份/Provider adoption 机制的正确性,但阻止现役业务栈切根。

## 9. Cockpit 与 Provider 删除

Cockpit 展示 WorkItem 整体状态、Card DAG、lease holder/剩余时间、异常与验收；不嵌无认证且可写的
Backlog browser。Hermes WebUI 可继续作为 Hermes 原生交互面，但不展示或修改新的 OC Card authority。

停掉/移除 `providers/hermes` 后，WorkItem、Backlog、Memory、Desk 和 Cockpit 业务状态仍必须可读写；
只有 Hermes 外部入口、cron/private session/worker 不可用。这是 Storage cutover 的边界验收之一。

## 10. 生命周期

1. 创建 WorkItem（DB）并分配 `work://` ref。
2. 打开 Work Unit，原子物化 Context 基线与 Backlog project。
3. 规划/写入 root Card 与 DAG；WorkItem 只保存 binding ref。
4. Hand 拉取并领取 lease，沿 Card mailbox 获取最小继承上下文。
5. 每次 signal 先验 lease，再写 Card/事件/交接。
6. root Card 完成后，对照 WorkItem 成功判据与 Artifact Index 做整体验收。
7. 接受后分流 FINDING、写 acceptance、转 WorkItem accepted，并把 unit 整体 archive。

## 11. 不变量

1. WorkItem 不等于 Card；一件活可以跨多个 Role、Hand、Card 与 Run。
2. Card/DAG 只有 Backlog markdown 一份 authority；Hermes Kanban 不复活。
3. 在飞/事件只在 `oc.db`，不把 lease/run 状态复制进 Card。
4. Work Unit 是长期文件 authority 边界；Hand 本地只可有可丢弃 cache。
5. Ref 不含位置；所有物理地址经 Storage Catalog。
6. Card mutation 经 Brain 单写，跨 Hand claim 经 lease，不以 Backlog file lock 冒充。
7. Workflow/远端 Agent 不持第二套本地状态机。
8. Storage 两个 scope 不得半切；Provider 是否存在不影响 OC 业务 authority。

## 12. 相邻章节

| 想知道 | 去哪 |
|---|---|
| Card 领取、signal 与各 Hand lane | [`execution-model.md`](execution-model.md) |
| Card 的输入源 | [`card-sources.md`](card-sources.md) |
| Storage Work Unit、备份与 activation | [`storage-plane.md`](storage-plane.md) |
| SQLite schema/lease/export | [`runtime-storage-plane.md`](runtime-storage-plane.md) |
| Context/Memory 读写 | [`memory-plane.md`](memory-plane.md) · [`context-plane.md`](context-plane.md) |

---
*维护：WorkItem/Card/DAG/lease/Run 边界变化时就地更新本章并刷新 `last_reconciled`。*
