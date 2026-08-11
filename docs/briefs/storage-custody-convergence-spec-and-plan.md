# Storage Custody 收拢 —— 实施规格与执行计划

> 决策：[ADR 0113](../adr/0113-storage-custody-root-central-desk-and-managed-hermes-home.md) ·
> 当前设计：[storage-plane.md](../design/storage-plane.md) ·
> 当前现状：[storage-plane.md](../design/storage-plane.md)
>
> **状态(2026-08-12):M0–M4 与 Canon 已落地，生产 fresh cutover、Hermes Provider 零复制接管、
> 部署挂载和在线 smoke 均完成。** WorkItem/Context/Backlog 已统一二段式 `<project>/<unit>` 身份，
> planner 与 Workflow 共用一个 Backlog graph writer。旧 OC 业务数据未迁移；异机 Git、Desk/provider
> snapshot 与空根恢复演练按创始人决定延期并登记 TODO，故 M5 的灾备完成门仍未关闭。

## 0. 目标与完成定义

建立顶层 `storage/` 基础模块与唯一 `$OC_STORAGE_ROOT`，把 OC 自有数据迁出 Hermes 原生 Home；交付
Project 外的 Central Desk；把 Hermes 变成物理受管、语义联邦的 resident provider。

全部完成必须同时满足：

1. OC 自有生产代码不再直接读取 `HERMES_HOME`；只有 Hermes provider adapter/部署接线允许；
2. `storage inventory` 能回答每份 authority 的位置、scope、介质、owner、备份与恢复方法；
3. `desk://<principal>/<path>` 可经 Brain MCP 安全 list/read/write/move/trash/restore；
4. WorkItem Backlog、Memory、Project Intent、platform、audit、usage 与 DB 都落最终根；
5. 移走整个 `providers/hermes` 后，OC 业务面仍可读写；只失去 Hermes 事件/cron/私有状态；
6. 空目录恢复演练能从 Git 文本、Desk 快照与 provider 备份恢复并通过语义 hash；
7. 终态没有永久软链、长期双写、正常逻辑读 exports、或生产 child-root override。

## 1. 已锁定的设计选择

| 议题 | 选择 | 不再重开 |
|---|---|---|
| 源码模块 | 顶层 `storage/`，一级基础模块、非业务公民 | 不建 `storage/domain.yaml` |
| 实例根 | `$OC_STORAGE_ROOT` | 不用 `HERMES_HOME`/`OC_HOME` 冒充 |
| Desk | principal-owned、Project-independent 普通目录 | 不是 Memory/Notebook/inbox 的别名 |
| Desk ref | `desk://<principal>/<path>` | owner 不由调用方传 |
| Desk 备份 | 加密、版本化目录快照 | 不强迫整棵 Desk 进 Git |
| Hermes | `$OC_STORAGE_ROOT/providers/hermes/home` | 位置受管、内部格式仍归上游 |
| 业务声明 | 留在各公民 `core/` 与主仓 Git | Storage 只登记，不吞并 |
| DB | SQLite 继续按 principal 分家 | 不做一个全局大 DB |
| 写面 | Brain MCP 单点定序 | 远程 Hand 不直写 authority |
| 迁移 | 停写切换、旧根短期只读 | 不长期双写、不永久 symlink |
| Board 身份 | `kanban://<project>/<unit>`，与 `work://<project>/<unit>` 同构 | 不接受单段、不猜 Project |
| 首轮数据 | fresh 初始化，旧 OC 业务数据不迁移 | Provider 启动资产不属于可丢业务数据 |
| 首轮备份 | 异机 Git/snapshot 延期，严格 Doctor 保持红 | 不伪造 receipt、不声称已有灾备 |

## 2. 前置事实与冲突检查

### 2.1 当前路径分叉

至少以下入口各自解析根：

| 入口 | 当前行为 | 风险 |
|---|---|---|
| `brain-mcp/kernel/home.py` | `HERMES_HOME` → repo `hermes-home` | 用户家与 provider 家同义 |
| `brain-mcp/kernel/oc_store.py` | `OC_DB_HOME/OC_DB_PATH` + home fallback | DB 有第二套 root contract |
| `brain-mcp/domains/memory/memory_space.py` | `OC_MEMORY_ROOT` + `HERMES_HOME/memory` | Project 共享空间与用户 home 分叉 |
| `brain-mcp/domains/project/projects_registry.py` | `OC_PROJECTS_ROOT` + `HERMES_HOME/projects` | 注册表与 provider 混住 |
| `brain-mcp/domains/identity/users_store.py` | `OC_PLATFORM_ROOT` + `HERMES_HOME/_platform` | 平台事实寄居 provider |
| `team/materialize/state/oc_paths.py` | `OC_HERMES_HOME/HERMES_HOME/glob/fallback` | Brain 与 Team 解析可能不同 |
| audit/usage/reflux/export | 各自拼 `HERMES_HOME` 子目录 | 备份与归属无法统一盘点 |

开工前重新运行并保存基线：

```bash
rg -l 'HERMES_HOME|OC_HERMES_HOME' \
  --glob '*.py' --glob '*.sh' --glob '*.yaml' \
  -g '!team/reference/**' -g '!idp-standards/records/reference/**' \
  -g '!**/tests/**' -g '!**/selftest*' -g '!e2e/**' -g '!docs/**' .
```

基线必须分类成三列：`oc-owned/wrong`、`provider-legitimate`、`test-or-migration-only`。不能拿总数当 KPI
机械清零，也不能用“有几个 legitimate”给 OC 自有直拼开豁免。

### 2.2 与 Backlog 迁移的次序

