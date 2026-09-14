# storage — OC 数据托管底座

> **local-implemented / production-blocked（2026-09-11）**：P0–P5/O1 已有本地实现；
> 当前全量验收记录与生产未满足项统一见[最终状态](../docs/evidence/oc-owned-storage-final-status-2026-09-10.md)。
> 未迁移生产、未部署；下方 Provider 旧运维能力不是本期执行授权。

## OC 自有 SQL / Files 当前入口

- [StorageRuntime](runtime.py) 冷装配 Catalog、[SQLiteFactory/UoW](relational.py)、[FileStore](files.py)。
  生产由 [bootstrap](../oc_app/bootstrap/storage.py) 显式解析一次并注册 owner schema；15 个原 SQL Repo 共用机制。
- SQL 要求 **Python >=3.12 + SQLite setconfig/getconfig/NO_CKPT_ON_CLOSE**；不支持时打开 DB 前拒绝。
  主包声明同步为 >=3.12，添加实际使用的 jsonschema；不改变 vendored Contexture 的 >=3.11 支持范围。
  OC 与 Automation 的 3.12 镜像声明不是实测镜像证据，生产必须核验其 SQLite 编译能力。
- 当前 21 migrations / 51 owner 表 + 独立 migration ledger；历史 20 条 SQL/checksum 未重写，Account recovery 以 `account.v2` 追加。
  Account/Schedule/Team/Usage 逐 owner 表单主，schema init/upgrade 不隐式导入或激活。
- [owner_storage](../oc_app/hosts/cli/owner_storage.py)：plan/apply/verify/activate；
  [storage_sql](../oc_app/hosts/cli/storage_sql.py)：init/upgrade/check/activate/checkpoint。
  `object-db` Catalog scope、四 owner active marker、`context-files` 文件激活分别验证。
- [layout](core/layout.yaml) 保留 32 个 ID/地址和 provider 声明；旧 Account/Schedule/Usage/suggestions/Project docs
  改为 recovery、禁止 normal read。`team.operations` 正常用途仅 SQL taskset 单向导出；历史兄弟文件仍需保留/导入，
  **不能据 derived 分类清空整个目录**。SQL owner 使用现有 `oc.object-db`，不新建同路径 Catalog 别名。
- 分类修正没有修改任何已有 activation/source digest，也没有替生产新 scope 授权。
  v2 历史 scope 仍按原合同读取；这不证明旧 layout、旧 JSON 或旧 binary 自动兼容新 SQL 路由。
  v1 仍要求原显式升级；新 owner/文件切换必须重核数据并独立激活。
- Project/Workspace 同一 Desk 高层 quota/trash/CAS/actor 政策；ContextTree/Memory/Notebook 保留文本与 native 语义。
  原子文件机制转发及零消费者 atomic_file 残留已删除，已消费的 Team SQL aliases、Account/Schedule facade 不误删。

## 统一本地验收

完整入口：[verify_owned_storage.py](storage-ops/verify_owned_storage.py)，`--help` / `--list` 可查看参数与去重清单。
默认 full；显式提供已准备的 `--python312`、`--python311`、`--compat-deps`，不会联网下载或静默跳过兼容门。
快速结构层使用 `--tier quick`，**不能代替最终 full**。全量展开全部 Storage selftests、SQL/file/TeamUsage、
P4、Account HTTP、Ops 新旧套件；同一 argv 仅运行一次，保留所属组，避免 file→SQL 嵌套重复。
每项即时输出并保留 /tmp 日志；失败停止且保留退出码。整轮前后包含未跟踪源码/测试/声明的 hash+metadata，
任何变化则 `invalid`，不是通过。子进程全部 wait/reap 后才生成 summary；禁止测试期间编辑。
使用临时 HOME/配置/DB/树、本地回环 HTTP 和临时 GPG/file Git；不使用真实 secret/远端。
该入口不是全仓 E2E、生产挂载、镜像、远端或 observability 认证。

