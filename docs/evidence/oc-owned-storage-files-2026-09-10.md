---
doc: evidence
title: "OC owned storage P2c：统一文件机制与本地验证"
status: draft
last_reconciled: "2026-09-10"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# P2c 文件机制实施与验证

## 结论与权限

- 对照[执行计划 P2c/P4](../briefs/oc-owned-storage-execution-plan.md)，在 `refactor/oc-owned-storage-convergence` 原工作树实施；保留既有 P0/P1/P2a/P2b 改动，没有 reset、commit、push、停服务、部署或生产数据迁移。
- WSL Ubuntu，仓库虚拟环境 Python **3.14.7**。测试同步执行，数据使用 Linux `/tmp` 临时夹具；没有读取真实环境文件、token、业务 DB 或用户 home 数据，没有修改第三方内部。
- **P2c 文件基础机制已落盘；不是 P4 全量完成，也不是生产放行。** 原生正文未搬家，未迁机器状态 SQL，未实施 Ops。
- 新文件 selftest **31/31**；原 Desk **33/33**、轻量 metadata **3/3**；文件业务入口 **10/10**；完整 SQL/storage 批次 **48/48**（原 P2b 47 项全部保留，加新文件自测）。SQL 机制 **26/26**、事务 **19/19**。
- [P2b 证据](oc-owned-storage-transactions-2026-09-10.md)保留历史 47/47；本页不将旧结果覆盖成新结果。

## 唯一实现和调用方

| 位置 | 本批实际变化 |
| --- | --- |
| [filesystem.py](../../storage/adapters/filesystem.py) | `DirectoryBoundary` 从绝对根逐段 `dir_fd + O_DIRECTORY + O_NOFOLLOW` 打开；不使用 resolve 代替检查；拒绝 root/祖先 symlink，实例内复核 root device/inode，创建目录后 fsync 父目录 |
| [files.py](../../storage/files.py) | 通用同步锁、read/stream/stat/list、CAS、流式原子写、文件 move/delete；唯一 temp/write/fchmod/fsync/publication/parent-fsync 机械实现 |
| [公共 storage](../../storage/__init__.py)、[storage.api](../../storage/api.py) | 导出 `FileStore`、`DirectoryBoundary`、路径规范化、文件异常及短期兼容函数 |
| [runtime.py](../../storage/runtime.py)、[bootstrap/storage.py](../../oc_app/bootstrap/storage.py) | runtime 持有已选择的 Catalog；`files(store_id, **scope)` 冷装配；保留 P2b SQL path override，不根据 SQL path 猜文件布局 |
| [Desk](../../storage/desk.py) | 复用 root 锁、哈希、读取、正文和 trash metadata 原子写；quota/free-space、目录摘要、权限收窄、trash/ref/audit 仍归 Desk |
| [ContextTree](../../oc_app/platform/context_storage.py) | 删除旧 resolve 检查后绝对打开、独立 flock、mkstemp/fsync/replace；保留文本格式/ref、append/title、大小限制、裸 SHA-256 和旧错误语义 |
| [Memory](../../oc_app/modules/memory/adapters/markdown_repository.py) | 普通 append 与 heading 去重共用一个 root 锁；旧内容流式复制到原子替换，不再分别无锁 append/侧锁 append；heading、时间戳、去重和 receipt 留在 Memory |
| [Notebook](../../oc_app/modules/notebook/adapters/markdown_git.py) | native root、读/列/搜索、create/edit/move/delete/capture 使用共同安全能力；不保留独立临时写；classification、frontmatter、capture 命名及 `.trash` 路由留在 Notebook |
| [Project](../../oc_app/modules/project/context_storage.py)、[Goal](../../oc_app/modules/goal/context_storage.py)、[Task](../../oc_app/modules/memory/adapters/task_context.py)、[Desk factory](../../oc_app/modules/workspace/adapters/desk.py) | 将 Catalog 的 root + relative_path 交给安全遍历，避免已 resolve 的业务路径隐藏 symlink；中央 Project 显式共享 Desk lock_root |
| 旧 atomic_file（后续 P5 退役，见 [FileStore](../../storage/files.py)） | 本批当时仅 import 转发机械函数；YAML entry 格式化留在应用；Account users/credentials/device 与 Schedule 已直接 import Storage 锁，JSON authority 当时未迁 |

