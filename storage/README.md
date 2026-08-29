# storage — OC 数据托管底座

`storage/` 只回答：字节住哪、用什么介质、如何安全读写、如何备份与恢复。业务对象的字段、状态机、
可见性和业务校验仍归各领域所有。决策见 ADR 0113，当前设计见
`docs/design/60-data/storage.md`。

公共调用只从 `storage` 或 `storage.api` 进入：

```python
from storage import collection_path, location

unit = location("work.unit", project="one-creator", unit="wi_123-demo")
# 枚举某项目的 unit 时也由 Catalog 给集合根，不从 unit.path 猜父目录：
work_root = collection_path("work.unit", project="one-creator")
print(unit.path)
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
WorkItem/Context 已统一为同一 `<project>/<unit>` 地址，业务接缝由 OC App
WorkExecution/WorkItem 域测试守住。首轮 fresh cutover 经
创始人显式接受，可在异机 Git 与 snapshot 尚未接线时运行非 `--require-backups` Doctor；严格门仍红，
不得把它描述成已有灾备。
Snapshot 目标必须独立于 `OC_STORAGE_ROOT`，通过 `OC_STORAGE_SNAPSHOT_ROOT` 或
`--snapshot-root` 明确配置。
