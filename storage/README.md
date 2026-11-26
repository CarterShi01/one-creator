# storage — OC 数据托管底座

> **local-implemented / production-blocked（2026-09-11）**：P0–P5/O1 已有本地实现；
> 当前全量验收记录与生产未满足项统一见[最终状态](../docs/evidence/oc-owned-storage-final-status-2026-09-10.md)。
> 未迁移生产、未部署；下方 Provider 旧运维能力不是本期执行授权。

## 2026-11-25 增量：SQLite 连接复用（[pool.py](pool.py)）

`SQLiteFactory.read()` / `transaction()` 不再每次新开连接，而是向 `ThreadLocalConnectionPool`
租用本线程的空闲连接（读、写各一个）。所有仓储都经过这两个入口，因此复用只在这一层实现，
仓储代码不感知。`connect()` 仍是不复用的新连接，供生命周期、检查点和 UoW 使用。

- 复用前提：同进程、同线程、不在事务中、同一数据库文件（设备号 + inode）、同一表结构
  （`PRAGMA schema_version`）；任一不满足即关闭并重新打开，重新打开时仍做完整的迁移账本校验。
- 租用期间抛异常或事务未结束，连接直接丢弃，不放回。
- 需要“OC 已无任何连接”的场景（离线恢复、相关测试）先调 `factory.close_pooled()`。
- 账本校验中的 SQL 分词与迁移校验和改为进程内缓存（纯函数）。
- 原因：一次 HTTP 请求会做 10–170 次短读，每次新开连接并重新分词整个表结构，占请求耗时约 95%。
  回归测试见 `storage-ops/selftest_pool.py`。

## 2026-09-18 增量：唯一 OpenViking 正文与本地代码退役

用户明确要求删除迁移后的旧代码，覆盖 9/17 保留本地正文模式的结论。
[OpenViking 正文 provider](providers/openviking/README.md) 是唯一正文运行实现和 core required project；
真实服务拒绝 `local`，缺完整配置报错，未激活或不可达失败关闭，无 fallback 或双写。
`ApplicationServices` 未注入 content 仅构造 `OpenVikingStore(config=None)` 冷句柄，
compile/inspect 不初始化 I/O，首次正文操作 not-ready。HTTP/MCP 仍共用同一应用图。
不改写 9/11、9/17 历史验收；旧实际数据未删除，生产未迁移、未部署。
本期状态为 **implementation / local-verified**，不是全仓 PASS，无 commit。

- 本地 Desk engine、OC `DeskFactory`、`MarkdownMemoryRepo`、`TaskContextStorage`、
  `projectDeskContext`、迁向本地的 context_cutover writer/CLI 和三个专属 tests 已删除，不藏 legacy。
  纯 Desk errors/ref 移至 [desk_contract.py](desk_contract.py)，共享 inventory 移至
  [tree_inventory.py](tree_inventory.py)，[file_recovery.py](file_recovery.py) 保留。
  核心 7 个生产文件 + 3 个旧测试已由 WSL 验证删除且无旧 imports；无人使用的
  `MemorySearchRepository`、`search_work_memory` 与旧 `unsupported on local` 分支亦已移除。
- Desk/Memory/Task/Project Desk、Project notes/resources 与 Goal Context 正文接线唯一 OV；
  后两者分别为 `content/projects/{slug}/{notes|resources}`、`content/goals/{slug}/context`。
  其他 FS/SQL、native Project Git 与外部 Agent native Home 不变（Notebook 已退出产品）。正文授权与生命周期仍归原 owner。
- [layout](core/layout.yaml) 本期追加 OV home/coordination 两个 stores（当前 34）；
  下方 32-store 记录是历史基线，旧 ID/路径与 SQL checksum 保留。
  `desk.files`、`memory.global`、`project.memory`、`memory.task-context`、`project.notes`、
  `project.resources`、`goal.context` 七个旧 ID 均为
  `custody.role=recovery`、`normal_read=false`；只供离线导入/恢复及历史 snapshot/doctor 检查，不供正常业务读写。