单一静态门：[check_owned_boundary.py](storage-ops/check_owned_boundary.py)，
[精确例外](storage-ops/owned-boundary-exceptions.json) 和 [mutation tests](storage-ops/selftest_owned_boundary.py)。
检查别名 connect、执行型 PRAGMA/DDL、旧 mechanics、ambient root、直接文件写和 Storage 反向 import。
允许未执行 owner schema 常量、SQL 逐记录 payload；受控恢复/显式 import/fixture 以路径+symbol+AST+次数登记。
新增调用或复制到新函数不会继承例外，过期例外也失败。Provider 源码不扫描；既有 admin probe 明确列出，不能扩展到业务。
这是有限静态审查门，不是任意动态 Python 的安全沙箱；原 pathguard 的 18 项历史问题未批量 allowlist。

`storage/` 只回答：字节住哪、用什么介质、如何安全读写、如何备份与恢复。业务对象的字段、状态机、
可见性和业务校验仍归各领域所有。决策见 ADR 0113，当前设计见
`docs/design/60-data/storage.md`。

公共调用只从 `storage` 或 `storage.api` 进入：

```python
from storage import collection_path, location

memory = location("project.memory", project="one-creator")
projects_root = collection_path("project.memory")
print(memory.path, projects_root)
```

Catalog layout v2 将三个正交问题分开声明：

- `backend`: kind / format / versioning；
- `custody`: authority 或 recovery/cache/derived 角色、durability、normal-read、secret policy；
- `recovery`: strategy 与恢复策略。

v2 的既有 store id 和物理 path 保持不变；新增 Provider 以独立 store 追加，不改写旧地址。已有 v1 activation 必须由管理员显式运行
`storage/storage-ops/upgrade_activation.py`，携带复核过的 v1 layout digest；runtime 不会静默升级证据。

生产只配置一个根：`OC_STORAGE_ROOT`。未配置时，开发环境解析到仓内被忽略的 `oc-storage/`，但 API
不会仅因解析地址就创建目录。需要强制显式配置时调用 `root(required=True)`。

不变量：

- 业务代码不得读取 `OC_STORAGE_ROOT` 后自行拼子路径；
- 需要枚举 scope 实例时用 `collection_path()`，不得从某个 Location 猜 `.parent`；
- `Location` 是一次调用内的类型化地址，领域 ref 不保存绝对路径；
- recovery export 的 `normal_read=forbidden`，普通运行目的无法解析；
- Hermes provider Home 只能经 `provider_home()` 解析；其他 Provider store 只能用
  `location(..., purpose="provider")` 显式解析；
- Omnigent 的 PostgreSQL、artifact 与 immutable AgentSpec revision 分属
  `provider.omnigent.postgres`、`provider.omnigent.data`、`provider.omnigent.agents` 三个 custody；
  AgentSpec 目录不得由普通业务逻辑直接拼接或读取；
- Layout 的每条规则都有红例，`validate_layout.py --selftest` 是结构闸。
- Cockpit 只读 `derived/indexes/storage-health.json` safe receipt；请求路径不得运行 Doctor、Git/SQLite probe
  或递归 Desk hash。收据由 `refresh_health.py` 显式刷新，无可靠信号时标 `available: false`。

验证：

```bash
bash storage/storage-ops/run-selftests.sh
```

迁移器按 authority scope 分开执行，普通 `--copy` 是不覆盖的在线 pre-copy；停写窗口使用
`--final-copy --verify` 原子收敛，然后才允许 `--activate --cutover-check`。若 legacy Provider 大于
可用空间，`migrate_provider.py --adopt --source-stopped --verify` 可在同一文件系统用 rename 零复制
接管；排除项进入 Catalog 的 `recovery.legacy-provider` 隔离区，目标/隔离区非空或跨文件系统都会拒绝：

```bash
python3 storage/storage-ops/migrate_provider.py --help  # Hermes 原生 provider Home
```

观察期物理回滚使用同一 journal：`migrate_provider.py --rollback-adopt --source-stopped`。它要求 Provider
自 adoption 后未发生 hash 漂移，零复制恢复原 legacy Home 与全部隔离项，并把 provider activation 留痕
改为 `revoked`；不能与运行中的新旧栈并发执行。

Provider 排除既支持顶层 OC/retired/cache，也支持必须保留父级登录配置时的精确 nested cache。目前声明
`claude-code/plugins/cache`、`home/.cache`、`home/.npm`；排除物一律 quarantine，不在迁移中删除。

