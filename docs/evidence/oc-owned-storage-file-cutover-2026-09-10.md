# P4：文件政策、显式切换与旧入口退役

## 状态与范围

在 `refactor/oc-owned-storage-convergence` 原工作树保留 P0–P3b，实施 P4 调用、政策、迁移工具和隔离测试。未 commit/push、部署、停服务、读取真实业务库/home/凭证或迁移生产数据。实际测试日期为 2026-09-11，沿用批次命名日期。

**本地实现不等于生产放行。生产 BLOCKED**：P1 远端取回/空目标恢复、真实写者/native 编辑器冻结、全量历史路径清单、冲突和旧 trash 对账、权限/挂载复核、同代部署和显式 activation 均未在线执行。Account 只读 WAL 生命周期原阻塞保留。

依据：[执行计划 §8/9](../briefs/oc-owned-storage-execution-plan.md)、[P2c 原语证据](oc-owned-storage-files-2026-09-10.md)、[P3b Team/Usage](oc-owned-storage-team-usage-2026-09-10.md)。没有新增服务、对象平台、一级目录或 SQL migration；历史 **20 条注册 schema** 未修改。唯一 SQL migration 注册仍是 [registered_schemas](../../oc_app/bootstrap/storage.py)。

## 1. 中央政策与权限

- [ProjectContextStorage](../../oc_app/modules/project/context_storage.py) 删除 `_legacy_tree` 和 read-missing/list-empty fallback。新数据缺失只报缺失，不回读历史数据。
- 中央六文种经 [DeskContextFiles](../../oc_app/modules/project/desk_context.py) → 同一个 [Desk](../../storage/desk.py) 高层 writer，涵盖 quota、free reserve、CAS、mkdir、trash、restore、审计；不是只共享锁。ContextTree 只保留文本规则、1 MiB write/4 MiB append、标题和裸 SHA-256/ref 适配。
- Context `expected_etag=None` 原无条件写语义保留：在同一 Desk exclusive lock 内取得当前 ETag，再调用 Desk 条件写；Workspace 的 None/create-only wire 语义不变。显式 stale token 在 mkdir/写前拒绝。quota 仍计入 trash。
- [应用装配](../../oc_app/bootstrap/services.py) 将同一 DeskFactory 注入 Workspace/Project。Project 的受信任 `authorize(slug, write) -> principal_id` 回调检查项目存在、owner policy、归档状态，取得实际 caller；没有 request 参数可指定 founder 或 owner。保留 shared-team-v1 已认证成员可访问项目文档的语义，不擅自换为 allowed_projects 过滤或 founder-only。
- Workspace 仍先检查 founder scope；名字叫 `founder` 但无 founder 权限不能访问。Project 子树 restore 拒绝另一项目/文种的 trash，路径校验拒绝 traversal。Python 内部能力不是同进程恶意代码隔离沙箱；授权边界是可信 composition + 已认证应用入口。
- activation 中显式记录 **custody owner**；Desk 的 `principal` 始终是真实 actor。trash metadata 的 owner 用于跨入口恢复，另存 `deleted_by`，不冒充 founder。低层 Desk 默认 owner=principal 的既有独立实例合同保留。
- Desk 审计 sink 接入真实 Audit SQL，通过 [严格 Desk ref 校验](../../oc_app/modules/audit/domain/receipts.py) 接纳 percent-encoded Unicode/空格路径，不放宽其他 ref 校验。保存 actor、操作 evidence、target_ref，不保存正文；audit 失败仍是 `DeskAuditError(committed=True)`，不伪称回滚文件。

保持的路由：Project notes/resources/memory 继续各自 Catalog FileStore；Goal、Task 仍各自 context tree；Memory/Notebook 保留 native Markdown、heading、mtime CAS、capture/trash。confirmed project-git 仅返回原生 workspace 路由并拒绝中央镜像写，不把 public Workspace 误指 Desk。底层 P2c 原语未重做。

## 2. 唯一 authority registry 与工具接口