`workitem-context-layer-redesign-spec-and-plan.md` 的执行面已经落地：`backlog_backend` 经
`register_memory_space(unit_dir=...)` 端口取 unit 地址，`OC_CARD_BACKEND` 已默认选择 Backlog；bridge
已退役，新的拉取模型有端到端选测。这个接缝是现役资产，不回滚、不重写。

原计划要求 M3a 先于 Backlog 默认切换；Kanban session 实际先完成了语义切换。2026-08-11 复核真实
legacy Memory 根时仅发现 7 份项目 `memory.md`、尚无 `wi_*` unit/Backlog authority，因此当前没有存量
卡片搬迁冲突；但这只是当次 preflight，cutover 前必须重新盘点。Storage 现已提供启动时整组二选一：
未设置 `OC_STORAGE_ROOT` 时完整走 legacy；显式设置后 Project Memory、Global Memory、Work Unit 与
`BACKLOG_CWD` 一次性切到最终根，不双读、不双写。

**该接缝已于 2026-08-12 合上。** WorkItem 编译同时派生 `work://<project>/<unit>` 与
`kanban://<project>/<unit>`；root 首写会在 Storage 的 `work.unit` 上惰性初始化 Backlog；真实 CLI
自测已证明首次拆卡、追加、兄弟依赖、root 完成汇点与 Workflow 幂等。生产仍禁止只裸开环境变量，
必须写 activation evidence 并完成在线 smoke。旧 Memory/Work Unit 不再 copy/verify：fresh 决策明确放弃。

Backlog 语义仍由 `brain-mcp/domains/execution/backlog_backend.py`（该计划的目标文件）拥有；Storage 只给
它 `work.unit` Location，不解析 Card frontmatter、不调用 Backlog 状态机。

### 2.3 核心机 preflight

2026-08-11 18:28（Asia/Shanghai）在真实核心机做过一次只读盘点，结果如下；这些是迁移报价与风险证据，
**不是 cutover 时可复用的完成证明**：

- legacy `memory/`：7 个项目、7 个文件、82,413 bytes、0 个 `wi_*` unit、0 张 Backlog 卡，分类错误 0；
- `hermes-home` 备份仓：本地领先 `origin/main` 9 个 commit，远端最后同步停在
  `2026-08-10T16:00:16Z`；此后的 2h backup 全部只保住本地 commit，未形成离机副本；
- 直接原因：backup commit 后、`pull --rebase` 前，Hermes cron runner 持续改已跟踪的
  `cron/jobs.json`，导致 `cannot pull with rebase: You have unstaged changes`；报错被误标成“Obsidian 冲突”；
- bridge 退役留下两处外部仓陈旧路径：`housekeeping_tick.py.sh` 仍调用已删除的
  `brain-mcp/bridge/housekeeping/housekeeping_tick.py`（当前实现已在 `offline/housekeeping/`），且
  `backup.sh` 的 export sweep 仍指 `native/store/oc_export.py`（当前实现已在 `kernel/oc_export.py`）。

以上是历史 preflight 证据，不再构成业务数据迁移要求。WorkItem/Backlog E2E 已绿；backup 机制完成但
真实远端仍缺，按创始人裁决移入 TODO、不阻塞首轮。必须继续保持两个事实：本地 Git commit 不是异机备份；
Hermes config/credential/profile/cron 是 Provider 启动资产，不能随旧 OC 业务数据一起丢弃。

物理迁移前必须在真实核心机记录：

- 每个 legacy 根的字节数、文件数、owner/group/mode；
- `oc.db` 的 `PRAGMA user_version`、表行数、WAL/SHM 状态与 `integrity_check`；
- Memory/Project/Platform/Audit/Usage 的文件 hash；
- `hermes-home` Git remote、branch、dirty 状态与最后成功备份；
- 默认 copy 路径的可用磁盘至少为“待复制 authority + Desk 初始配额 + 20% 余量”；若 Provider 无法
  容纳双份，只能在同一文件系统走显式停写、预检和可回滚 quarantine 的零复制 adoption，不得边搬边删；
- 所有会写 legacy 根的进程/cron 清单，避免只停容器却漏 host cron。

产物保存成一次性迁移报告，不把真实用户名、绝对路径、凭证或磁盘细节提交到公开面。

2026-08-11 22:33 的第二轮只读 preflight（仍非 cutover 证明）进一步确认：

- legacy Memory：9 files / 32 directories / 87,568 bytes，分类错误 0；旧 pre-copy 尚缺 Global Memory
  两文件与 archive 空目录；
- OC Core：25 files + 1 SQLite / 约 1.59 MB，分类错误 0；旧 pre-copy 尚缺两份 project suggestions，
  audit mutation ledger 已继续前进；
- legacy Hermes Home：约 6.3 GiB，与 target 同一 filesystem；排除 OC/retired/cache 后，Provider inventory
  为 44,044 files / 124 symlinks / 8,976 directories / 约 1.65 GB，错误 0；
- 首轮 Provider inventory 暴露 `claude-code/plugins/cache` 内不可读 Git pack；迁移契约因此新增三个明确的
  nested rebuildable 排除项：`claude-code/plugins/cache`、`home/.cache`、`home/.npm`。它们随其余排除项
  原地进入 recovery quarantine，不会因为是 cache 就在迁移中直接删除；
- target `durable/git` 已初始化独立 `main` 本地仓，并通过 secret-gated 首次 commit；尚无 origin，故
  远端 push receipt 与 snapshot root 仍按设计保持红色。

生产 `.env` 已设置唯一 `OC_STORAGE_ROOT=/home/claude-user/.local/share/one-creator/storage`；Provider
target 已接管，legacy Home 原路径消失。`OC_STORAGE_SNAPSHOT_ROOT` 仍未设置，这是已接受并登记的延期项。

