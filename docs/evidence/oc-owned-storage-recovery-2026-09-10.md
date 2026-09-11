---
doc: evidence
title: "OC P1 本地恢复材料：实施、合同与临时恢复证据"
status: local-verified-production-blocked
last_reconciled: "2026-09-10"
source_commit: "107ae63f9d94f3f84bdf40423efed60913d2baca"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OC P1 本地恢复材料：2026-09-10

## 1. 结论和授权边界

**P1 本地代码与临时恢复测试已实施；生产门仍为 blocked。**
没有真实远端、加密/密钥配置、远端 payload 取回、解密、实际停写窗口或生产数据证据。
本地 checksum、SQLite integrity/FK 和临时业务探针通过，不等于远端恢复通过，也不构成生产迁移授权。

依照[执行计划 P0/P1](../briefs/oc-owned-storage-execution-plan.md)，只读参考了
[P0 资源证据](../../storage/core/oc-owned-resources.json)。该清单仍是源码盘点，
不是本工具的生产路径解析器，也没有因本次实现而消除未知写者/真实位置/密钥托管缺口。

本次只实施以下文件；未改 P0、业务 Repository、schema、runtime、Ops 编排或其他 agent 文件：

- [storage/sqlite_backup.py](../../storage/sqlite_backup.py)：现有 SQLite backup API 的必要安全修复。
- [storage/owned_backup.py](../../storage/owned_backup.py)：显式 OC 资源的本地协调与恢复材料合同。
- [backup_oc_owned.py](../../storage/storage-ops/backup_oc_owned.py)：独立 OC backup/verify/restore CLI。
- [selftest_oc_owned_backup.py](../../storage/storage-ops/selftest_oc_owned_backup.py)：40 项隔离综合测试。
- 本证据文档。

未修改 [snapshot.py](../../storage/snapshot.py)。常规树直接调用已有 snapshot；
只读子目录使用 OC 薄适配，仍复用 snapshot 的 inventory、manifest schema、hash 和流式文件复制，
仅在私密 staging 中延后应用目录权限，不另建字节备份引擎。
没有新增框架依赖、一级目录、自动调度、发布或加密引擎。

## 2. 后续 Ops 可调用的函数

调用入口为 [storage/owned_backup.py](../../storage/owned_backup.py)：

| 函数 | 合同 |
| --- | --- |
| `load_sources(path)` | 只读显式绝对路径 JSON recipe；不读 env、不解析 P0 中的真实位置 |
| `validate_sources(document)` | 验证 recipe；同资源多 dataset 合并，重复 ID/dataset、路径父子重叠拒绝 |
| `create_owned_backup(root, sources, target, *, apply=False, source_stopped=False)` | 两项确认必须为 `True`；源 root 与 target 不得互相包含；target 必须不存在 |
| `verify_owned_backup(root, sources, *, expected_manifest_sha256=None)` | root 指向本地恢复包；只读；对齐调用者的完整资源选择，可锚定独立保存的可信 receipt hash |
| `restore_owned_backup(root, sources, target, *, apply=False, expected_manifest_sha256=None)` | 恢复整个选择集到全新 root；保留源相对路径；不执行 migration、业务启动或外部副作用 |

`sources` 是解析后的字典，不是自动解析的 Catalog；同一 DB 中的多个领域 dataset 应列入同一资源。
恢复包及 restore root 必须位于调用者控制的 Linux/WSL 本地文件系统，不应放在自动同步/发布目录。
本实现不探测挂载背后的远端或同步程序；选择受控本地位置是 Ops 的前置责任。
目标父目录必须已存在，属于调用 UID 且非 group/other 可写，或为带 sticky bit 的临时目录。
不自动创建默认生产目标。不支持 Windows 原生调用、无 `O_NOFOLLOW`/`renameat2` 的文件系统。

## 3. CLI 参数和 recipe

CLI 为 [backup_oc_owned.py](../../storage/storage-ops/backup_oc_owned.py)。下面是**调用模板，不是生产命令或本次执行目标**：

```text
python -B storage/storage-ops/backup_oc_owned.py backup
  --root <absolute-explicit-live-boundary>
  --sources <absolute-selection-json>
  --target <absolute-new-controlled-local-export>
  --apply --source-stopped

python -B storage/storage-ops/backup_oc_owned.py verify
  --root <absolute-local-export>
  --sources <absolute-selection-json>
  --expected-manifest-sha256 <hash-from-trusted-backup-receipt>

python -B storage/storage-ops/backup_oc_owned.py restore
  --root <absolute-local-export>
  --sources <absolute-selection-json>
  --target <absolute-new-isolated-restore-root>
  --expected-manifest-sha256 <hash-from-trusted-backup-receipt>
  --apply
```