继续使用 [storage.activation](../../storage/activation.py) 的现有 manifest，只增加 `context-files` scope，**没有第二个路由 registry**。SQL schema ledger、文件 import receipt 和 activation 是不同证据，不互相代替。activation 读写现委托既有安全 fd/原子持久化；runtime 读取不会创建锁。其他历史 scopes 不自动授予新 scope。

[DeskFactory](../../oc_app/modules/workspace/adapters/desk.py) 每次访问校验 scope、格式、authority、owner 和激活时 root device/inode；缺少 activation、错误 mount、删除/换空根都 fail closed，不创建替代空 Desk。root 重建/恢复后的 inode 变化必须走单独获批恢复验证/重新激活，不能复制旧 manifest 就当恢复通过；本工具不自动重绑已激活的新根。

CLI：[migrate_context_storage](../../storage/storage-ops/migrate_context_storage.py)。公共离线实现：[context_cutover](../../storage/context_cutover.py)。CLI 默认操作 `plan`：

| 操作 | 已实现参数 / 前提 | 输出/效果 |
| --- | --- | --- |
| `plan` | 必需 `--storage-root`、`--plan`、`--owner`；选择 `--fresh` 或明确源 | 只读源/目标，独占创建 0600 计划 artifact；stdout 只有 digest/counts |
| 源选择 | `--legacy-desk ABSOLUTE_ROOT`；重复 `--project-docs SLUG=ABSOLUTE_DOCS_ROOT` | 仅映射一个人工选定旧 principal Desk、指定项目六文种；不枚举其他 principal/项目/home |
| 非空目标 | `--allow-nonempty` 必须在审核 plan 时显式给出 | 只接受逐条相等/审核追加；conflict 一律拒绝；fresh 非空始终拒绝 |
| `import` | `--approved-plan-digest`、`--writers-frozen` | 同一 Desk 锁，独占逐文件复制，hash/fsync/mode/mtime 验证；import receipt，不激活 |
| `verify` | 原计划和原源/目标仍存在 | 重新源/目标对账；将独立 import receipt 标 verified；**该步骤写控制 receipt，不是只读媒体 API** |
| `activate` | 审核 digest、frozen writers、verified receipt、未漂移目标 | 记录唯一 `context-files` authority；不启动服务、不改源、不删除 |

`initialize_fresh(catalog, owner=...)` 是明确新部署/临时夹具操作，内部依次 plan/import/verify/activate；不在 runtime constructor/startup 调用。计划文件必须在数据源/目标外，含私密路径/hash，不能作为公开日志。CLI `--help` 与四阶段子进程已在临时树测试。

### 安全、等价和中断合同

1. old-only/new-only/equal/conflict 按逻辑目标路径列出，带 Desk ref、源映射、SHA-256、size、mode、uid/gid、mtime、ctime、device/inode、布局/转换版本、容量；mtime 仅用于保真与漂移，**绝不选胜者**。
2. 只读 inventory 使用 DirectoryBoundary/open_file_at，不创建源锁、不跟随 root/ancestor/leaf symlink，拒绝特殊文件、硬链接/重复源、非规范路径、重叠源目标、映射冲突、未知文种。读取可能改变 atime，不宣称 atime 不变。
3. 支持的是同 UID/GID、私有普通目录/文件的明确迁移。ACL/xattrs、Git 元数据、非空历史 trash、残留 temp/未知内部材料 **显式拒绝，需要 owner 单独对账**；不 copy 丢弃隐藏恢复材料。绝不自动 chmod 源、迁 home/provider/Vault。目录 mtime 不作为内容等价条件；文件 mtime 原样保留。
4. 导入在写之前校验全部待迁权限和默认 Desk 总 quota、单文件限制/free reserve；不为冲突覆盖目标，不按计划外追加。import 期间普通 runtime 未激活不能访问半成品。
5. 独立 `.oc-storage/context-import.json` 是一份 import checkpoint，不是 authority registry。开始/每个文件完成后保存 target snapshot digest；第一次 apply 要严格匹配 plan，重跑仅接受精确 checkpoint，不能以“已经等价”接受计划后悄悄写入的数据。
6. 任意源漂移、既存文件/目标 root 身份或权限漂移、receipt 不匹配、验证后任何目标变化都拒绝。完成 import 后重跑幂等，不回退 verified 状态。同 plan 可重复 activation；不同 plan 不覆盖既有 authority。
7. 若进程恰好在正文已发布但 checkpoint 尚未持久化时失败，目标和 checkpoint 不同，**停止并要求只读 recovery plan/人工恢复**，不盲重试。源一直保留；本工具不承诺跨多个文件的原子事务。
8. `writers_frozen` 是操作者确认，不是工具自动证明已停写；同一 activation registry 的管理变更需要单一管理员窗口，禁止并发 provider/layout/cutover 管理操作。不会自动停栈或改变 native 编辑器。