- 单机全部 writer 共用 endpoint/root/key binding 和同一稳定锁；协调仅保存 metadata/hash，
  不另建 DB queue。token hash 不是远端 tenant 认证证明；unknown 阻断后续 writer，
  reconcile 只在 operator 停写/终止旧请求/重启证据与原 known-after 匹配时确认，不 blind-clear。
- Ops required project 和 CLI plan、fresh/copy、verify/reconcile 已实现；binding active 不证明
  copy/verify 完成，部署声明不等于生产部署。迁移时应用/调度停服，不再保持本地正文服务；
  fresh/copy 不写回、不删除旧源。生产私域网络、批准模型/key、clean deploy 环境待满足。
- 原 Desk 默认 1 GiB 附件能力不等于 OV 已支持：当前 OV 8 MiB/文件，目录 move/对账
  4096 nodes / 64 MiB；byte budget 仍在完整下载后截取。自动化 OC 子树 restore 已实现并本地验证；
  完整 Provider Home/auth/模型/watch/queue 灾备及生产演练仍未完成，见下方后续增量。
- scoped L2 语义搜索与 Cockpit 显式提交已接线，不回共同父目录摘要；模型 fixtures 零付费，仅证协议、不证质量。
  较早 9/18 退役批次 **109 tests PASS / 85.325s**（48 provider + 34 operations + 16 business + 7 search + 4 retirement）；
  后续新增真实 seed 输出走 fake HTTP 的测试，retirement 独立 **5/5 PASS / 3.635s**，不是单次 110。
  原版固定 digest **18 scenarios / 2 unittest PASS / 111.775s**，含 no-config HTTP 503，与 seed fake 测试分开。
- FileStore 26、layout API 31、schema 34 stores / 12 red checks、Desk 纯合同 3、tree inventory 3、
  final files 7、backup 13、doctor 5、verification manifest 5 全 PASS；SQL 冷装配 2 targeted
  PASS / 48.702s（Notifications 断言 16→17），不代表 SQL full suite 通过。
- contracts 293/150/20/18、domain 19×4、owned boundary 578 sources / 57 exceptions、
  role map generated/check、Ops 6 artifacts check 与 deployment plan 均 PASS；运维模板只追加 required 配置、不改旧行。
- 完整 backend architecture **20 modules / 8 edges / 0 legacy paths PASS**；startup catalog 临时 index 验证 **33 项 PASS**，真实 index 未改。
  最终文案修改后 UI **3 tests PASS / 18.7s**；原版 copy/resume/verify **1 unittest PASS / 19.503s**。
  全 E2E 被 coverage manifest
  schema unsupported 阻塞。SQL/registry 既有 Account/Notifications 漂移、前端 full build 旧阻塞与
  workflow seams fixture 缺显式 storage root 的全量审计失败仍保留，不以定向 PASS 覆盖。
  完整分层证据见 [9/18 记录](../docs/evidence/desk-memory-local-retirement-2026-09-18.md)，
  [9/17 记录](../docs/evidence/desk-memory-openviking-2026-09-17.md)仅代表历史版本。

### 2026-09-18 后续增量：正文与备份恢复等价

上述新增 Project/Goal 路由与七来源 recovery-only 覆盖早期“不迁 Goal/notes/resources”的结论。
[recovery.py](providers/openviking/recovery.py) owner 和 [pack.py](providers/openviking/pack.py)
已接入 Ops 静态 `openviking-content`；recipe 属于现有 `core.deployment.required_projects.openviking`，
不在 generated core stack 新增重复 unit。整棵配置 Resource 子树采用主 OVPack + 上游过滤
`tasks`/`_system` 补充包 + 保留文件及 `.oc-meta` 下保留目录 raw 材料，校验源字节、空目录、
Desk metadata/trash 的导出前后 union。上游 tasks 漏项是在备份阶段发现并修复，未移除测试。
`.relations.json` 公开 stat 存在即拒绝；生成 `.abstract.md`/`.overview.md` 包内校验但可重建、不承诺相等。

