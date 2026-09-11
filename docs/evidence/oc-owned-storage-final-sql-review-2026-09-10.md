---
doc: evidence
title: "P5 SQL / Account / 生命周期独立复核"
status: draft
last_reconciled: "2026-09-11"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# P5 独立复核结论

**本地 SQL/Account 修复和指定回归完成，生产独立 mount/身份验收仍未放行。**

- 保留工作树 P0–O1；没有 commit/push、部署、生产数据/环境/secret 读取或迁移。
- Git 经 WSL Ubuntu，测试全部同步完成。仅改 SQL/Account、实际 host 启动接线、测试与本独立证据；未改 Team/Usage 业务、File 原语、Ops、provider 或历史 SQL migration 声明。
- 四个名字含 Team 的 CLI/worker **仅补公共 SQL startup 和同实例传递**，不修改 Team 实现。Single Facade 测试补其原有 Team 路由需要的显式空数据集夹具，不是本批实施 Team。
- 虚拟环境实际解释器为 `.venv/bin/python`，版本 **3.14.7**；请求中的 `.venv/bin/python3.14.7` 不是现有文件。Linux 临时夹具位于 `/tmp`，UID **1000**，SQLite **3.53.1**。
- 原始证据保留：[Account/Schedule](oc-owned-storage-account-schedule-2026-09-10.md)、[SQL](oc-owned-storage-sql-2026-09-10.md)、[事务](oc-owned-storage-transactions-2026-09-10.md)。其当时 BLOCKED/测试数字不追改为本次结果。

## 逐条审查判定

| 审查项 | 判定与实际处理 |
| --- | --- |
| 生产只有 schema check，漏 Catalog 激活 | **确认**。带 Catalog 的 [StorageRuntime.check](../../storage/runtime.py) 先校验已有 `OBJECT_DB_SCOPE`，再做 schema/FK/WAL 只读检查；冷 configure 不读业务数据。 |
| 应再建 owner/provider activation 体系 | **不采纳**。已有 layout activation、migration ledger、owner verified/active 各司其职；只复用 `object-db`，不要求 provider scope，也不把 schema init 变成数据集激活。 |
| 新安装/导入如何放行、旧证据怎么办 | [bootstrap](../../oc_app/bootstrap/storage.py) 提供显式 `activate_sql_storage`；[SQL CLI](../../oc_app/hosts/cli/storage_sql.py) 的 activate 要求 mode/source digest/人工 approved。现有 layout-v2 verified fresh/migrated 证据继续接受，无强迫补新 receipt；layout-v1 继续走原显式升级，不自动修复。 |
| Account(factory A, ProjectAPI B) 串库 | **确认并修复**。新增 [Account SQL Project view](../../oc_app/modules/account/adapters/project_view.py)，从真实 ProjectApplication/SQL repository 验证路径和 migration 身份，拒绝外库、活动 connection 和任意 tagged duck object，重建同 factory 只读 view，后续修改原 application 不会重定向已绑定 verifier。 |
| supplied AccountStore 绕过 runtime 冲突 | **确认并修复**。[configured_auth](../../oc_app/bootstrap/authentication.py) 即使 supplied store 非空仍校验 runtime/catalog；Credential/Session verifier 显式 project override 同样验证。非 Catalog 默认路径的明确 runtime 仍按其路径传递，不重新猜默认 DB。 |
| fake seam 可任意 cast 绕过 | **收紧**。唯一生产接受的 fake 是显式 `InMemoryAccountProjects`，只含 JSON 数据，不包装任意回调/真实 API。测试 helper 的 materialize 是测试代码中的明确决定，生产没有通用 trust/cast 开关。这不是抵御恶意 Python monkeypatch 的沙箱。 |
| authentication_read 跟随 symlink / TOCTOU | **确认并修复预检**。[AccountStore](../../oc_app/modules/account/adapters/sql_store.py) 检查 DB、WAL、SHM 的 no-follow stat、普通文件、不同 inode；既有 DirectoryBoundary 从 `/` 遍历祖先，拒绝 symlink/FIFO/目录。发现 bootstrap 的 resolve 会先擦掉 DB 路径中的 symlink，已保留 SQL lexical path。失败统一脱敏文案。 |
| 预检应完全锁住 native SQLite | **不承诺**。SQLite 仍自行按文件名打开；metadata check/open 之间及目录替换存在竞态。配置根/祖先需由部署权限信任；Catalog 已规范化的安装根不是不可信用户路径。最终零写强制边界始终是只读 OS mount，不是预检或 query_only。 |
| 最后 writer 关闭删除 sidecars | **确认且可本地修复**。当前 Python 支持公开 `Connection.setconfig(SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, True)`；统一 `_open` 对 managed writer、migration、reader 设置并 getconfig 验证。正常最后关闭不清 WAL/SHM；无 keeper 也能 readonly-first。 |
| 新配置可能令 WAL 无界增长 | **补协议和门禁**。见下节：autocheckpoint、journal size reuse、显式 PASSIVE/RESTART、长期 reader 压力 admission；不采用 unlink/TRUNCATE 或 immutable。 |
| writers_frozen 布尔必须不可伪造 receipt | **不采纳平台化建议，明确人工边界**。maintenance 命令 explicit approval 是操作者信任边界；工具不能证明所有历史 binary/native writer 已停。保留已批准 plan digest、源指纹、目标逐字段比对和事务内激活，不造全局 freeze 服务。 |
| BoundAdapter 本身必须重写 | **未证实，保留设计**。同步操作的 ContextVar set/reset try/finally 隔离正确；追加 A/B、内部抛错后的恢复与无绑定拒绝。原多进程 device/credential/permission 原子测试仍通过。没有发现本范围生产 users/credentials 调用存在未绑定而转回 JSON 的路径；不凭推测重写领域。 |

