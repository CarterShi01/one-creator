---
doc: design
title: "Principal 与租户边界 — 归属、可见性、物理分区与 Provider 正交"
status: current
summary: "OC 的 principal 轴与 Role、Hand、Project、Hermes profile 正交：运行期对象恒有 owner，Project members 决定共享 visibility；work.runtime-db 与 Central Desk 按 principal 物理分区，Project Memory/Work Unit 按 project 布局并在业务层裁可见性，platform 表位于所有 principal 之外。隔离靠认证上下文注入与数据面结构，不靠调用方自报 owner 或切 HERMES_HOME。"
canon: tenancy
adrs: ["0113", "0112", "0110", "0011", "0033", "0034", "0055", "0072", "0079", "0080", "0081", "0091", "0097", "0098"]
last_reconciled: "2026-08-11"
---

# Principal 与租户边界

> 本章回答“一份部署里有多个人时，谁拥有、谁能看、物理上怎样隔离”。Storage 地址见
> [`storage-plane.md`](storage-plane.md)，Hermes profile/Home 见 [`brain-home.md`](brain-home.md)。

## 0. 四根轴不要混

| 轴 | 回答 | 例 |
|---|---|---|
| Principal | 数据和动作归谁 | founder、partner、service principal |
| Role | 以什么职责工作 | architect、dev、qa |
| Hand/Provider | 由什么执行体工作 | Hermes、Claude Code、Codex |
| Project | 在哪个业务范围协作 | one-creator、其他项目 |

同一个 principal 可通过多只 Hand 扮演多个 Role；同一 Project 可有多个 principal。Hermes profile 是
provider 内部状态包，不能替代 OC 的认证 principal 或文件系统隔离。

## 1. Owner 与 visibility 是两根轴

| 轴 | 性质 | 规则 |
|---|---|---|
| owner | 排他归属 | 谁能改、撤、领取；运行期资源恒有唯一 owner |
| visibility | 可共享读取 | Project 内容由 `project.members` 等领域规则判断 |

未归属 `''` / `None` 只表示未归属，绝不兜底成 founder。漏一项会暴露为“看不到”；错归给某人会静默
泄漏，因此 fail-closed 方向必须固定。

声明期资源如 Team/Infra/Project schema 由仓库 review，通常没有运行 owner；“不按 owner 分区”不等于
无授权，是否可见仍由声明/暴露策略决定。

## 2. 物理分区不是一刀切

Storage layout 按内容的协作方式选择 scope：

```text
$OC_STORAGE_ROOT/
├── state/tenants/<principal>/oc.db       # principal 物理分库
├── durable/desks/<principal>/            # principal 私有普通文件
├── durable/git/platform/                 # 所有 principal 之外
├── durable/git/projects/<project>/
│   ├── memory/                           # Project 共享正文，visibility 裁读
│   └── work/<unit>/                      # WorkItem/Backlog 单元，visibility 裁读
└── providers/hermes/home/                # Provider state，不是 tenant 容器
```

- DB/Desk 天然按 principal 查写，物理分区能阻止漏谓词扩大为全库/全目录泄漏。
- Project Memory/Work Unit 不按 owner 切目录，否则同项目成员的结论彼此不可见；owner 写进对象，读取由
  `project.members` 收窄。
- Platform 用户/归属表位于所有 principal 之外，任何 principal 根都不能成为它的父目录。
- Provider Home 只表达 Hermes 实例状态；不能把 `providers/hermes/home/users/*` 当作 OC tenant 根。

## 3. Principal 只从认证上下文来

正确形状：

```text
request credential
      │
      ▼
Brain authentication → principal_ctx
      ├─ StorageCatalog.location(..., principal=current)
      ├─ Store(current).query(owner=current)
      └─ domain visibility(project.members, current)
```

接口不得要求调用方传 owner 再检查：参数本身会诱导越权调用与未来照抄。Desk、Session、WorkItem list、
Record list 等 owner-sensitive API 都应从上下文派生 principal；跨 principal 管理动作必须是另一个显式、
审计且受授权的用例。

## 4. 能力面与数据面分开

| 面 | 管什么 | 承重方式 |
|---|---|---|
| 能力面 | principal/role 能调用哪些工具 | persona/surface policy |
| 数据面 | 工具返回或修改谁的数据 | principal-scoped store + owner/visibility predicate |

工具隐藏不是数据隔离：同一进程可能为多个连接注册同一工具。即使能力面误放宽，数据面也必须查不到
别人的对象；不存在与无权读取应同貌，避免通过错误消息探测资源存在性。

## 5. Platform 归属旁表

