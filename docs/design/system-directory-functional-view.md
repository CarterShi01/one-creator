---
doc: design
title: "系统目录功能视图 — 领域公民 · 控制中心 · Storage · 接触面 · 外部能力"
status: current
summary: "仓库目录按功能与生命周期分组：七个领域/协议公民各自声明，brain-mcp 是控制与组装中心，runner 是 hand-neutral 自动执行面，storage 是非公民的一级 custody 底座，cockpit/CLI/Hands 是接触面，infra 是运行拓扑。生产数据在仓外 OC_STORAGE_ROOT。"
canon: system-directory-functional-view
adrs: ["0113", "0112", "0110", "0103", "0102", "0101", "0099", "0098", "0097", "0058"]
last_reconciled: "2026-08-12"
---

# 系统目录功能视图

> 本章记录当前物理目录和生产数据树；目标顶层所有权与新增 `agent-profile/` 的层级以
> [`top-level-module-architecture.md`](top-level-module-architecture.md) 为准。迁移期间“当前物理位置”
> 与“目标所有者”可以不同，兼容层只能单向转发。

> 本章是导航图，不重新定义各域语义。目录与 authority 发生冲突时，以对应 Canon、`domain.yaml`、
> Storage layout 和代码为准。

## 0. 两棵树

OC 有意把源码树与数据树分开：

```text
one-creator/                         # 产品源码、声明、协议、运维代码
OC_STORAGE_ROOT/                     # 生产数据 custody（仓外）
```

把运行数据放回源码仓，或把业务代码塞进 Storage 根，都会重新制造生命周期和分发面的耦合。

## 1. 仓库功能分组

```text
one-creator/
├── goal/ team/ project/ infra/ workitem/ context/ architecture/
│                                      # 七个领域/协议公民
├── domain/                            # 公民元规范与跨域生成/校验
├── brain-mcp/                         # 控制中心、用例、投影与 MCP/HTTP 组装
├── runner/                            # 无人值守 Supervisor、Driver、恢复与工作区
├── storage/                           # 一级数据托管底座（不是业务公民）
├── cockpit/                           # 人的全局工作面
├── project-intent/ capability/        # 领域协议/能力目录，不满足公民全套判据
├── workflows/                         # 可复用 DAG 声明，不持 runtime 状态
├── founder-ambient/                   # 现实环境感知/关注点输入
├── external/                          # 第三方预构建服务配置与薄 glue
├── vendor/                            # 本地从源码 build 的钉版本上游
├── docs/                              # Design Canon、ADR、brief、runbook、reference
├── tools/ e2e/ .github/               # 跨域工具、验收、CI
└── docker-compose.yml                 # 主栈标准发现位
```

### 1.1 七个一级公民

一级公民同时满足：as-code/contract 真相、Manager、自己的 `*-ops/`，并以 `domain.yaml` 声明 refs、
resources、mutations、commands 与 manager。

| 公民 | 主要职责 |
|---|---|
| `goal/` | Area/Goal 注意力海拔 |
| `project/` | Project 声明、成员与生命周期 |
| `workitem/` | 一次完整业务改变与整体验收契约 |
| `team/` | Role、Hand/Engine 绑定与能力物化 |
| `infra/` | Machine、Hand、Component 与运行运维 |
| `context/` | Carrier、ref、读取模板与上下文生命周期 |
| `architecture/` | 系统轴与可查询架构模型 |

`domain/` 是它们共同的元规范，不是母域；`storage/` 是 custody 基础设施，不拥有业务 mutation。

### 1.2 Brain MCP

```text
brain-mcp/
├── domains/       # 领域运行适配
├── usecases/      # 跨域次序/补偿
├── kernel/        # principal、SQLite、audit、egress 等横切机制
├── app/           # MCP/HTTP 入口、资源与投影组装
├── offline/       # 定时/维护任务
└── tests/
```

Brain 只通过 Storage port 获取生产地址；Provider coupling 只在 Hermes cron/gateway adapter。Card/Memory/
Desk 等 mutation 仍归对应领域用例，不因经过 Brain 就变成 Brain 自己的数据。

### 1.3 Runner

```text
runner/
├── oc_runner/       # Core、Supervisor、Driver Registry、checkpoint/HITL 恢复
├── config/          # 默认 disabled 的部署示例
└── service/         # systemd user unit / Windows Task Scheduler 模板
```

Runner 不是第八个业务公民，也不拥有 Card/lease 真相。它从 Brain pull 经
`mode-a` 门禁的 Card，以有界 Worker Pool 执行并通过公开 `work_*` 契约续租、恢复与回写。
Hermes/Claude Code/Codex 只是 Driver lane。Team materialize 负责把它运输到手侧，不拥有 Runner 源码副本。

### 1.4 Storage

```text
storage/
├── api.py model.py validation.py activation.py
├── desk.py provider_home.py snapshot.py
├── adapters/
├── core/{layout.yaml,layout.schema.json}/
└── storage-ops/   # migrate、backup、restore、doctor、自测
```

公共入口只从 `storage` / `storage.api`；`layout.yaml` 是 store 地址/介质/scope/backup policy 的唯一目录。
Storage 目录装**机制代码**，不装生产 payload。

### 1.5 接触面

| 目录/组件 | 接收者 | 边界 |
|---|---|---|
| `cockpit/` | 人 | 全局 exception-first 投影与有限动作 |
| Team command materialization | Claude Code/Codex 等 Hand | 项目内工作命令与渐进披露 |
| Hermes Agent/WebUI | 外部交互、cron、原生聊天 | resident provider/Hand；不拥有 OC Card/DB/Memory |
| `brain-mcp/app/` | 所有客户端 | 认证、资源、工具和 read model 的统一入口 |
| `runner/` / `oc run` | 无人值守 Hand node | 只消费授权的`mode-a` Card；不直写 Backlog |

