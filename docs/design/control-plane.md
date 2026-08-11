---
doc: design
title: "控制面 — Brain MCP 能力面 · 数据面 · Backlog/Lease 单写"
status: current
summary: "Brain MCP 按 principal×role 暴露 hand/cockpit/panel 三个嵌套能力面（56/115/67 工具），并在能力面后用 owner/visibility 数据面结构性隔离。WorkItem/Context/Memory/Desk/Records 归各业务域，Backlog markdown 持 Card/DAG，principal oc.db 持 lease/run event；Hermes 只保留 cron/gateway provider adapter。所有生产地址经 Storage port，调用方不自报 owner 或拼根路径。"
canon: control-plane
adrs: ["0113", "0112", "0111", "0110", "0100", "0099", "0098", "0011", "0008", "0009", "0034", "0041", "0079", "0080", "0081", "0083", "0088", "0089", "0090", "0091"]
last_reconciled: "2026-08-11"
---

# 控制面

Brain MCP 是认证、策略、用例次序、单写与投影入口。它不拥有通用 Agent 的判断能力，也不把各领域和
Storage 的 authority 复制成“Brain 自己的一份”。

## 1. Authority 边界

| Authority | 拥有 | 不拥有 |
|---|---|---|
| WorkItem | 业务状态、owner、执行约束、Context/Artifact/root Card refs | 成员 Card 内容、lease、Run Event |
| Backlog | Card markdown、状态、assignee、DAG dependencies | WorkItem 整体验收、在飞 holder |
| `oc.db` execution state | `work_lease`、`run_event` | Card 正文/DAG |
| Memory | Project/Global 长期正文、Work Unit Context | Card claim、Provider private memory |
| Central Desk | principal Project 外普通文件 | Project/WorkItem 状态、secret |
| Hermes Provider | 原生 config/cron/gateway/session/private memory | OC Card/DB/Memory/Desk |
| Team/Infra | Role/能力与 Machine/Hand/Component | 工作运行状态 |
| Records | metadata/证据索引 | 正文与执行状态机 |

Storage 只提供上述 authority 的物理 custody；不因为 `storage://` 地址就接管业务语义。

## 2. 三个能力面

真相源是 `brain-mcp/kernel/boundary/persona.py`：

| 进程/受众 | 端口 | 常量 | 当前工具数 | 边界 |
|---|---:|---|---:|---|
| worker Hand | `:8930` | `HAND_SURFACE` | 56 | 项目内取活/回报、有限 WorkItem/Memory/Team/Desk/查询能力；无整板全局视野 |
| founder Cockpit | `:8932` | `COCKPIT_SURFACE` | 115 | 全集：声明管理、WorkItem、Context、Records、cron、账号、Storage/Desk 等受控动作 |
| public Panel bot | `:8933` | `PANEL_SURFACE` | 67 | Panel 进程最大爆炸半径；正文读面受限，动作仍逐次鉴权/审计 |

```text
HAND_SURFACE  ⊂ COCKPIT_SURFACE
PANEL_SURFACE ⊂ COCKPIT_SURFACE
```

工具数是生成物断言，不在本文手工维护另一份名单。核验：

```bash
cd brain-mcp
python3 -c 'import _paths, persona; print(len(persona.HAND_SURFACE), len(persona.COCKPIT_SURFACE), len(persona.PANEL_SURFACE))'
```

Desk 八个工具在三面均可注册，但 owner 从认证 principal 注入；“有工具”不等于“可访问别人的 Desk”。

## 3. 能力面之后还有数据面

```text
persona/surface：能不能调用这个动词
              │
              ▼
principal-scoped store + domain visibility：这个动词能碰谁的数据
```

- WorkItem/Record/Session/Lease 读写按当前 principal；
- Project Memory/Work Unit 按 `project.members` visibility；
- Desk 工具固定到 `durable/desks/<current-principal>`；
- 无权与不存在同貌，避免枚举；
- snapshot/cache key 必须含 principal；
- 普通请求不接受 owner 参数，跨 principal 管理是另一个显式受审计用例。

能力面误放宽不应直接变成数据泄漏，数据面才是隔离承重墙。

## 4. Card 与 Run 写路径

所有 Card mutation 经过 Brain 单写：

```text
Hand/Cockpit
  → persona + principal + Project scope
  → lease guard（需要时）
  → Backlog adapter 单写 markdown
  → append oc.db run_event
  → projection / audit
```