## 3. 阶段与依赖

```text
Kanban 拉模型（已落地，默认 Backlog，E2E 绿）
                   │
M0 契约/骨架 ──────┤
   ↓               │
M3a 最终 Work unit 接缝（已落地，物理 cutover 已完成）
   │                              ↓
   │                       legacy copy/verify + backup gate
   ├── M3b Central Desk core（可并行）
   ↓
M1 其余寻址 Facade（仍可映射 legacy）
   ↓
M2 全调用方收口 + 直拼复发门
   ↓
M3b Desk Brain/Context 接线
   ↓
M4 停写物理迁移 + Hermes provider cutover（已完成）
   ↓
M5 备份恢复演练 + 删除兼容 + canon 积分
```

每阶段独立合并、独立验收。M0/M3a/M3b-core 不移动生产 legacy 字节；M4 是唯一需要维护窗口的波次。
Kanban 正式切换只创建最终位置的新 authority，不等同于搬迁既有 OC 数据。

## 4. M0 —— Storage 模块骨架与 Layout Contract

### 4.1 新增文件

```text
storage/__init__.py
storage/README.md
storage/model.py
storage/api.py
storage/core/layout.yaml
storage/core/layout.schema.json
storage/storage-ops/validate_layout.py
storage/storage-ops/selftest_layout.py
```

### 4.2 `StoreSpec` 最小契约

`storage/model.py` 定义不可变值对象：

```python
StoreSpec(
    id, authority, medium, scope, path,
    durability, backup, normal_read,
    provider=None, secret_policy=None,
    legacy_path=None,
)

Location(
    store_id, root, path, authority, medium,
    scope, durability, backup,
)
```

`legacy_path` 是迁移期唯一兼容位：M1/M2 中 `$OC_STORAGE_ROOT` 未切时把 store id 指回今天的路径；M5
删除。它不得被业务调用方看到，也不得成为第二份 layout 文件。

### 4.3 首批 store id

```text
platform.users
platform.ownership
work.runtime-db
project.registry
project.squad
project.memory
project.intent
work.unit
ledger.audit
ledger.usage
ledger.reflux
recovery.workitem-export
recovery.record-export
desk.files
provider.hermes.home
cache.local
derived.indexes
```

### 4.4 Layout validator 必须守的红线

- id 唯一；medium/scope/durability/normal_read 闭集；
- path 必须相对 `$OC_STORAGE_ROOT`，拒绝绝对路径与 `..`；
- scope 与模板变量一致：principal store 不得漏 `{principal}`，project store 不得凭空带 user；
- provider store 必须有 provider；非 provider store 不得落 `providers/`；
- cache/projection 禁止声明 durable backup；authority 必须有恢复路线；
- `normal_read=forbidden` 的 export 不能被普通 `location(..., purpose="runtime")` 解析；
- 两个 authority store 展开后不得写同一物理根；
- secret policy 不得是普通 Git backup；
- `desk.files` 必须是 principal scope、filesystem medium、snapshot durability。

每条规则有一条定点红例，不能只跑真实 layout 的绿例。

### 4.5 公共 API

`storage/api.py` 首批只交付：

```text
root(required=False)
spec(store_id)
location(store_id, principal=None, project=None, unit=None, purpose="runtime")
collection_path(store_id, principal=None, project=None, unit=None, purpose="runtime")
provider_home(provider, instance="default")
describe(store_id)
inventory()
```

M0 不搬 `oc_store.py` 的 DB schema，不提前重构业务 store。先收地址，再收机制。

`collection_path()` 是枚举 scope 的配套门：例如 `work.unit + project` 返回该项目的 Work Unit 集合根；
调用方不得从一个样例 `Location.path` 猜 `.parent`，否则 layout 一改又会长出第二份路径协议。

### 4.6 架构登记

修改：

- `architecture/core/axes.yaml`：storage 轴的承重 module 改为顶层 `storage`（role `custody`）；
  `oc_store.py`/memory 保留为消费者说明，不再自称整根存储面；
- `architecture/materialize/compile/model.py --check` 对应派生物；
- `infra/core/components.yaml`：先声明 `storage-root`/`storage-catalog` 为 planned，不声称部署已切；
- `.gitignore`：目标根默认名（若开发 fallback 采用 `oc-storage/`）必须 ignored；生产仍要求显式 env。

### 4.7 验收

```bash
python3 storage/storage-ops/validate_layout.py
python3 storage/storage-ops/validate_layout.py --selftest
PYTHONPATH=. python3 storage/storage-ops/selftest_layout.py
python3 architecture/architecture-ops/validate_model.py
python3 architecture/materialize/compile/model.py --check
```

验收重点：同一个临时 `$OC_STORAGE_ROOT` 下，不同 principal 的 DB/Desk 地址不同；同 Project 的 Memory
地址不随 principal 变化；platform 不落任何 principal 子树；非法 slug/unit/path 不能逃根。

## 5. M1 —— Facade 接管地址，物理位置仍不动

### 5.1 先接基础机械件

修改：

| 文件 | 动作 |
|---|---|
| `brain-mcp/_repo.py` | 增加 collision-free `storage_api()` 加载入口 |
| `brain-mcp/app/wiring.py` | 注入 Storage API/Location ports，不让领域反向 import app |
| `brain-mcp/kernel/oc_store.py` | DB path 改取 `work.runtime-db`；事务/schema 行为不变 |
| `brain-mcp/kernel/home.py` | 降为 tenancy scope 兼容 wrapper，不再解析物理基础根 |
| `brain-mcp/kernel/atomic_file.py`、`oc_filelock.py` | 评估迁到 `storage/adapters`；本阶段可只复用，不做无收益 rename |