Cockpit 不持业务 authority；Hermes WebUI 也不是 OC Backlog 编辑器。

### 1.6 第三方能力与 Infra

- `vendor/`：需读取源码 build 的第三方，按 commit/tag 重建，目录本身 gitignored。
- `external/`：预构建服务及其宿主配置/薄 glue，按 router/notebook/mcp/gateway 等功能区分。
- `infra/`：OC 自己写的 build/compose/deploy/operate 与 Machine/Hand/Component 声明。

“第三方所有权/构建方式”和“让系统运行”是两根轴；vendor/external 与 infra 同时存在并不冲突。

## 2. 生产数据树

```text
$OC_STORAGE_ROOT/
├── durable/git/
│   ├── platform/
│   ├── projects/<project>/{memory,work,...}/
│   ├── global/
│   ├── ledgers/
│   └── exports/tenants/<principal>/
├── durable/desks/<principal>/
├── state/tenants/<principal>/oc.db
├── providers/hermes/home/
├── recovery/legacy/providers/hermes/
├── cache/
└── derived/indexes/
```

Target tree 不含源码仓 `.git`，但 `durable/git` 是自己的备份工作树。Provider Home 不再自带旧
`hermes-home/.git`；Desk/Provider 分别走 snapshot。

生产 legacy `hermes-home/` 在 cutover 前仍是现实数据源，这是迁移状态，不是目标顶层模块。切换后不留
永久 symlink 或双写；旧根/隔离区只在观察期为回滚服务。

## 3. 三条 authority 链

### 3.1 业务链

```text
Cockpit/Command → Brain usecase → Domain Manager → Storage store
Goal/Project → WorkItem → Work Unit → Artifact/Record
```

WorkItem 结构在 tenant DB，正文/Backlog/产出在 Work Unit；二者由稳定 ref 连接。

### 3.2 执行链

```text
WorkItem.root_card_ref → Backlog Card DAG → work_lease/run_event → Runner Supervisor
                                                       └→ Driver → Hermes / CC / Codex
```

Hermes 是 lane，不是 DAG store。Workflow 只生成 DAG，不持第二套 runtime。

### 3.3 恢复链

```text
durable/git --push--> remote
Desk --snapshot--> off-root/off-host target
Provider Home --whitelist snapshot--> off-root/off-host target
oc.db --recovery export--> durable/git
secret --independent channel--> operator restore
```

Recovery/quarantine 不是正常读面；derived/cache 恢复后重建。

## 4. 本机与生成物

| 目录 | 性质 | 规则 |
|---|---|---|
| `.gen/`、各域 `.gen/` | 声明编译投影 | 不手改，可 `--check` 重建 |
| `.oc/` | 当前 workspace 的本机物化 | 可删，不是 authority |
| `.claude/` | Claude Code 项目接触面 | 按项目策略维护 |
| `e2e/report/` | 历史验收输出 | 不当 current Canon |
| `notebook/` | 独立人的知识仓 | 不属于 Storage Memory/Desk |
| `oc-hands-workspace/` | 仓外项目 checkout/临时工作区 | Hand 工作介质，不进 Provider Home |
| `oc-runner-home/` | Compose Runner 的默认本机挂载根 | gitignored；配置/诊断/工作区均不是业务 authority |

## 5. 容易混淆的同名对象

| 容易混 | 正确区别 |
|---|---|
| `storage/` vs `$OC_STORAGE_ROOT` | 前者是机制源码，后者是生产 payload |
| `providers/hermes/home` vs `vendor/hermes-agent` | 前者是运行状态，后者是可重建源码 |
| OC Memory vs Hermes `memories/` | 前者是跨 Hand 业务记忆，后者是 Provider 私有注入面 |
| Work Unit vs Project repo | 前者是中心单期执行/Context authority，后者是产品代码与决策 authority |
| Desk vs Notebook | Desk 是 principal 任意中心文件；Notebook 是人写给人的独立 Git 知识库 |
| Cockpit vs Hermes WebUI | 前者看 OC 业务全局；后者是 Hermes 原生交互面 |
| durable Git vs 主仓 Git | 前者备份中心运行 authority；后者分发产品源码/声明 |

## 6. 不变量

1. 源码树与生产数据树分开。
2. 目录视图只导航，不创建第二份语义真相。
3. 一级公民、Brain 内部域、UI 模块、Storage store 不是同一份清单。
4. Brain 拥有控制边界，领域拥有业务语义，Storage 拥有 custody，Hand 负责执行。
5. Hermes Home 只含 Provider state；OC DB/Memory/Work/Desk 不寄居其中。
6. 生成物/本机 cache 必须可重建；空目录不代表能力存在。
7. 旧 `hermes-home` 只在未 cutover 现实与迁移证据中出现，不再作为目标架构目录。
8. Runner 只持执行句柄和可丢诊断；Card、lease、pending 与终态始终在 Brain/Backlog。

## 7. 相邻章节

| 主题 | Canon |
|---|---|
| 总系统轴 | [`system-model.md`](system-model.md) |
| Storage 数据树 | [`storage-plane.md`](storage-plane.md) |
| Brain 目录 | [`brain-mcp-architecture.md`](brain-mcp-architecture.md) |
| Provider Home | [`brain-home.md`](brain-home.md) |
| Infra 运行拓扑 | [`system-topology.md`](system-topology.md) |
| 自动化 Runner | [`automation-runner.md`](automation-runner.md) |

---
*维护：新增/删除顶层模块或 authority 生命周期变化时就地更新本章并刷新 `last_reconciled`。*