没有新增一级目录。没有把 Notebook 分类或 Memory heading 放入 Storage；没有修改 SQL schema/migration checksum。资源清单只修正已实施的机制/锁说明，所有 P1/P4 关闭条件保留。

## P4 可直接使用的接口

从 `storage` 或 `storage.api` 导入以下对象：

| 接口 | 合同 |
| --- | --- |
| `FileStore(root, *, lock_root=None)` | 绝对、无 traversal 的目录能力；构造无业务 I/O；默认以 root 为锁资源，子树必须显式传共同的祖先 lock_root；不做自动向上发现 |
| `locked(shared=False, create=False)` | 同步上下文；锁内可跨 FileStore/Desk 实例重入；读/校验/业务变换/写必须在同一 exclusive scope；不能跨 async await |
| `stream(path)` | 上下文内返回二进制读流，按 fd 打开且持共享锁；退出关闭流/释放锁；不承诺 native 非协作写者的快照 |
| `read(path, byte_budget=1048576)` | 返回 `data/size/truncated/etag/mtime_ns/path`；仅保留预算字节，完整流式哈希；同 inode 在读中发生变化则冲突 |
| `stat(path, hash_content=True)` | 文件可返回强 ETag；目录仅浅层 stat、etag=None；目录递归 hash 是 Desk 语义，不冒充通用目录 token |
| `list(path='', hash_content=False, limit=None)` | 按名称排序的浅层 metadata；排除保留内部名；limit 在 per-entry stat/hash 前应用；遇 symlink/特殊对象 fail closed，不静默跳过 |
| `write(path, data, expected_etag=None, expected_mtime_ns=None, create_only=False, max_bytes=None, create_parents=True, mode=None)` | data 为 bytes-like、二进制 read 流或 bytes iterable；锁内检查 CAS；None 是无条件而非 create-only；新建独占用 create_only；流大小超限在发布前失败 |
| `mkdir(path)` | 安全逐段创建和目录持久化；保留名拒绝 |
| `move(source, target, expected_etag=None, expected_mtime_ns=None)` | **仅普通文件、同 FileStore**；不覆盖目标；使用同文件系统 link→目标目录 fsync→unlink 源→源目录 fsync；保留 mtime；不是两个名字一起原子的 rename，崩溃可留下双名 |
| `delete(path, expected_etag=None, expected_mtime_ns=None)` | 仅普通文件、永久 unlink 和目录 fsync；不是 Desk/Notebook 的业务 trash API；中央调用者不能用它绕过 trash |
| `StorageRuntime.files(store_id, lock_root=None, **scope)` | 已注入 Catalog 的 filesystem store 能力；目录型 store 为预期用法，文件型声明需 owner 选择父目录+文件名，不假装单文件是目录；SQL store 拒绝 |

内部 `atomic_replace_at(parent_fd, name, data, ...)`、`hash_file_at`、`lock_at` 仅供 Storage adapters；P4 业务 writer 使用公共能力，不复制这些机械实现。

### 锁身份、顺序与版本