每个模板实际调用时合成一条 argv。所有 action 都要求 `--root` 和 `--sources`；
backup/restore 要求显式 `--target`。verify 拒绝 `--apply`、`--target` 和 `--source-stopped`。
不提供 `--publish`、远端 URI、密钥或自动 env fallback 参数。
`--expected-manifest-sha256` 对 verify/restore 可选，但 Ops 应独立保存 backup receipt 并传入它；
仅包内 hash 无法防止攻击者同时重写 payload、manifest 和所有 checksum。

最小 recipe 示例（仅占位测试数据；source root 下只遍历指定树）：

```json
{
  "schema": "oc.owned-backup-sources/1",
  "code_version": "explicit-build-or-commit-id",
  "resources": [
    {
      "id": "object-db",
      "kind": "sqlite",
      "path": "state/oc.db",
      "datasets": ["sql.project", "sql.messages"],
      "format_version": "owner-declared-schema-baseline",
      "sensitivity": "restricted",
      "exclusions": []
    },
    {
      "id": "desk",
      "kind": "tree",
      "path": "selected-desk",
      "datasets": ["files.desk"],
      "format_version": "owner-declared-desk-format",
      "sensitivity": "restricted",
      "exclusions": [
        {"path": ".oc-storage/write.lock", "reason": "process-local lock; owner recreates"}
      ]
    },
    {
      "id": "account",
      "kind": "tree",
      "path": "selected-account-state",
      "datasets": ["account.users", "account.credentials"],
      "format_version": "owner-declared-account-format",
      "sensitivity": "credential-digests",
      "exclusions": []
    }
  ],
  "uncovered": [
    {"dataset": "account.session-secret", "reason": "secure injection/key escrow not verified"}
  ]
}
```

`kind` 只支持 `sqlite`/`tree`；所有字段均必填。resource ID/dataset 使用小写 ASCII ID，
资源 path 必须为 root 内规范相对路径，不能选 `.`/绝对路径/父目录/反斜线/冒号路径。
每条 exclusion 必须带 reason，只跳过该精确子树，不打开其内容；SQLite 不接受 exclusions。
没有隐式排除 Desk metadata/trash、Git metadata 或 credential 文件：例中的 lock 排除是显式选择。
缺指定源、重复 inode/hardlink、父子资源、跨设备子挂载、symlink、FIFO、特殊权限会失败。
源树和包内容要求由调用 UID 持有；文件需要 owner read，目录需要 owner read/execute。
不能通过遗漏未知状态或标记 cache 来声明完整恢复。

## 4. 恢复包与 receipt 合同

包 root 为 mode `0700`，总 manifest 为 `0600`；SQLite payload/manifest 为 `0600`。
文件原 mode 保留在私密祖先下面，恢复后还原文件树/资源 root 的 POSIX mode。
DB、树 snapshot 和总 manifest 之间通过明确 resource ID、声明及 SHA-256 关联：

```text
<export>/manifest.json                  schema oc.owned-backup/1
<export>/materials/<id>/database.db      SQLite backup API 导出
<export>/materials/<id>/database.db.json SQLite manifest schema 1
<export>/materials/<id>/tree/snapshot.json 既有 snapshot manifest schema 1
<export>/materials/<id>/tree/payload/    实际树内容，空树也必须有该目录
```

总 manifest 包含完整 sources recipe/hash、code/owner format version、捕获开始/结束时间、
捕获耗时、前后空间与逐资源采样的最低剩余空间、资源字节数、root mode、内层 manifest hash、
一致性确认、coverage/exclusions/uncovered 及待加密状态。
`free_bytes_min_observed` 是采样最小值，不是内核连续监测的真实最低空间。
SQLite manifest 额外记录 SQLite engine version、user version、schema version、schema SQL hash；
旧 schema 1 仅含 user version 的材料仍可验证。

成功返回 JSON receipt，CLI exit `0`。稳定字段：

| 字段 | 值/语义 |
| --- | --- |
| `schema` | `oc.owned-backup-receipt/1` |
| `action`, `ok` | `backup`/`verify`/`restore`，`true` |
| `backup_id`, `manifest_sha256` | 同一捕获包身份与总 manifest hash；Ops 应独立可信保存 |
| `resource_count`, `payload_bytes` | 资源数与实际 payload 字节总数；不重复算父子资源 |
| `consistency` | `source-stopped-operator-assertion` |
| `local_verification` | `passed`；仅本地材料自洽及 SQLite/文件验证 |
| `local_restore` | restore 为 `passed`，其余 `not-run` |
| `business_probes` | `owner-required`；不能用泛型 receipt 代替领域探针 |
| `encryption` | `pending-external-encryption`；本工具没有加密 payload |
| `publication` | `denied-local-export-only` |
| `remote_retrieval` | `not-run` |
| `production_gate`, `complete_oc_recovery` | 始终 `blocked`、`false` |