外部 authority（例如 Hermes cron job）不应被写入 OC 私有 `owner` 字段。OC 在
`platform.ownership` 维护 `(kind, id) → principal`：

- 上游升级不会洗掉 OC 字段；
- adapter 负责把上游 id 与旁表关联；
- `owner_of()` 找不到即未归属，不作默认猜测；
- 平台表用原子写并随 durable Git 备份，不能寄居 Provider Home。

Project 授权成员只在 Project 声明的 `members`，不复制到用户表。`projects_registry.members_of()` 是
Memory、Work dispatch 与 Cockpit 裁剪共同的判据源。

## 6. Card 领取与租约

候选先按 Project visibility/WorkItem owner 收窄，再在当前 principal 的 `oc.db.work_lease` 中领取。

- 别人的 Card 不进入待领队列，也不进入租约列表。
- 同一 principal 多 Hand/多机的重复执行由 `(board, card_id)` lease + TTL 解决。
- lease store 不可用时一张不派；不能回退成全派。
- `verify(holder, run_id)` 是终态写闸；过期/被接管的执行结果不得写回。

## 7. Central Desk 的隔离

Central Desk 是 principal-owned、Project 外的目录：

- URI 可包含 principal 作为稳定身份，但服务端必须校验其等于当前认证 principal；请求 mutation 不带
  `owner/principal` 字段。
- 根目录权限禁止 group/world；所有路径先做 relative/path traversal/symlink 防护。
- list/stat/read/write/move/trash/restore 全部限定在同一 principal 根。
- quota 与 CAS 也按 principal，不能用全局配额/版本号造成旁路探测。
- Snapshot 可包含多个 principal，但 restore 后仍须逐根权限校验。

## 8. Provider profile 不是安全沙箱

Hermes 的 profile/session 能隔开 provider 行为状态，却不能保证 Agent 无法访问宿主其他路径。安全边界
由容器最小挂载落实：Hermes Agent/WebUI 只得到 `providers/hermes/home`，不挂 Storage 全根；外部 Hand
访问 OC 数据必须走 Brain 工具。

Legacy `OC_MULTI_HOME`/`home_for()` 仍可服务未切换测试与 provider-native 兼容，但在 Storage 激活后不再
决定 OC DB、Memory、Work Unit、Platform 或 Desk 的生产地址。

## 9. Cockpit snapshot 分区

Cockpit 的每个字段必须在类型层穷举为：

- `metadata`：非业务数据；
- `shared`：声明期共享；
- `per-user`：按 owner/principal；
- `derived`：跟随依赖对象 visibility。

新增字段而未声明规则必须编译失败。Snapshot/cache key 必须包含 principal；否则 A 请求后 B 在 TTL 内
会拿到 A 的缓存，这是典型不报错的跨租户泄漏。

## 10. 备份与恢复中的租户边界

- Durable Git recovery export 按 `exports/tenants/<principal>` 分区，正常读禁止。
- Desk snapshot 恢复后逐 principal 检查根权限与 manifest 完整性。
- DB 从各自 export 重建，不把多个 principal 合并进一个恢复库。
- Provider snapshot 与 tenant 数据无关；恢复 Hermes 不能覆盖 OC tenant roots。
- Secret 恢复按 principal/provider 最小授权独立执行，不进入普通 snapshot/Git。

## 11. 不变量

1. Principal、Role、Hand、Project 四轴正交。
2. 运行期对象恒有唯一 owner；共享只发生在 visibility。
3. principal 从认证上下文注入，不让普通调用方自报 owner。
4. DB/Desk 按 principal 物理分区；Project Memory/Work Unit 按 project 布局并由业务层裁读。
5. Platform 位于所有 principal 之外；未归属不兜底。
6. 能力面不是隔离承重墙，数据面必须结构化 fail closed。
7. Hermes profile/Home 不是 OC tenant 容器或文件系统沙箱。
8. 备份/恢复不得跨 principal 合并或覆盖。

## 12. 相邻章节

| 想知道 | 去哪 |
|---|---|
| Store scope、Catalog、Desk 与 activation | [`storage-plane.md`](storage-plane.md) |
| Provider Home 与最小挂载 | [`brain-home.md`](brain-home.md) |
| DB schema、lease 与 recovery export | [`runtime-storage-plane.md`](runtime-storage-plane.md) |
| Memory owner/visibility | [`memory-plane.md`](memory-plane.md) |
| Cockpit snapshot 投影 | [`cockpit-layout.md`](cockpit-layout.md) · [`opc-cockpit.md`](opc-cockpit.md) |

---
*维护：principal、owner、visibility 或物理隔离规则变化时就地更新本章并刷新 `last_reconciled`。*