`oc_store.connect(path=...)` 的测试钉死入口可保留，但必须明确为 dependency injection/test，不成为生产
child-root 配置面。

### 5.2 接文件空间根

修改：

- `brain-mcp/domains/memory/memory_space.py` → `project.memory` / `work.unit`；
- `brain-mcp/domains/project/projects_registry.py` → `project.registry` / `project.squad`；
- `brain-mcp/domains/identity/users_store.py`、`ownership.py` → platform stores；
- `brain-mcp/domains/work/workitem_store.py`、`brain-mcp/kernel/oc_export.py` → recovery stores；
- `brain-mcp/kernel/boundary/{audit,tool_audit}.py`、`mutation_contract.py` → `ledger.audit`；
- `brain-mcp/domains/memory/reflux.py` → `ledger.reflux`；
- `team/materialize/state/oc_paths.py`、`oc_usage.py` → 公共 Storage API，不再自行 glob Home；
- `context/workitem/materialize/create-context.py` → `work.unit`。

M1 运行结果仍应落今天的 legacy 位置，证明“地址入口替换”和“搬字节”是两个可单独验证的动作。

### 5.3 回归

```bash
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_home.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_memory.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_memory_center.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_ownership.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_workitem_api.py
bash brain-mcp/run-selftests.sh
```

增加一条 legacy parity fixture：Facade 改造前后的所有 store id 解析到逐字相同路径；缺一项即 M1 未完成。

## 6. M2 —— 全调用方收口与复发门

### 6.1 扫描范围

覆盖生产 Python、Shell、Workflow YAML、compose 与 generator。每个 `HERMES_HOME` 命中必须归类：

- **保留**：Hermes CLI/config/cron/session/provider adapter 确实需要上游 Home；
- **替换**：OC DB、Memory、Project、Platform、Ledger、Export、Desk；
- **测试/迁移**：显式 fixture 或 legacy importer。

### 6.2 新增结构闸

新增 `storage/storage-ops/check_path_boundary.py`：

- deny：OC-owned 模块直接读取 `OC_STORAGE_ROOT`/`HERMES_HOME` 后拼业务子路径；
- allow：`storage/`、Hermes provider adapter、compose 接线、迁移工具、测试 fixture；
- deny：生产代码读取 `durable/git/exports`；
- deny：绝对 `hermes-home` fallback；
- deny：新增 `OC_*_ROOT/HOME/PATH` 生产 override，白名单只留 secret/config 与测试钉死参数；
- 输出命中 `file:line + rule + owner`，不能只报总数。

闸接入 `.github/workflows/` 与 `brain-mcp/run-selftests.sh`。必须有红例证明：把一处
`os.path.join(os.environ["HERMES_HOME"], "memory")` 放进 OC-owned fixture 会红；放在显式
`provider_home.py` 合法位置会绿。

### 6.3 M2 完成门

```bash
python3 storage/storage-ops/check_path_boundary.py
python3 storage/storage-ops/check_path_boundary.py --selftest
rg -n 'OC_(DB_HOME|MEMORY_ROOT|PROJECTS_ROOT|PLATFORM_ROOT|WORKITEM_ROOT|HERMES_HOME)' \
  brain-mcp context project team workflows tools
```

最后一条允许测试/迁移命中，但每个生产命中必须有清单解释；不能把 grep 零命中当作唯一正确答案。

## 7. M3 —— 最终 Work Unit 与 Central Desk

M3 拆成两个可独立验收的波次：**M3a 是 Kanban 生产切换前置**；**M3b 是 Desk**，其中 filesystem
core 可与 Kanban 收尾并行，Brain/Context 接线要等其 S8 稳定后合并。

### 7.0 M3a —— 最终 Work Unit 地址

`storage.location("work.unit", project=..., unit=...)` 必须返回：

```text
$OC_STORAGE_ROOT/durable/git/projects/<project>/work/<unit>/
```

Context/Memory API 的 `work://` ref 维持不变。Backlog 只经现有 `unit_dir` 注入端口取得地址，不直接
import Storage；组装层最终把该端口接到 `storage.location("work.unit", ...)`。在 Kanban session 仍修改
`wiring.py` 时，本计划只交付 Location 契约和定点自测，不抢写接线文件。

### 7.1 Desk filesystem primitives

新增：

```text
storage/desk.py
storage/adapters/filesystem.py
storage/storage-ops/selftest_desk.py
```

实现顺序：

1. `normalize_relative_path()`：NFC、分段白名单、拒绝绝对/`.`/`..`/NUL；
2. `resolve_beneath()`：`realpath`/`Path.resolve` 后 relative-to root，符号链接逃逸红；
3. `stat/list/read`：稳定排序、mime/size/mtime/etag，读带 byte budget 和 truncated 披露；
4. `write`：temp + flush + fsync + replace，带 expected etag；
5. `mkdir/move`：同 owner Desk 内操作，目标冲突显式返回；
6. `trash/restore`：回收站元数据记录原 ref、owner、删除时间、etag；普通面无永久删除；
7. quota/free-space guard：写前检查，超限响亮失败；
8. audit envelope：principal、hand、op、ref、bytes、outcome；不记录文件正文。

Desk 首版不做：共享 ACL、离线双向 sync、多人协同编辑、内容理解/自动归档、对象存储兼容层。

### 7.2 Brain MCP 面

新增：

```text
brain-mcp/app/desk_api.py
brain-mcp/app/desk_resources.py
brain-mcp/tests/selftest_desk_api.py
brain-mcp/tests/selftest_desk_resources.py
```