- root 锁沿用 Desk v1：root 下 `.oc-storage/write.lock`。线程注册身份是 **锁所在目录 device/inode + lock name**，进程互斥由实际 lock inode 的 flock 实现。拒绝 symlink、多硬链接或非普通 lock 文件，等待取得锁后复核名称与 fd 身份。
- 同线程、同资源 exclusive 可重入 exclusive/shared（包括不同 FileStore 与 Desk 实例），只打开最外层 flock；shared→exclusive 升级明确 `FileLockOrderError`。
- 不同资源嵌套按 `(parent st_dev, parent st_ino, lock_name)` 升序；逆序立即失败。P4 多资源场景需按此协调或拆成可恢复步骤；不提供跨 root 原子事务。线程内共享锁也由 RLock 串行，优先正确性而非并行读优化。
- fork 子进程关闭继承的锁 fd 并重建线程 registry；实测在父持锁时 child 等待，父退出后 child 取得。不可在 fork 子进程继续使用父的活动 context manager。
- **锁目录/文件属于受信任内部 namespace，不允许 native writer 删除/替换；普通协作 writer 永不清理锁文件。** 能任意改写同 UID 内部锁目录的恶意进程不在 advisory lock 互斥保证内。
- 旧 Context `.oc-context-lock-*`、Memory `*.lock` 与新 root 锁**不是同一协议**，不能新旧版本混跑。后续批准窗口必须排空旧 writer 后同代启动；旧锁文件本批不删除。
- `file_lock(path)` 保留 Account/Schedule 原显式侧锁资源，不偷偷切成 root 锁。`write_text(path, ...)` 仅持久化，调用者仍负责该侧锁/CAS；不能在这一兼容临界区另套一个无关 root 锁。
- 读操作可能创建内部锁目录/文件，并以 O_RDWR 打开锁。因此冷构造无 I/O，但当前锁定读取**不是只读挂载 API**。只读文件部署需另行设计预置/只读锁合同，不能放宽挂载权限伪装已支持。

### ETag、mtime 和兼容变化

- Desk 与 FileStore 文件 ETag：`sha256:<hex>`；Desk 目录原有递归摘要保持。
- Context wire：裸 SHA-256，适配时添加/移除前缀；write 的 None 仍允许无条件覆盖，append 的标题/换行、1 MiB write 与 4 MiB append 限制保持。`invalid context path`、`context etag mismatch` 保留。
- Notebook：外部 CAS 仍为 `expected_mtime_ns` 非负整数；edit 在锁内再检查，并加内部内容 hash 保护。move 不改正文 mtime；新建/编辑返回实际文件 stat，不引入假版本号。原 text edit 的 universal-newline 处理保持。
- Memory：本地分钟时间戳、标题/列表格式、appended_bytes、heading exact dedupe receipt 保持；原 append 原地 inode 改为流式 atomic replace，硬链接别名不会同步更新，打开旧 fd 的 native editor 看到旧 inode。原有数据未批量重写。
- 原子替换保留普通文件 rwx mode（不保留 setuid/setgid），新建 0600；Desk 仍额外收窄到 owner bits。UID/GID、ACL、xattr 不承诺复制；需要这些 native 属性的部署需后续单独验证。
- 现在拒绝 root/祖先 symlink、保留名、Windows drive absolute、特殊文件；Context/Notebook 列表遇 symlink 明确报错，而非旧逻辑跳过。是加强安全后的显式兼容变化，不以 resolve 或过滤红例降级。

## 持久性与恢复合同