允许的人面 Board 写动作闭集当前为六件：comment、complete、block、cancel、unblock、reassign。
`priority` 已退役；`claim` 改为 `work_lease.acquire`，不是 Board mutation；`sweep` 已由 lease TTL/现算 ready
取代。闭集由 `BOARD_WRITES` 生成到 Cockpit 契约，不在 UI 重写第二份。

- `complete/block` 先验证 holder/run_id，stale 不自动重试。
- cancel 是接管动作，可释放别人的挂死 lease，不要求先持有。
- `ready` 由 DAG 现算，不需要 dispatcher promote。
- 外部 Hand 不直写 Backlog，不拿 `.locks` 冒充 claim。

Hermes Kanban、dispatcher、bridge、`kanban_claim/sweep/priority` 已退役，不是隐藏后端。

## 5. 业务写与跨域用例

| 类别 | 例 | 纪律 |
|---|---|---|
| WorkItem | create/update/accept/cancel/abandon/ledger | 只改 WorkItem authority；root graph 用 saga/补偿 |
| Context/Memory | unit open、doc write、learn deposit、memory write | visibility 与 OCC 在领域层 |
| Desk | list/stat/read/write/mkdir/move/trash/restore | principal 固定、CAS/quota/path/审计 |
| 声明 | Area/Goal/Project/Team/Infra | 各自 API + validator，写后校验 |
| Provider | cron/gateway | 经 Hermes adapter，不解析任意 Provider Home |

需确认的 mutation 先 `approval_prepare`，确认写带与 payload 绑定的 approval ref。跨域动作的次序与补偿在
`brain-mcp/usecases/`，不散落到 adapter 或 UI。

## 6. Context 与正文

Cockpit snapshot 恒是 read model，不携带大篇正文。正文按需下钻：

- repo/Memory/Work Unit/Artifact 经 `context_read` 与 byte budget；
- Card body 经单 Card 资源；
- Central Desk 经 `desk://` 资源，binary 使用 envelope；
- Hermes private MEMORY/USER 只经声明的 Provider Context handler；
- Panel 不把读取结果长期缓存或落盘。

所有 ref 先做 scheme/layout/path/visibility 校验；绝对路径永不出现在领域协议中。

## 7. Storage 组装

当 `OC_STORAGE_ROOT` 存在时，composition root 一次性注入完整 Storage graph，并要求
`memory-work` + `oc-core` activation。未配置时保留 legacy 测试/迁移分支；不允许按 store 单独 fallback，
否则会出现 DB 在旧根、Backlog 在新根的半切。

Hermes Agent/WebUI 不参与该组装，只挂 Provider Home 子树。Brain/Cockpit 可挂 Storage 根，但每个调用仍
必须经过 Catalog/领域 store；拥有 mount 不是绕过业务边界的授权。

## 8. 不变量

1. 能力面决定有哪些动词，数据面决定能碰谁；两道都必须存在。
2. Backlog 只持 Card/DAG，SQLite 只持 WorkItem/lease/event 等有界结构，不双写事实。
3. Brain 单写 Card，Agent 负责判断/规划，Storage 只托管位置与恢复。
4. Hermes 是 cron/gateway/worker provider，不是 Task runtime authority。
5. 正文不进 metadata snapshot/Records；按需按 budget 读取。
6. principal 从认证上下文来，物理地址从 Storage Catalog 来。
7. 三个 surface 都是 Cockpit 全集的真子集关系；生成契约漂移即 CI 红。
8. Storage scope 不半切，recovery export 不进入正常读路径。

## 9. 相邻章节

| 主题 | Canon |
|---|---|
| Brain 目录与结构闸 | [`brain-mcp-architecture.md`](brain-mcp-architecture.md) |
| 执行机械 | [`execution-model.md`](execution-model.md) |
| WorkItem/Card/Run 边界 | [`workitem-execution.md`](workitem-execution.md) |
| Storage/tenant | [`storage-plane.md`](storage-plane.md) · [`tenancy.md`](tenancy.md) |
| Cockpit 爆炸半径 | [`opc-cockpit.md`](opc-cockpit.md) |

---
*维护：authority、surface、写闭集或 Storage 组装变化时就地更新本章并刷新 `last_reconciled`。*