并修改：

- `brain-mcp/server.py`：注册 `desk_list/stat/read/write/mkdir/move/trash/restore`；
- `brain-mcp/app/wiring.py`：principal 与 Storage Desk port 接线；
- `context/core/vocabulary.yaml`、`context/manager.py`：登记 `desk` scheme/Resource Template；
- `context/core/carriers.yaml`：增加 principal subject、filesystem medium、flowed exposure 的
  `central-desk` carrier；
- `brain-mcp/app/context_resources.py`、`context_resources_api.py`：增加 `desk://{principal}/{path}`，
  owner 不匹配与不存在同貌；
- persona/surface 清单：Desk 读写只按认证 principal 收窄，不按 Hand 能力差异分级。

写 mutation 的 `principal` 只能来自 `principal_ctx`。请求里即使带 owner 字段也要被 unknown/forbidden
field 闸拒绝，不能“忽略后照写”。

### 7.3 Desk 验收矩阵

| 场景 | 断言 |
|---|---|
| 两只 Hand 同 principal | 读到同一文件与 etag |
| 不同 principal | 地址不同；无权与不存在同貌 |
| 两只 Hand 带同一旧 etag 覆盖 | 恰好一个成功，另一个 conflict |
| `../`、绝对路径、symlink escape | 全部拒绝，根外零字节变化 |
| 半截写/进程崩溃 | 原文件或新文件完整存在，不出现半文件 |
| trash/restore | 可恢复到原 ref；冲突时不覆盖现文件 |
| 超 quota/磁盘 guard | 写前失败；既有文件不变 |
| 大文件 MCP read | 只回 metadata/截断披露，不灌满 context |
| 本地 cache 删除 | 中心 truth 不受影响 |

### 7.4 M3 验收

```bash
PYTHONPATH=. python3 storage/storage-ops/selftest_desk.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_desk_api.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_desk_resources.py
python3 context/ops/validate_carriers.py
bash brain-mcp/run-selftests.sh
```

M3 后才解除 Backlog S4 的前置阻塞。

## 8. M4 —— 物理迁移与部署切换

### 8.1 迁移器

新增 `storage/storage-ops/migrate_legacy.py`，必须支持：

```text
--inventory     只盘点
--dry-run       输出逐项 source → target，不写盘
--copy          复制，不删除 source
--final-copy    停写窗口原子刷新 pre-copy（scope 未激活 + 必须同时 --verify）
--adopt         Provider 专用：停写后同文件系统 rename 接管，payload 零复制
--verify        hash + schema + DB semantic check
--cutover-check 判断是否满足切根条件，不改 compose
```

不提供“一条命令直接搬完并删旧根”。删除永远是观察期后的独立人工动作。

当前已落第一条生产切片：`migrate_legacy.py` 覆盖 legacy Memory + Work Unit，能把混住的
`memory/<project>/{*.md,wi_*}` 确定性分流到 `project.memory` / `work.unit`，逐文件 hash、保留空目录、
拒绝 symlink/歧义目录/不同内容覆盖，并在显式 `--verify --activate` 后写 activation manifest。
`--cutover-check` 会重算源摘要并要求 manifest 一致；配套 `migrate_core.py` 已覆盖 DB/platform/project/
ledger/recovery export，Hermes provider Home 仍是独立迁移 scope。两份报告分别固定为 `memory-work` 与
`oc-core`，任一份都不能单独误读成整实例迁移完成。

pre-copy 之后源端继续写入是正常状态，不能把第一次 copy 的字节当最终快照。两个迁移器现均提供
`--final-copy --verify`：只在对应 scope **尚未激活**时原子替换内容不同的预拷贝文件/SQLite snapshot，
逐文件重算源 hash，DB 通过 SQLite backup API 包含 WAL；复制中源变化、scope 已激活、目标 symlink 或
未同时验证都会 fail-closed。Memory 切片同时覆盖原生 `memories/{MEMORY.md,USER.md}`，并把已退役
Work Unit 从 `memory/<project>/_archive/<unit>` 保持到最终 `work/_archive/<unit>`。

第三个迁移器 `migrate_provider.py` 已把 Hermes Home 作为**不解释内部 schema 的 provider authority**
迁入 Catalog 的 `providers/hermes/home`：保留普通文件、目录 mode 与 symlink text，单独验证
`config.yaml`、`SOUL.md`、cron/memories/profiles/sessions 以及 `state.db` integrity。OC-owned
platform/project/memory/audit/resource、已退役 Kanban、旧 `.git` transport 与 rebuildable cache 不会搭车
回到 provider；`.env`/凭证等 provider-private secret 可在本机受管位置原样存在，但不进入普通备份。
目标出现源端没有的 stale byte 时只报错、不自动删除。

核心机根分区当前仅约 5.0 GiB 可用，而 legacy Hermes Home 约 6.3 GiB，故 Provider 的双份 pre-copy
在物理上不成立。迁移器已提供受闸的 `--adopt --source-stopped --verify`：先重算完整 inventory/contract，
要求 source 在 Storage 根外、provider target 与 `recovery.legacy-provider` 均不存在且三者同一文件系统；
随后用 root rename 保持 inode，把 OC-owned/retired/cache 顶层项逐个 rename 到 recovery quarantine，写入
不含正文/secret 的 adoption journal，再做 target hash 与 Hermes contract 复验。中途失败会尝试原路径
回滚；成功报告固定 `payload_bytes_copied=0`。这只解决空间与 custody transfer，**不代替停写、备份或
生产 cutover 批准**。