1. 业务锁内检查 CAS/条件；Desk 同锁内检查 quota/free reserve。同目标父 fd 创建保留临时文件，分块完整写（处理短写/零进度），fchmod，file fsync，复核目标指纹，再发布，parent fsync。
2. overwrite 用 fd-relative replace；create_only 用同文件系统 link 独占发布，防覆盖竞争中新出现的目标。权限拒绝、ENOSPC、file fsync/replace 失败等发布前错误保留旧正文并清理本次 temp。
3. 发布之后 parent fsync 失败抛 `FileDurabilityError(committed=True)`，含义是 namespace 已变化但断电持久性未知；不可按“没写成”直接重试，更不自动回滚覆盖后续写。原生 `errno` 保留在 cause。
4. 进程突然退出可留下 `.oc-storage-tmp-*`；列表隐藏但不自动删、不自动恢复成正文。需后续获准排空 writer、比对正文/临时物 hash 和引用，再决定保留/清理。本批没有 GC 或恢复命令。
5. symlink swap 测试证明打开父目录之后再换路径，write 仍使用原 fd，不写入 symlink 指向的根外位置。该操作可能完成于已重命名的原目录；不承诺对恶意 namespace rename 的线性化。native 编辑不服从锁，最后检查与发布间仍有 native 并发窗口；没有声称原生编辑和 OC CAS 构成事务。
6. Desk trash 先原子持久化 meta 再移动 payload：meta-only 是准备中/中断；meta+payload 是可恢复 trash；原路径缺失且 payload 有数据不能删除 meta。修复原实现“rename 后 fsync 失败仍删除 metadata”的错误路径，改为保留 receipt 并报告 committed。
7. Desk restore 先移动正文，再 fsync 目标和 trash 目录，最后删 metadata；失败留下原路径正文与可能残留的 meta-only，需按 original_path/hash 对账，不盲目再次 restore。故障注入证明 metadata 在正文已移动后的目录 sync 失败时仍在。
8. Notebook/通用 move 中断可出现源与目标同 inode 双名；检查两名内容与引用后显式完成或回退。不宣称 rename/move、正文/metadata、文件/SQL 引用是一个事务。跨 root/跨设备迁移、目录 move 通用化、SQL 受管附件 staging/reference/GC 均仍属后续合同。

## 真实验证记录

后续主代理复核：一次 P2c 复跑移入后台后与 P3a 编辑重叠，结果 **42/48 通过、6 失败**，出现编辑中间态的 import/缩进错误。
该次失败保留，不作为验收证据。P3a 完成后暂停所有代码编辑，主代理直接同步执行本节批次入口：
**当前 SQL/storage 50/50、文件业务 10/10 全通过**，包括机制 26/26、事务 19/19；无未完成后台验证。
此后批次在完整验证结束前不得启动共享文件的下一批编辑。

入口：[selftest_files.py](../../storage/storage-ops/selftest_files.py)、[verify_oc_files_batch.py](../../storage/storage-ops/verify_oc_files_batch.py)。WSL 仓库虚拟环境执行 `-B storage/storage-ops/verify_oc_files_batch.py`；后者同步调用原[完整 SQL 批次](../../storage/storage-ops/verify_oc_sql_batch.py)，未删减任何旧案例。

| 实际运行 | 结果 |
| --- | --- |
| 新文件自测初版 | 27/27 |
| 首轮完整回归 | 文件业务 9/10，SQL/storage 47/48；失败均为 Context 旧错误字符串不一致 |
| 修复措施 | 在 text facade 恢复原错误文案，不修改既有测试断言、安全策略或 SQL 机制 |
| 扩展文件自测 | 31/31，含真实无特权 UID 的 permission denied，无 skip |
| 末次定向复验 | 同 31 项加入 fd 无泄漏、锁 symlink/硬链接、EXDEV 和超限 CRLF 不丢尾正文断言后仍 31/31；Notebook adapter/domain/surface 3/3 |
| 全量通过轮次 | 文件业务 10/10；SQL/storage 48/48，0 失败；P2a 26/26，P2b 19/19 |
| Desk 原套件 | 正文 ETag/CAS、并发、路径/保留名、quota/trash、审计共 33/33；浅层 metadata 3/3 |
| 静态门禁 | 本批 22 Python 文件 AST、清单 JSON、证据 20 个本地链接、限定路径 Git diff --check 通过；检查文件无编辑器诊断；旧 atomic_file 生产 import 消费数为 0 |
| 清单末次复验 | P0 只读 preflight 自测 28/28，原关闭条件/只读约束未削弱 |

31 项新合同涵盖：多 spawn CAS 仅一个成功；多线程跨实例重入；shared upgrade/反锁序红例；fork 锁继承清理；Desk/Project 嵌套共享锁及跨进程阻塞；root/祖先/叶 symlink 和两种交换窗口；root 身份替换；FIFO；路径跨根/保留名；16 MiB 流且 tracemalloc 峰值低于 6 MiB；超限/短写/零进度/磁盘满/权限/file-parent fsync；发布前后子进程突然退出；no-clobber move/mtime/delete CAS；move 中断双名；trash/restore metadata 关系；Memory 并发 heading/plain append；Catalog 不消除 symlink；机械退役 AST 门禁；Windows unsupported 故障关闭。