三条备份通道彼此独立：`backup_git.py` 负责 durable Git 的单向远端副本，`backup_snapshot.py`
负责 Desk 全量 snapshot 与 Hermes provider 白名单 snapshot。Snapshot 是 `snapshot.json + payload/`
的可检查格式，创建后立即 checksum，自带空根 restore；普通通道发现 secret 文件名/内容即拒绝。Provider
adoption 前可在停写窗口用 `--legacy-provider-home <absolute-path> --source-stopped` 建同一白名单快照。
Git push 只有在 `ls-remote` 确认远端 ref 等于本地 HEAD 后才更新 `.git` 内的验证回执；Doctor 同时检查
回执 HEAD/branch 与年龄，不把陈旧的本地 remote-tracking ref 当成近期离机备份。

```bash
python3 storage/storage-ops/backup_git.py --help
python3 storage/storage-ops/backup_snapshot.py --help
python3 storage/storage-ops/doctor.py --help
python3 storage/storage-ops/refresh_health.py --help
```

严格 custody gate 使用 `doctor.py --require-activation --require-backups`。它只证明地址、迁移证据、
数据库、Provider contract 与三条备份健康，不替业务域证明“新地址上的业务主路可用”。
Project/Goal/Memory 等业务对象只保存逻辑引用；Kanboard Task、Prefect flow 和
Omnigent Session 的正文与运行状态分别留在各自 authority，不在 Storage 复制第二份。
Snapshot 目标必须独立于 `OC_STORAGE_ROOT`，通过 `OC_STORAGE_SNAPSHOT_ROOT` 或
`--snapshot-root` 明确配置。

## OC owner backup 与 O1 调用边界

[owned_backup.py](owned_backup.py) 与 [backup_oc_owned.py](storage-ops/backup_oc_owned.py)
继续拥有 OC sources、bundle 格式及本地 backup/verify/restore；
[recovery.json](storage-ops/recovery.json) 只声明受信任 owner 入口，由现有环境 oc-app unit 引用。
[Ops recovery](../ops/recovery/README.md) 负责审批/调用/超时/receipt、独立私有 Git 密文发布，
不把 live durable Git 当恢复包，不改 provider DB 或业务 SQL schema。

[recovery_locks.py](recovery_locks.py) 将现有 schema `.migration.lock` 提取为安全、有界的公共维护锁；
owner import apply/activate 与其共锁。Ops 对 DB 取同锁，对树取现有 FileStore write.lock。
这些锁不是所有 live writers 的停写机制；原生正文/普通 SQL 写入仍要求人工 source-stopped 窗口。
source tree 必须选 owner lock root，不能随意把子树换成另一把锁。单独调用旧 owner CLI 不自动取得
Ops 多资源协调锁，生产统一从 Ops 受控入口调用。P0/P4 的生产只读认证/恢复门仍 blocked。

## P5 普通文件只读合同

[FileStore](files.py) 的共享读锁只以 `O_RDONLY | O_NOFOLLOW` 打开预置的
`.oc-storage/write.lock` 并取 `LOCK_SH`，不 mkdir、不创建锁、不要求可写 mount。
安装/import/首次写入生命周期须先调用 `FileStore.initialize()` 或正常 writer；
不能在读请求中补初始化。根不存在仍是 `FileNotFoundError`（Context list 保持空树）；
已存在根缺锁为明确 `FileLockUnavailable`，不是静默无锁读或空数据。
已有预置锁的空树正常返回空列表。不得删除/替换锁；读写必须共享 owner lock_root，
native 编辑器不遵守 flock 的边界不变。新部署需先完成显式 writer 初始化，再只读挂载。

Desk restore 使用 Linux `renameat2(RENAME_NOREPLACE)` 支持文件/目录，竞态目标出现即冲突，
保留 trash payload 和原 receipt。FileStore move 仍是 link/unlink 两阶段，**双名不是失败设计**；
`FileDurabilityError.committed` 和 `reconciliation` 标明 source/target/原 inode，调用者应读两名
核对而非盲重试，不自动清理或覆盖目标。审查与测试见
[P5 File/Usage/Ops 证据](../docs/evidence/oc-owned-storage-final-files-ops-review-2026-09-10.md)。