## 实际 host 和生命周期边界

- 主服务、Architecture、Information delivery 已调用 `runtime.check()`，因此统一增强直接生效。
- Automation 的 main/dispatch 已 check；补 execute-task 与 HITL reconciler 独立 flow，防止绕过 resident main 启动。
- 补 Project portfolio/suggestions、Founder conditions、Team usage/suggestions CLI、Team usage/OTEL worker 的 **host-only SQL** 启动门；Account users CLI 同样检查。
- 新独立测试动态调用 **14 个 host/flow 入口**，在 check 失败时阻断后续执行；另保留原 service/worker startup 测试。
- ApplicationServices、Automation builder、auth builder 仍冷装配；只在明确 lifecycle/host startup 做业务 I/O。
- SQL init/upgrade 和 owner plan/apply/verify/activate 是维护入口，不要求先通过运行态物理激活（否则无法首次初始化/导入）；owner authority 仍独立验证。Project Intent Dream 不消费本地 SQL，不加无意义的数据库门。
- path-only `storage_runtime(path).check()` 是显式 schema-level 兼容机制；生产 host 通过 `configure_storage` 得到带 Catalog 的 runtime。SQL CLI check 现在代表完整 startup，不能拿它代替未激活目标的 schema-only 检查。

## WAL 生命周期与兼容合同

实现：[relational](../../storage/relational.py)、[migration lifecycle](../../storage/migrations.py)。