## 3. SQL 引用附件事实检查

当前没有发现 **SQL 决定可见性、文件保存独立受管附件 payload** 的 OC-owned consumer，因此“immutable attachment staging → SQL reference commit → delayed GC”对当前附件链路标 **not applicable**，未空建对象表/对象服务/自动 GC。

这不等于“没有任何跨介质引用”：

| 实际链路 | 分类 / 当前保证 |
| --- | --- |
| [KnowledgePromotion](../../oc_app/modules/project/application/knowledge_promotion.py) 与 [SQL repository](../../oc_app/modules/project/adapters/objectdb_knowledge_promotion.py) | SQL 保存 draft_ref/source_refs/target_ref 和 approval receipt，Task/Project Markdown 是独立可编辑原生正文。propose 先写 Task draft 再保存 proposal；decide 先 Desk 写再 SQL revision。不是 SQL 权威附件、不是跨介质原子提交。既有 provenance/exact-match 重试恢复保留；SQL 失败后孤立 draft/已写正文需 owner 对账，不 GC、不从 SQL 反向覆盖正文 |
| [Team taskset_path](../../oc_app/modules/team/adapters/sql_state.py) | SQL reviewed taskset 先成为机器 authority；按需导出 mode 0400 provider 输入，文件破坏后从 SQL 重建。单向 export，不是文件附件 authority |
| [Team Draft](../../oc_app/modules/team/application/service.py) | `body` 是 pending/decision 机器记录里的 YAML proposal；审批校验 YAML mapping、保存决策，不直接改原生技能文件。与 status/revision 原子保存有业务意义，不为外置而重写流程 |
| [Acquisition](../../oc_app/modules/team/application/acquisition.py) / [Ops](../../oc_app/modules/team/application/ops_service.py) | proposal/evidence/skill_md 是待审变更信封或运行结果；catalog skill_body 为独立 native 声明。读取声明、构建隔离 provider 输入与审批记录不是正文双主 |
| Workspace/Task session/Automation references | 指向外部 workspace/provider run/session，不是 OC 附件存储；不扫描私有 provider 介质 |

核对覆盖 OC schema 注册、原 ObjectDB 声明、Project promotion writer/reader、Team SQL/export/Draft/Acquisition/Ops、Information/work refs 的源码搜索。没有读取生产行；未知外部 consumer 和历史异常 payload 仍为生产盘点门。未来新增真正 SQL 权威附件必须实现 staged immutable/reference commit 合同，不能借此 N/A 跳过。

## 4. 只读与恢复边界