预条件/校验/IO 异常的 CLI exit `1`，返回 `ok=false`、通用 `local-recovery-rejected`、
异常类别和 blocked 状态，不打印异常正文、路径、凭证或文件内容。
argv 解析错误为 exit `2`，不保证 JSON；无成功 receipt 必须视为未通过。
函数异常保留给调用者处理，Ops 不应把异常正文直接发布到共享日志。

## 5. 一致性、安全与故障恢复

- `--source-stopped` 是调用者确认：全部 DB/文件/native 写者已停写并排空，窗口覆盖整个捕获调用。
  本工具不停止/恢复进程，不声称 Desk 锁能阻止 Project/Obsidian/Git/Agent 写者。
  元数据在捕获前后重查，正常可见变更失败；这不是对恶意同 UID 并发写者的安全隔离或跨介质事务。
- 路径不先 `resolve()` 后检查；逐级 `O_NOFOLLOW` 打开并固定目录 fd，静态 symlink/祖先逃逸拒绝。
  继承的 snapshot 和 Python SQLite 路径 API 仍要求调用者保持 source/bundle/目标父目录命名空间独占。
  不承诺对持有同 UID 权限、主动替换源/祖先路径的攻击者提供全程 TOCTOU 隔离。
- SQLite source 使用 percent-encoded `mode=ro` URI；通过 backup API 读取提交的 WAL 数据，不 raw copy WAL。
  SQL 不写源，但 SQLite WAL 读者可能维护 SHM read marks；不宣称 live SHM 字节/atime 不变。
  已封存材料禁止 sidecar，以 `mode=ro&immutable=1` 检查，不把 immutable 用于活跃源。
- SQLite 所有连接明确关闭，检查 integrity、FK、schema 和流式 hash。
  manifest 经临时文件 fsync 后独占 link 发布；数据库先于完成标记。
  单独使用 SQLite 原语时，崩溃可能留下未封存 DB/不成对材料，verify 必须失败，人工隔离后再试。
- OC 包与恢复树均在不可预测的 `0700` staging 中组装/验证，完成后用 Linux `RENAME_NOREPLACE` 发布。
  **已有目标即使为空也拒绝**；数据库目标即使为零字节也拒绝，dangling symlink/sidecar 同样拒绝。
  竞争者创建目标时不替换、不删除竞争者的数据。
- 普通复制/ENOSPC/验证失败清理本调用 staging，最终 root 不出现；不修改源来“修好”捕获。
  进程被强杀/断电可能留下私密 staging；不自动扫描或清扫这些目录。
  最终 rename 后若目录 fsync/确认失败，可能留下完整但未确认的 final 包；没有成功 receipt，
  Ops 应只读 verify/人工隔离，不能强行覆盖重试，也不能把“可读”当成已证明断电持久性。
- 敏感材料只允许受控本地明文 export，所有包记录待加密并拒绝完整/已发布声明。
  这里有意不调用 snapshot 的发布前 secret scanner：显式授权的 Account 状态也要成为恢复材料；
  这**不是允许未加密出境**。后续独立 owner 工具须先加密再发布，私钥不得随包存放。
- Native Git 的 `.git`/refs/index、dirty/untracked 正文字节可保留；本次没有执行恢复后的 Git 命令。
  LFS pointer 不是对象取回证明，gitlink 不是 submodule 内容，worktree gitdir/alternates/promisor 等外部依赖未闭合。
  全部包明确 `git_closure=unsupported-unverified`，不会声称 native Git 完整恢复；
  若需要 Git/native 语义验收，必须先补 owner recipe 与隔离探针。缺外部对象不因本地 hash 通过而放行。
- ACL、xattr、ownership/mtime、hardlink topology、未选 OC 数据、provider 数据和外部引用对账均明确不覆盖。
  验证不写 payload/manifest、不给业务发请求，但普通只读访问可能改变 atime。

## 6. 实际测试记录

执行环境：Windows 发起同步 WSL Ubuntu 命令；Linux UID `1000`，仓库 HEAD 为上方 source commit，
解释器为仓库 `.venv/bin/python`，Python `3.14.7`。本次没有 Git commit/push/fetch、网络调用、
生产操作、真实 env/secret 配置采集。Git fixture 只在 `/tmp` 内 init/add，未提交或推送。