1. 全受管连接设置 NO_CKPT_ON_CLOSE；migration 在显式 WAL 切换后进入 WAL read 并 PASSIVE checkpoint，确保空安装也建立 sidecars。不修改 migration SQL/checksum/user_version。
2. 每个 writer 明确 autocheckpoint **1000 pages**、journal_size_limit **16 MiB**。短连接反复关闭不再靠最后 close 清理；默认 auto checkpoint 仍工作。
3. `factory.checkpoint()` 默认 PASSIVE，返回 busy/frames/checkpointed，未追平的帧不可称为完全 drain；`restart=True` 做 bounded RESTART，busy 明确可见，CLI 返回 blocked/2。**不删 sidecars、不用 TRUNCATE**。RESTART 后 WAL 重用时 journal_size_limit 才回收 allocation，不把 checkpoint 成功误称为立即 shrink。
4. 当前业务使用的 transaction/UoW 在 WAL 超过 **64 MiB** 时先尝试有 busy_timeout 上界的 RESTART，长 reader 阻塞则拒绝新事务。低预算真实测试验证 pinned reader → busy → 新写拒绝 → reader 关闭 → checkpoint/reuse → 恢复。
5. 这是写入 admission，**不是严格磁盘 quota**：单事务/并行已入场事务可超预算；直接 raw connection SQL 不受该 admission 包装。大事务、长 reader、容量/告警与人工重试仍需运营约束。没有自动无限重试或丢弃已提交数据。
6. `requires-python >=3.11` 声明没有偷偷改动，但 **本 OC SQLite 生命周期现在要求 Python >=3.12 且实际链接的 SQLite 暴露此 dbconfig**。不支持时在打开/创建 DB 之前明确 blocked，冷构造和非 SQL 包用途仍可运行；Python3.11 SQL 使用是明确兼容限制，升级前必须核验，不能把包安装成功当 SQL 运行兼容。
7. 隔离下载的 **Python3.12.14 / SQLite3.53.1** 实测 setconfig/getconfig、最后关闭、readonly-first、真实 bind-ro/EROFS、更新撤销和 RESTART 后重连通过；临时解释器自动清理，未安装默认 Python、未改 venv/镜像。**这不是部署 python:3.12-slim 实际镜像的 SQLite 认证**，实际镜像版本/编译项仍待生产窗口核验。
8. 未管理/旧 binary 最后 close 仍可能删 sidecars；新增负例真实复现并拒绝认证，不创建替代文件。旧 writer 不能跨时间版本自动获得新配置，维护合同必须停完旧写者后只启动支持的新 writer。现有未受此工厂管理的备份/native 工具与恢复操作须在批准窗口单独核验，不能保证它们绝不清 sidecars；需要时显式 upgrade/checkpoint 重建生命周期，绝不由只读 verifier 修复。

## 人工停写与激活原子性

[owner_import](../../oc_app/bootstrap/owner_import.py) 本批未改其实现：

- plan digest 覆盖 dataset、源字节指纹、原目标摘要、目标路径、schema 身份、empty/转换版本；apply/activate 核验批准 digest 并重读来源。
- 目标非空仅逐字段等价接纳；目标漂移拒绝，不 append/覆盖。原源漂移、checksum 和 schema baseline 测试保留。
- verified marker 和导入行同事务；activate 在一个 UoW 内重验 marker/源/目标，再更新 active；新增 commit 故障注入确认 state 仍为 verified，之后明确重试成功。
- source 指纹的读取不能防止检查结束后另一个**旧** writer 又修改源。操作者必须从最终源取样到核验/激活结束持续保持旧写者停止，隔离旧源、禁止新旧双写。`writers_frozen=True` 是对该合同的人工声明，不是密码学证明或全系统锁。
- 不篡改历史 binary，不引入文档拒绝的全局 freeze/checkpoint 平台；数据库 maintenance lock 仅协调遵守协议的维护者，不是生产停写的替代物。

## 真实测试记录

入口：[完整 files 批次](../../storage/storage-ops/verify_oc_files_batch.py)、[SQL 动态批次](../../storage/storage-ops/verify_oc_sql_batch.py)、[P5 独立合同](../../storage/storage-ops/selftest_final_sql_review.py)、[真实 readonly mount](../../storage/storage-ops/selftest_account_readonly.py)。