观察期反向路径也已落成：`--rollback-adopt --source-stopped` 只接受原 adoption journal 精确记录的
source/target/quarantine，要求当前 Provider 全量摘要未漂移、隔离区没有多余/缺失项，并用反向 rename
恢复原 Home 与排除项、保持 inode 和零 payload copy。成功后 `provider-hermes` activation 不删除历史，
而是原子改成 `revoked`；任何后续 `--cutover-check` 必须转红。Provider 已产生新写时它会拒绝物理回滚，
必须先按正式 exporter/snapshot 保存新状态，不能覆盖旧根。

此外已新增 `backup_git.py`：新 `durable/git` 使用**单向离机 replica**，不对活 authority 做
`pull --rebase`；它在 commit 前扫 secret，远端分叉时 fail-closed，push 后再次核对远端 ref。远端仓与
cron 尚未配置，故这里只是机制完成，不是生产备份完成。每次 push 只有在 `ls-remote` 证明远端 ref
等于本地 HEAD 后才原子更新 `.git/oc-storage-last-push.json`；统一 Doctor 校验回执 HEAD/branch 与年龄，
不会把远端失联后残留的本地 tracking ref 长期当成绿色备份。

### 8.2 逐项迁移矩阵

| legacy | target | 方法 | 验证 |
|---|---|---|---|
| `hermes-home/oc.db` | `state/tenants/<p>/oc.db` | 停写 + WAL checkpoint + SQLite backup/VACUUM INTO | integrity + user_version + 每表行数 + 状态 hash |
| `hermes-home/memory/<project>` | `durable/git/projects/<project>/{memory,work}` | 按 unit/project 分类复制，保留 `work/_archive` | ref resolve + 文件/空目录 hash + Memory selftest |
| `hermes-home/memories/{MEMORY.md,USER.md}` | `durable/git/global/memory` | 只迁 OC curated global Memory；runlog/record 不混入 | 文件 hash + Global Memory read |
| `hermes-home/projects/<slug>/project.yaml` | `durable/git/projects/<slug>/project.yaml` | 原子复制 | registry list/slug/local_workdir |
| `.../squad.yaml` | 同 project 根 | 原子复制 | squad round-trip |
| `hermes-home/_platform` | `durable/git/platform` | 保 mode、原子复制 | users/ownership schema + outside-tenant assertion |
| `hermes-home/audit` | `durable/git/ledgers/audit` | append ledger copy | 行数/hash/末序 |
| usage/reflux | `durable/git/ledgers/{usage,reflux}` | append ledger copy | 聚合结果 parity |
| WorkItem/Record exports | `durable/git/exports` | 重跑 exporter，不拿旧副本当 truth | export→import 状态 hash |
| Project Intent future store | `durable/git/projects/<slug>/intent` | 若未启用则只建父目录契约，不造空 truth | provider fail-closed/round-trip |
| 剩余纯 Hermes Home | `providers/hermes/home` | 空间足则 final-copy；本机用同盘 adoption 保持 inode | 全量 hash + Hermes config/cron/session contract smoke |
| Provider 排除项 | `recovery/legacy/providers/hermes` | adoption 时同盘 rename 隔离、观察期禁止普通读/备份 | journal + 排除项存在性；观察期后人工裁决 |

`memory/<project>/<unit>` 分流到新 `work/<unit>` 时，要先识别 unit 正则再移动；不认识的目录 fail closed
进入迁移报告，不能猜它是 project memory 或 Work unit。

### 8.3 停写窗口

次序固定：

1. 禁止外部入口接新写，记录维护开始；
2. 停 Hermes Agent/WebUI、Brain MCP 两实例、Runner、usage/reflux/backup/housekeeping host cron；
3. 确认没有打开 legacy DB/文件的生产进程；
4. DB checkpoint/备份，对 Memory/Core 跑 `--final-copy --verify`；
5. 用 `backup_snapshot.py --legacy-provider-home <legacy> --source-stopped` 对 Provider 创建停写白名单
   snapshot，再跑 `--adopt --source-stopped --verify --activate`；
6. 设置 `.env`/compose 的 `OC_STORAGE_ROOT`，把 `HERMES_HOME` 指 provider home；
7. `docker compose config` 检查全部 mount；
8. 先起 Storage/Brain，跑读写 smoke；再起 Hermes provider；最后恢复 cron/外部入口；
9. Memory/Core legacy 根 chmod/read-only；Provider 排除项保留在 recovery quarantine，禁止继续产生新写；
10. 记录切换时刻与新旧状态 hash。

### 8.4 部署文件

至少修改：

- `docker-compose.yml`：所有需 OC 数据的服务挂 `$OC_STORAGE_ROOT` 对应子树；Hermes 只挂
  `providers/hermes/home` 为其 `HERMES_HOME`；
- `.env.example`：新增 `OC_STORAGE_ROOT`，删除生产 child-root 示例；
- `.gitignore`：本地 target 根 ignored；
- `infra/core/components.yaml`、`infra/core/hands.yaml`：recovery/data 描述、doctor 与 provider 身份；
- `brain-mcp/tests/selftest_mounts.py`：从“共享 hermes-home”改为“OC storage + provider home”矩阵；
- `infra/infra-ops/doctor.py`：storage root/layout、DB、Desk snapshot、provider home、backup age；
- team/cron/workflow 部署脚本：OC ledger 走 Storage，Hermes script/cron 仍走 provider home。

### 8.5 切换 smoke

```bash
docker compose config
python3 brain-mcp/tests/selftest_mounts.py
python3 storage/storage-ops/doctor.py
bash brain-mcp/run-selftests.sh
python3 infra/infra-ops/doctor.py
```