目标必须不同 endpoint、root 叶节点同名且远端 root 不存在；本地目标不存在、父目录私密。
私有 envelope/hash 锚定来源、无需源 key；import 前写 `PENDING`，失败保留本地/远端，完整 readback 后才激活。
旧 OC bundle v1/SQL/Notebook 仍有效；旧本地正文仅恢复到离线 source staging，显式 reimport 后才能由当前应用使用。
既有 GPG/file/pinned SSH 合同不变，未新增 HTTPS/LFS 支持。

最新已完成 **208 combined PASS / 126.344s**、真实 **4 unittest PASS / 241.453s**，
其余 Ops/Storage/架构回归详见[执行计划](../docs/briefs/openviking-content-backup-parity-execution-plan.md)。
B0/B1/B2/C1/C2 local-tested；generator/check、registry32与SQL旧基线兼容修复已验证，
2026-10-30 统一身份切换后，原 Account 匿名密码重置路由已退役；该旧 full 失败不再代表当前产品门禁。
模型仅 loopback、无付费 tokens 或质量声明；无生产配置/keys、迁移、部署、真实数据删除或 commit/push。
9/10、9/17 及早期 9/18 历史记录保留，本增量不将旧测试重标为本轮通过。

## OC 自有 SQL / Files 当前入口

- [StorageRuntime](runtime.py) 冷装配 Catalog、[SQLiteFactory/UoW](relational.py)、[FileStore](files.py)。
  生产由 [bootstrap](../oc_app/bootstrap/storage.py) 显式解析一次并注册 owner schema；15 个原 SQL Repo 共用机制。
- SQL 要求 **Python >=3.12 + SQLite setconfig/getconfig/NO_CKPT_ON_CLOSE**；不支持时打开 DB 前拒绝。
  主包声明同步为 >=3.12，添加实际使用的 jsonschema；不改变 vendored Contexture 的 >=3.11 支持范围。
  OC 的 3.12 镜像声明不是实测镜像证据，生产必须核验其 SQLite 编译能力。
- 当前 22 migrations / 52 owner 表 + 独立 migration ledger；原 migration SQL/checksum 未重写，Account recovery 与 Notifications 的追加定义保留。
  旧无 ledger 数据库仅识别初始连续 baseline 前缀，后加 baseline-capable owner 执行实际 DDL；恢复清单已完整登记52表。
  Account/Schedule/Team/Usage 逐 owner 表单主，schema init/upgrade 不隐式导入或激活。
- [owner_storage](../oc_app/hosts/cli/owner_storage.py)：plan/apply/verify/activate；
  [storage_sql](../oc_app/hosts/cli/storage_sql.py)：init/upgrade/check/activate/checkpoint。
  `object-db` Catalog scope 与四 owner active marker 分别验证；历史 `context-files`
  文件激活不替代 OV binding/readiness，也不恢复旧正文业务路由。
- [layout](core/layout.yaml) 保留 32 个 ID/地址和 provider 声明；旧 Account/Schedule/Usage/suggestions/Project docs
  改为 recovery、禁止 normal read。`team.operations` 正常用途仅 SQL taskset 单向导出；历史兄弟文件仍需保留/导入，
  **不能据 derived 分类清空整个目录**。SQL owner 使用现有 `oc.object-db`，不新建同路径 Catalog 别名。
- 分类修正没有修改任何已有 activation/source digest，也没有替生产新 scope 授权。
  v2 历史 scope 仍按原合同读取；这不证明旧 layout、旧 JSON 或旧 binary 自动兼容新 SQL 路由。
  v1 仍要求原显式升级；新 owner/文件切换必须重核数据并独立激活。
- Project/Desk 同一 OV owner adapter 的 quota/trash/CAS/actor 政策；Memory/Task 正文唯一 OV，
  Goal 与 Project notes/resources 也同源；native Project Git 保留原接缝。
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
from storage import location