| 执行 | 真实结果 |
| --- | --- |
| 初始 NO_CKPT 探针 | Python3.14.7，PASSIVE/RESTART/最后 writer close/最后 reader close 保留 WAL+SHM |
| P5 首轮 | 6/8；一个新测试错写旧返回值，另一个揭示 bootstrap resolve 擦除 symlink，分别修测试/真实实现 |
| bootstrap 补丁工具缩进问题 | AST 发现；局部 patch 未保留缩进，完整小函数替换后 AST/运行通过；未隐藏失败 |
| 首轮机制回归 | 25/26；旧 CLI fixture 缺新增显式激活。保留原断言并补激活前拒绝/后通过 |
| 全量第一次 | files10/10 + SQL52/52；额外两 HTTP 被缺 object-db activation 正确拒绝，补 fixture 不降门 |
| **最终完整 files/SQL** | **files10/10、SQL52/52、失败0；1268.74s**。机制26/26（100.946s）、事务19/19（62.806s）；包括原 checksum/activation 明细、AccountSchedule14/14、readonly5/5、P5 9/9 |
| 最终 Account/Schedule 专项 | **8/8**：domain-policies、permissions、credentials、device-authorizations、domain、Schedule domain/transport、Account HTTP（62.77s） |
| 额外 Single Facade | 启动修复后暴露夹具未激活其查询的 Team 数据集，返回503；仅补显式 empty fixture，**最后通过（82.21s）**，不改 Team 或 HTTP 200/权限断言 |
| 最后独立复验 | **P5 9/9（41.714s）**、**真实 readonly5/5（15.187s），0 skip**；Single Facade 同一同步执行末尾通过 |
| Python3.12 兼容探针 | **3.12.14/SQLite3.53.1，UID1000，真实 bind-ro/EROFS/lastclose/readonlyfirst/commit/revocation/checkpoint PASS** |
| 最终静态审计 | **28 Python AST、16 本地证据链接、限定文件空白/WSL git diff --check 全通过**；核心编辑器诊断无错误；migration registry 仍20项 |

最后一次全量之后仅修改 Single Facade 的测试 setup（没有改生产实现/全量批次内容）；之后复跑该 HTTP 与两份独立合同，未把它说成第三次重跑全部52入口。完整回归两次都覆盖全部旧 SQL 和 File 自测，未删除旧测试或 checksum/activation 断言。

真实 mount 使用 unshare user+mount namespace，namespace root 映射宿主 UID1000；另有直接 UID1000 chmod0444/0555 测试。实际写返回 EROFS；没用宿主 root、可写挂载、immutable、stale replica 或生产数据。覆盖 sidecar 单独缺失/共同缺失、旧 writer cleanup、managed lastclose、无 keeper 只读先启动、后续短写提交、撤销及时可见和 checkpoint/reopen。

HTTP 启动超时仅隔离 harness 显式90秒，默认20秒不改，不声称20秒 SLA 通过。Prefect 在隔离 HOME 的目录警告保留，测试禁用 telemetry，未改 provider。所有子进程测试结束后已回收，无未完成后台测试。

## P5 汇总可引用结论与未验收门

- **已修复/验证**：Catalog startup 缺门；显式 Account/Project 与 supplied auth 跨库冲突；no-follow metadata；受管 SQLite lastclose/read-only-first 生命周期；安全 checkpoint/压力失败关闭；独立 tests/证据。
- **未采纳**：不可伪造全局 freeze receipt 平台、重写整个 BoundAdapter/Account、重复 owner/provider activation、不可验证的预检零竞态承诺。
- **兼容需披露**：Python3.11 的 OC SQL fail-closed；旧 unmanaged writers 仍可破坏 sidecar 可用性；schema migration 20 项顺序/checksum 保持，owner activation 未被 Catalog activation 替代。
- **仍 BLOCKED 的生产验收**：实际部署镜像 SQLite/配置、独立挂载身份/UID/GID/0600可达性、生产重启/备份/恢复与 native writer 协调、P1远端恢复和批准停写窗口。这里只解除本地 managed-writer 技术阻塞，不代替生产放行。