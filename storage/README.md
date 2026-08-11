# storage — OC 数据托管底座

`storage/` 只回答：字节住哪、用什么介质、如何安全读写、如何备份与恢复。业务对象的字段、状态机、
可见性和业务校验仍归各领域所有。决策见 ADR 0112，目标态见
`docs/design/storage-custody.md`。

公共调用只从 `storage` 或 `storage.api` 进入：

```python
from storage import collection_path, location

unit = location("work.unit", project="one-creator", unit="wi_123-demo")
# 枚举某项目的 unit 时也由 Catalog 给集合根，不从 unit.path 猜父目录：
work_root = collection_path("work.unit", project="one-creator")
print(unit.path)
```

生产只配置一个根：`OC_STORAGE_ROOT`。未配置时，开发环境解析到仓内被忽略的 `oc-storage/`，但 API
不会仅因解析地址就创建目录。需要强制显式配置时调用 `root(required=True)`。

不变量：

- 业务代码不得读取 `OC_STORAGE_ROOT` 后自行拼子路径；
- 需要枚举 scope 实例时用 `collection_path()`，不得从某个 Location 猜 `.parent`；
- `Location` 是一次调用内的类型化地址，领域 ref 不保存绝对路径；
- recovery export 的 `normal_read=forbidden`，普通运行目的无法解析；
- provider Home 只能经 `provider_home()` 解析；
- Layout 的每条规则都有红例，`validate_layout.py --selftest` 是结构闸。

验证：

```bash
bash storage/storage-ops/run-selftests.sh
```

迁移器按 authority scope 分开执行，普通 `--copy` 是不覆盖的在线 pre-copy；停写窗口使用
`--final-copy --verify` 原子收敛，然后才允许 `--activate --cutover-check`：

```bash
python3 storage/storage-ops/migrate_legacy.py   --help  # Memory + Work Unit
python3 storage/storage-ops/migrate_core.py     --help  # OC DB/platform/project/ledger/export
python3 storage/storage-ops/migrate_provider.py --help  # Hermes 原生 provider Home
```