在线 smoke 必须覆盖：WorkItem create/read、lease claim/reclaim、Memory read/write、Project/squad、Desk
write/read/trash/restore、cron list/trigger、Hermes 外部事件、Cockpit snapshot。

### 8.6 回滚

观察期内回滚只做：停新栈 → 对新 DB/Desk/文本做增量导出 → 验证没有只存在新根而未保存的 authority →
Provider 无漂移时执行 `--rollback-adopt --source-stopped` → 把 env/mount 切回 legacy → 起旧栈。
**不能在新旧两边同时开写。**

如果新根已经产生业务写，回滚前必须走正式反向 importer；禁止用 `cp` 覆盖旧 DB/目录来“快速恢复”。

## 9. M5 —— 备份、恢复、清理与 Canon 积分

### 9.1 三条备份通道

| 通道 | 内容 | 恢复判据 |
|---|---|---|
| Git 文本 | Project Memory/Backlog/Intent/registry/platform/ledgers/DB exports | clone + schema + import hash |
| Desk snapshot | `durable/desks/<principal>` | 单文件/整 Desk restore + checksum |
| Hermes provider backup | config/cron/private memory 等白名单 | 空 Home 恢复 + Hermes contract smoke |

Secret 使用独立凭证恢复 runbook，不进入任一通用备份。`profiles`/indexes/cache 等可重建项由 materializer
恢复，不混进 authority restore。

机制面已落 `backup_snapshot.py`：Snapshot 是可检查的 `snapshot.json + payload/`，manifest 对 entry
type/mode/hash/link text 做内容寻址，创建后立即复验，restore 只接受不存在的空目标。Desk 在共享写锁下
连同 trash metadata 整体快照、排除 runtime lock；provider 必须显式声明已停写，只备
config/SOUL/cron jobs/private Memory/scripts/skills/plugins/workflows，并为空 profiles/sessions 保留 contract
shape。secret 文件名、private key、常见 token 与 literal secret field 在写出 snapshot 前 fail-closed。
manifest 本身还校验 canonical path、唯一/排序、聚合计数与父子 tree shape；mode 漂移、symlink 下伪造
子项、未登记 payload 与 hash 篡改均会阻断 verify/restore。
这证明**代码机制与临时空根恢复**；生产离机目标、保留周期与凭证独立恢复仍是 cutover gate。
快照输出若位于 `$OC_STORAGE_ROOT` 内会被拒绝；Provider adoption 前允许显式选择根外 legacy Home，但
仍必须满足停写声明与同一 contract/secret scan。

### 9.2 空机恢复演练

在临时空根完成：

1. 初始化 layout；
2. clone Git 文本备份；
3. 从 exports 重建 `oc.db`；
4. 恢复一份 Desk snapshot；
5. 恢复 Hermes provider 白名单；
6. 重建 indexes/profiles/cache；
7. 跑 Storage/Brain/Hermes smoke；
8. 比对 Project/WorkItem/Record/Memory/Desk/cron 语义 hash。

演练失败视为迁移未完成，即使线上已经运行。

### 9.3 Provider 删除演练

停止 Hermes 并把 `providers/hermes` 临时移出根：

- 必须仍能：读写 WorkItem、Backlog、Memory、Project Intent、Desk、platform；Cockpit 展示业务状态；
- 必须显式不可用：Hermes 外部入口、Hermes cron、Hermes 私有 memories/sessions；
- 任何 OC 业务资源返回 not-found 都是边界违规，不接受“恢复 Hermes 就好了”。

### 9.4 清理

观察期与两次备份成功后：

- 删除 `legacy_path` 与 legacy resolver；
- 删除旧 `OC_*_ROOT/HOME/PATH` 生产 override；
- 删除旧 `hermes-home` 或移入可恢复归档后再删，不留永久 symlink；
- Provider 观察期结束并完成两次恢复演练后，再单独裁决并清理 `recovery.legacy-provider` 隔离内容；
- 移除旧 compose mounts、cron 参数、README/runbook；
- 用 `rg` 证明 OC-owned 代码只剩 Storage API；
- 对 materialized/cache 目录跑重建，证明没有把旧字节当隐藏前置。

### 9.5 Canon 积分

同一批更新：

- `docs/design/storage-plane.md`：吸收 `storage-custody.md`，成为新 current；
- `docs/design/storage-custody.md`：删除或搬 research，不与 canon 双活；
- `docs/design/brain-home.md`：改成 managed Hermes provider home；
- `docs/design/repo-topology.md`：重画 Git/Desk snapshot/provider backup 三通道；
- `docs/design/runtime-storage-plane.md`：DB 根与恢复路径；
- `docs/design/memory-plane.md`、`tenancy.md`、`workitem-execution.md`：新路径/Backlog authority；
- `README.md`、`docs/README.md`、Infra/Team runbook：删“大脑之家承载 OC 数据”的旧表述；
- Semantic Catalog/Cockpit：Hermes 从 brain/kanban authority 改 resident provider/Hand，增加 Storage 与 Desk 概念。

生成并校验所有索引，禁止只改 design 不改其消费者文档。

## 10. 风险登记