- Live FileStore/Desk 的协作锁要求可写内部 lock；检测只读 mount 明确 `NotImplementedError`，没有使用可写 mount/`immutable` 绕过。当前只读 architecture 的已知 consumer 是 Account SQL，不是中央文件正文；未声称支持只读 live Desk。
- 新 [file_recovery.plan](../../storage/file_recovery.py) / [plan_file_recovery CLI](../../storage/storage-ops/plan_file_recovery.py) 对显式冻结根只读、无锁文件创建。列出 temp、staging、trash meta-only、meta+payload、missing meta/payload、hash conflict、restore 后残留 meta、同 inode 双名；输出含私密路径/hash，需受控保存。
- recovery 没有 apply/delete/GC 参数。清理必须另行批准并由 owner 执行；plan 不授予删除权限，不自动发布 temp、不推断 staging 是无引用垃圾、不自动 restore。
- P2c `FileDurabilityError(committed=True)` 保留，文件发布与审计/SQL/metadata 不声明一体原子。恢复测试明确先保留 receipt、读 plan，再由现有受控 restore 恢复。
- native 编辑不服从 OC 锁，CAS 只检测已观测变更，最终检测/发布间仍有 native 竞争窗口。备份等级仍区分：全部写者冻结、已验证文件系统快照、未冻结的降级 capture。Vault/Git dirty/untracked/LFS/submodule 未强搬，跨 root 目录 move 没有真实 consumer 则不泛化。

## 5. 退役清单

- 当时 atomic_file 和 [persistence exports](../../oc_app/platform/persistence/__init__.py) 不再转发 file_lock/write_text，仅 YAML renderer 保留；P5 后零消费者残留删除，替代为 [FileStore](../../storage/files.py)。本页测试仍为当时记录。
- [Storage files](../../storage/files.py) 的旧 path-based file_lock/write_text 及公共 exports 已删除；原 FIFO/重入/持久化案例转为验证现有 FileStore/lock_at，没有删测试入口。Account facade 内同名 helper 是 SQL 事务业务兼容，不是旧文件机械。
- [storage.paths](../../storage/paths.py) 去掉 OC JSON ledger/suggestions reader/writer 路径，仅保留 provider-home facade；历史导入走显式 owner_import/context_cutover。旧 learner 正常指令已改为 SQL publication。
- [P0 清单](../../storage/core/oc-owned-resources.json) 按真实代码更新，files retirement gate 仍要求真实恢复、停写、唯一数据/引用对账；未宣称生产历史目录已退役完成或可删除。

## 6. 验证记录

环境：WSL Ubuntu、仓库虚拟环境 Python 3.14.7；Linux `/tmp` 合成树/SQL，隔离配置，无真实 provider/网络操作（既有套件包含 loopback fake HTTP）。每个测试命令均同步等待退出，未与编辑重叠。

- 新 P4 合同 20/20 最近定向通过：包括政策/授权、全 genre/notes/resources、跨入口并发 CAS、native ETag、CLI 四阶段、old/new/equal/conflict、权限/源目标漂移/断点、挂载丢失/替换、真实 SQL audit、trash/restore 和持久性恢复。
- 首轮完整回归真实结果：文件 10/10，SQL/storage 49/51；Audit 尚未接纳 Desk ref 和请求身份夹具缺 activation 两项失败。已修复实际接线及显式 fixture，没有降低 founder/CAS/assertions。
- 第二轮完整回归发现 `verify` 锁内补丁缩进错误：文件 8/10、SQL/storage 46/51；TeamUsage 17/17。等待两批同步退出后修复缩进及逐目录/文件 checkpoint 位置，再通过 8 文件 AST 和 P4 20/20（47.397 秒），未在运行测试时编辑。
- 最终重新同步执行 [verify_oc_files_batch](../../storage/storage-ops/verify_oc_files_batch.py)：**SQL/storage 51/51、文件业务 10/10，失败 0**，没有删除入口。其中 relational 26/26（88.456 秒）、transactions 19/19（60.279 秒）；P2c FileStore 与 P4 切换自测入口均通过。
- 随后同步执行 [verify_oc_team_usage_batch](../../storage/storage-ops/verify_oc_team_usage_batch.py)：**17/17，失败 0**，含 P3b 合同 22/22（45.534 秒）。两批最终退出码均为 0。
- 既有冷装配测试出现隔离临时 Prefect home 创建警告，OTLP 故障注入输出预期 persistence gap；对应测试通过，不将告警解释成生产可用性证明。

未执行：全系统 E2E、真实只读 live 文件挂载正向支持、生产切换/数据删除、远端备份取回/完整灾备、真实 native 写者协调。生产只允许在这些门独立获批后推进。