先执行未改实现基线：

| 脚本 | 基线结果 |
| --- | --- |
| [selftest_object_db_backup.py](../../storage/storage-ops/selftest_object_db_backup.py) | 6 passed / 0 failed |
| [selftest_backup_snapshot.py](../../storage/storage-ops/selftest_backup_snapshot.py) | 13 passed / 0 failed |

修改后实际执行的 WSL 内命令（cwd 为仓库；Windows 包装为 `wsl.exe -d Ubuntu -- ...`）：

```text
.venv/bin/python -B storage/storage-ops/selftest_object_db_backup.py
.venv/bin/python -B storage/storage-ops/selftest_backup_snapshot.py
.venv/bin/python -B storage/storage-ops/selftest_oc_owned_backup.py
```

| 验证 | 实际结果 |
| --- | --- |
| Object DB 原回归 | 6 passed / 0 failed；保留现有 oc_app Project 聚合探针 |
| Desk/provider snapshot 原回归 | 13 passed / 0 failed；provider 仅既有临时 Home 夹具，无真实 provider 访问 |
| 新增 OC/SQLite 综合测试 | 最终 40 tests，14.964s，OK；全部 `/tmp` 临时目录 |
| 只读目录 | UID 1000 下 `0550` 含正文子目录实际 backup/verify/restore 成功，不是容忍失败的测试 |
| Python 诊断 | 四个 Python 文件编辑器诊断与 AST 解析通过 |
| 限定交付检查 | 五个文件无尾随空白；12 个文档本地链接存在；SQLite Git diff --check 通过 |

40 项测试包括：

- 多 DB 与多个文件树关联恢复；提交于 WAL 的值进入恢复库；schema/user version/FK 检查。
- fixture Project revision/title、document→正文相对引用、中文正文、Desk trash/metadata、Account 假数据。
- `0440` 文件、`0550`/`0750` 目录、DB `0640`、空目录和完全空树真实恢复。
- 流式大文件 20,971,520 字节，恢复后 hash 等价；禁止测试代码用 `read_bytes()` 整体读取该文件。
- 明确 apply/停写门、缺源、重复/父子资源、跨 root/目的重叠、symlink 祖先/目标/sidecar、hardlink、FIFO、权限红例。
- backup 不遍历 live root/provider；verify 误传 live root 在任何递归前拒绝；exclusion 不读子树。
- 缺数据库、缺内层 manifest、空 payload 目录丢失、额外材料、正文篡改、材料总数删减、版本/重复 JSON key 红例。
- 自洽恶意路径、payload 祖先 symlink、可信外部 receipt hash 与重算 manifest 不符时失败。
- 已存在空/非空 restore root、已存零字节 DB、目标创建竞争、SQLite 侧车竞争，均不覆盖竞争者。
- ENOSPC/EIO、manifest link 故障、恢复中失败、发布前/后 fsync 不确定性、清理/重试路径。
- 只读 verify 不改变内容/mtime/目录形状；SQLite 只读 URI 检查、25 次验证 fd 不增长、旧 manifest v1 兼容。
- Native Git dirty/untracked/index/HEAD 内容保留；刻意放入假 LFS pointer/未展开 submodule 声明，仍明确拒绝完整恢复声明。
- CLI 完整 backup→verify→restore，失败 receipt 不含源路径/假 credential 正文，未知发布参数被拒。

[run-selftests.sh](../../storage/storage-ops/run-selftests.sh) 已有 `selftest_*.py` 自动发现，本次无需修改它。
本记录只报告上述三组脚本，**不声称运行过全仓/全 Storage 套件或生产演练**。

## 7. 后续生产放行前仍需补齐

1. 获准采集实际资源路径/唯一内容/全写者清单，明确本批 sources/uncovered/exclusions；P0 未确认项不能猜测。
2. Ops 负责真实停写/排空/恢复进程及失败后的逐写者确认；保留独立可信 receipt。
3. 配置并验证受控加密、独立私有远端、访问方式、密钥托管；本工具不自动发布明文。
4. 从远端实际取回完整 payload（含需要的 LFS/submodule/native 依赖），隔离解密并锚定可信 hash。
5. 按实际部署版本，在无投递/采集/provider 副作用的空环境恢复，执行领域/权限/引用/认证/native 探针。
6. 用实盘数据测停写窗口、恢复预算/空间，补 ACL/身份等必需能力；不以本机小夹具时间代替生产预算。

在以上证据完成前，P1 生产门、全 OC 完整恢复和远端灾备均保持 blocked；不切换任何业务 authority。