object_db = location("oc.object-db")
print(object_db.path)
```

七个旧正文 ID 不适用普通 runtime 示例，只能用于显式恢复；当前正文通过 OV owner adapter 访问。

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
- Core 只解析 layout 明确声明的 Provider store；外部 Agent Home 由对应软件包拥有，不通过 Core Catalog 寻址；
- 已退役功能的 SQL 表（`task_session_binding`、`automation_*` 等）以 `retired`
  数据集留在 `oc-owned-resources.json`：表与行原样保留、无运行读写者，删除须另行审批；
  经审批删除的表由 `oc_app/bootstrap/retired_schemas.py` 的 `RETIRED_DROPS` 追加一条迁移去掉
  （如 `retired.drop.v7` 去掉 `hand_host_link`、`oc_assistant_session_binding` 与两张 `oc_schedule_*`）；
- Layout 的每条规则都有红例，`validate_layout.py --selftest` 是结构闸。
- Cockpit 只读 `derived/indexes/storage-health.json` safe receipt；请求路径不得运行 Doctor、Git/SQLite probe
  或递归 Desk hash。原生监督器运行 `storage.health_worker`，启动时及每 15 分钟刷新收据；
  `storage/storage-ops/refresh_health.py` 保留显式单次运行入口。无可靠信号时标 `available: false`。

验证：

```bash
bash storage/storage-ops/run-selftests.sh
```

以下迁移器合同只适用于仍保留的非正文 authority；七个旧正文 stores 不再使用迁向本地的 writer/CLI，
只能通过 [OV operations](providers/openviking/operations.py) 在离线窗口只读源、fresh/copy 到 OV。
其他 OC-owned 迁移器按 authority scope 分开执行，普通 `--copy` 是不覆盖的在线 pre-copy；停写窗口使用
`--final-copy --verify` 原子收敛，然后才允许 `--activate --cutover-check`。外部 Agent Home 的 adoption、
quarantine 与回滚工具已经迁到对应 Agent 的兼容归档，Core Storage 不再提供或调用它们。

三条备份通道彼此独立：`backup_git.py` 负责 durable Git 的单向远端副本，`backup_snapshot.py`
保留旧 Desk 恢复材料的 snapshot；外部 Agent 白名单 snapshot 由对应软件包管理。旧 Desk snapshot 不是当前
OV 在线正文的备份。OV 备份/恢复见 [provider 运维合同](providers/openviking/README.md)。Snapshot 是 `snapshot.json + payload/`
的可检查格式，创建后立即 checksum，自带空根 restore；普通通道发现 secret 文件名/内容即拒绝。Provider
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
Project/Goal/Memory 等业务对象只保存逻辑引用；Work Task 与外部 Agent 会话的正文和运行状态
分别留在各自 authority，不在 Storage 复制第二份。
Snapshot 目标必须独立于 `OC_STORAGE_ROOT`，通过 `OC_STORAGE_SNAPSHOT_ROOT` 或
`--snapshot-root` 明确配置。

## OC owner backup 与 O1 调用边界

[owned_backup.py](owned_backup.py) 与 [backup_oc_owned.py](storage-ops/backup_oc_owned.py)
继续拥有 OC sources、bundle 格式及本地 backup/verify/restore；
[recovery.json](storage-ops/recovery.json) 只声明受信任 owner 入口，由现有环境 oc-app unit 引用。
[Ops recovery](../ops/recovery/README.md) 负责审批/调用/超时/receipt、独立私有 Git 密文发布，
不把 live durable Git 当恢复包，不改 provider DB 或业务 SQL schema。
当前远端正文由独立 [OV recipe](providers/openviking/recovery.json) / `openviking-content` owner 处理；
旧 OC bundle v1 继续恢复 SQL/本地 source staging，不自动重建已退役的本地正文服务。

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

历史本地 Desk 的 `renameat2(RENAME_NOREPLACE)` restore 已随 engine 删除，不再作为现行能力；
当前 Desk restore 经 [OV adapter](../oc_app/modules/desk/adapters/openviking.py) 的公开 API 与原 owner 合同执行。
其他 consumer 的 FileStore move 仍是 link/unlink 两阶段，**双名不是失败设计**；
`FileDurabilityError.committed` 和 `reconciliation` 标明 source/target/原 inode，调用者应读两名
核对而非盲重试，不自动清理或覆盖目标。审查与测试见
[P5 File/Usage/Ops 证据](../docs/evidence/oc-owned-storage-final-files-ops-review-2026-09-10.md)。