末次审阅还修复 Notebook 超限 CRLF 原始字节被截断读取后，换行归一化缩小而可能误覆盖未读尾部的问题；编辑前先按完整 `size` 拒绝，红例验证原始超限正文逐字节保留。

文件业务 10 项为 Desk domain/use-cases、Context Role、Work Context、Memory use-cases/append-domain、Notebook adapter/domain/surface、platform boundaries。SQL 批次另覆盖 Project/Goal/Information/Account 等原全量入口。测试隔离 HOME 下 Prefect cold-import 发出创建目录失败警告，相关 cold-I/O 断言仍通过；没有改第三方压警告，没有读取真实 home。

崩溃测试是子进程在替换边界 `os._exit`，不是整机断电或真实磁盘满实验；ENOSPC/fsync 用故障注入，权限拒绝另有真实 chmod 红例。Windows 是 fail-closed 合同检查，未做 Windows 正向文件功能认证。不能把这些结果当生产恢复演练或全仓所有测试通过。

## 退役表及 P4 剩余事项

| 接缝/旧路径 | 本批状态 | 关闭条件 |
| --- | --- | --- |
| atomic_file / persistence 包文件函数 exports | 纯转发，已发现内部消费者直接 import Storage | P3/P4 外部 import 库存为零后删除 exports；YAML renderer 仍属应用 |
| `file_lock(path)` / `write_text(path)` | 单一 Storage 实现，显式 legacy sidecar 兼容 | Account/Schedule 等 P3 writer 停主写，剩余声明 writer 显式 FileStore/CAS 接线并验证后删路径兼容函数 |
| ContextTree | 只保留文本语义，已无独立文件机械 | P4 各领域用同能力；不是把纯业务 facade 当第二基础层删除 |
| 中央 Project 的 FileStore 委托 | 已共享 Desk root write.lock、CAS 和持久化，正文未搬 | **尚绕过 Desk quota/free-space/trash/audit 高层政策**；P4 注入有授权 principal 的 Desk policy writer，保留 Project ETag/ref 适配，验证两个入口配额/冲突/trash 后退出直接写 |
| Project `_legacy_tree` fallback | 保留历史 reader，未自动判定旧数据可删 | 完成 old-only/new-only/equal/conflict 清单、唯一内容迁移、P1 恢复与 native writer 核验，再显式停 fallback；不能仅因新锁通过而关闭 |
| Memory/Notebook 旧 writer 锁协议 | 新代码已共用 FileStore | 获准窗口排空旧进程再同代启动；旧 sidecar/temp 保留，删除另获批准 |
| Notebook 原生入口 | OC 操作已共用机制；native/Git/Obsidian 不受 OC 锁约束 | P4/P1 明确备份时停写或快照/降级一致性，不声称 fenced native editor；不强搬 Vault |

P4 还需受管附件 SQL 引用/staging/GC 合同、目录 move 通用化按需评审、跨 root 映射/冲突清单、只读文件挂载策略和恢复/对账工具。本批不实现机器状态迁 SQL、生产窗口、真实远端恢复或 Ops 编排。资源清单的 files retirement gate 保持未关闭。

## B01–B12 核对

- 单机 SQLite+本地文件不变；零新增服务/一级目录，无 provider 私有实现改动。
- 通用机制在现有 Storage，业务权限/配额/trash/标题/分类在原 owner；正文/Git/native 形态保留。
- 不双写、不自动清历史材料、不宣称全系统 checkpoint 或文件/SQL 事务；生产 P1 恢复与停写批准独立。
- 已实施与未完成分别记录：P2c 文件机械收口成立，P4 政策/旧路由退出及生产放行尚未成立。