| 风险 | 触发 | 缓解 |
|---|---|---|
| 迁移后仍有人写旧根 | 漏停 cron/容器/脚本 | 进程清单 + 旧根只读 + 写审计 |
| SQLite copy 遗漏 WAL | 直接复制热 DB | 停写 + checkpoint + SQLite backup API + integrity |
| Desk 成垃圾场 | 无 owner/quota/生命周期 | principal scope + quota + inventory + trash；不做自动分类 |
| Desk 被当 secret 仓 | 外部附件/配置混入 token | deny 规则 + secret scan + backup 出境闸 |
| Desk 大文件拖垮 Git/MCP | 把任意文件提交 Git/塞上下文 | snapshot 通道；MCP budget/stream handle |
| `storage/` 变母域 | 业务校验/状态机被搬进去 | 结构闸：只收 custody mechanics；领域 store 保留语义 |
| 一个根误导成一种 scope | 按 user 切 Project Memory | layout schema 对 scope/template 做硬校验 |
| Provider 物理纳管变语义吞并 | OC 解析 Hermes 内部 DB/config | provider adapter 单门 + contract test，不复制 schema |
| Backlog 落旧路径 | S4 早于 Storage M3 | 明确依赖门；BACKLOG_CWD 只从 `work.unit` Location 来 |
| 备份看似成功但不能恢复 | 只看 git push/快照 exit 0 | 空机语义 restore drill 是完成门 |

## 11. 明确不做

- 不在本计划重写 WorkItem/Project/Memory 的业务模型；
- 不把所有数据塞进一张 DB；
- 不把业务声明搬进 `storage/`；
- 不给 Desk 首版做共享 ACL、自动分类、全文理解或离线双向同步；
- 不 fork Backlog/Hermes；
- 不用永久软链维持旧 `hermes-home`；
- 不因“都在一个根”把 Notebook、项目 repo 或远端 Hand 本地状态吞进中心；
- 旧 OC 业务 authority 可按 fresh 决策删除；Hermes Provider 启动资产必须先在新 Home 通过 contract/smoke。

## 12. 最终验收清单

- [x] `storage/` 模块、layout schema、validator 与红绿例落地；
- [x] Storage 轴只认顶层 custody 模块，不把它登记成业务公民；
- [x] 所有 OC-owned 地址调用方走 Storage API，path-boundary 闸零违规；
- [x] 直拼/normal-read-export 复发门进 CI；
- [x] Central Desk 全 API、CAS、trash、quota、path escape、审计通过；
- [x] `desk://` Context Resource 与 principal 隔离通过；
- [x] Backlog S4 使用最终 `work.unit` 地址；
- [x] WorkItem/Context/Backlog 统一二段 board 身份，root binding/planner/workflow 选测入闸转绿；
- [x] OC authority 在 `$OC_STORAGE_ROOT` fresh 初始化并写 activation evidence（不迁旧业务数据）；
- [x] Hermes Home 变成 `providers/hermes/home` 且原生 contract 通过；
- [x] Provider 零复制 adoption、quarantine 与重复 cutover-check 机制通过；
- [ ] Git、Desk snapshot、provider 三条异机备份接线与空机恢复（已延期 TODO，不阻塞首切）；
- [ ] Provider 删除演练通过；
- [ ] legacy path/override/symlink/双写全部删除；
- [x] canonical design、ADR index、design index、Semantic/Infra/README 全部对齐；
- [x] 代码级 Brain/Context/Architecture/Infra/Storage 校验与自检全绿；
- [ ] 生产 Storage Doctor 的 activation/异机 Git/snapshot 回执与现役关键组件全绿。

### 12.1 2026-08-12 现场门禁证据

- `storage/storage-ops/run-selftests.sh` 全绿：Catalog、Central Desk、core/legacy/provider
  迁移、零复制 adoption/rollback、Git 与 snapshot 恢复、统一 Doctor 均通过；
- `brain-mcp/run-selftests.sh` 全绿，Storage path boundary 为 `0 denied`；
- ADR/doc lifecycle、Architecture、Context、Infra、Semantic、Workflow 静态校验与
  `docker compose config` 全绿；
- Workflow 旧 Hermes 集成脚本已删除；`selftest_workflow_workitem.py` 为 `14/14`，新的
  `selftest_workflow_graph.py` 为 `8/8`，均纳入 Brain runner 与 Workflow CI；
- `selftest_backlog_seam.py` 用真实 Backlog CLI 在 Storage `work.unit` 上通过 19 项，包括首张 root
  自动初始化与 plan DAG/root 汇点；`selftest_extend_plan.py` 真实 CLI 10/10；
- `selftest_workflow_storage_e2e.py` 通过真实 WorkItem citizen/root saga、Storage unit、Backlog DAG 与
  同 run-id 幂等重试全链（无 Backlog binary 的 CI 明确 skip，不伪造传输层）；
- 生产目标 `/home/claude-user/.local/share/one-creator/storage` 已 fresh 初始化：`memory-work`、`oc-core`、
  `provider-hermes` 三个 scope 均为 verified；`founder` SQLite schema v2、integrity `ok`，Desk 为 `0700`；
- Hermes legacy Home 经同盘 rename 接管 44,045 files / 124 symlinks / 8,976 directories，复制字节为 0；
  原生 contract 与即时 cutover-check 通过，28 类旧 OC/Kanban/cache 排除物进入 recovery quarantine；
- 真实生产 smoke 创建 `workitem://one-creator/wi_54e4fc8221575d9eb3e9e3f3abee05a7`，严格绑定
  `work://one-creator/wi_54e4fc8221575d9eb3e9e3f3abee05a7-workflow-storage-cutover-smoke` 与同 unit
  `kanban://`，Backlog 真实生成 root + 2 个 task，第二次同 run-id 幂等命中；
- Brain 8932/8933 `/cockpit/health`、Hermes 8643 `/health`、WebUI 跨容器 health 均绿，现役容器只挂
  Storage 根或 provider 子树，不再挂 legacy Home；
- 非 backup Doctor 为 `ok=true`、零 error；durable Git 无异机 remote/verified receipt，且未配置离根
  snapshot，故严格 `--require-backups` 仍按 deferred 决定保持红色，不能宣称已有灾备。
