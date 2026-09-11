---
doc: evidence
title: "OC owned storage P3a：Account 与 Schedule SQL 本地实施"
status: draft
last_reconciled: "2026-09-10"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# P3a Account / Schedule 实施与交接

## 结论、范围与安全边界

- 分支 `refactor/oc-owned-storage-convergence`，保留既有 P0–P2c 工作；**未 commit/push、未部署、未停生产服务、未读取真实 env/token/业务文件、未执行真实导入**。没有修改 Team、Usage、provider、Ops 实现。
- Git 全部经 WSL Ubuntu；测试使用仓库 Python **3.14.7**，Linux 临时夹具与本地回环 HTTP。所有本页测试同步完成，无未完成后台测试。
- **Account 与 Schedule 的 SQL 代码、独立导入工具和本地验证已交付；生产 Account 切换明确 BLOCKED。** 不以测试全部通过表示只读重启生命周期已解决。
- 最终完整 [files 批次](../../storage/storage-ops/verify_oc_files_batch.py)：文件业务 **10/10**；其调用的完整 [SQL 批次](../../storage/storage-ops/verify_oc_sql_batch.py) **50/50**，包括原 P2c 48 入口和新增 2 个 P3a 自测入口。
- Account/Schedule 全部 8 个专项入口通过；额外 Single Facade HTTP 最终通过。末次补强后 P3a owner 合同 **14/14**、真实只读合同 **3/3**再次通过。
- P1 远端取回/解密/恢复、真实源指纹、真实写者停写、部署身份/权限/SQLite 镜像与单主窗口仍未执行，不能放行生产。

依据：[执行计划 §6/§9](../briefs/oc-owned-storage-execution-plan.md)、[P2b 交接](oc-owned-storage-transactions-2026-09-10.md)、[P2c 交接](oc-owned-storage-files-2026-09-10.md)。历史证据不改写成当前结果。

## 实际代码和接线

### Account

- [sql_store.py](../../oc_app/modules/account/adapters/sql_store.py) 提供 `AccountStore(factory=runtime.relational, connection=None, project_api=...)`，基于既有 `SQLiteRepository`；`adapter(module)` 返回实例绑定业务入口。构造不做 DB/文件 I/O。
- users、invites、credentials、devices 逐行入表；用户身份、状态、密码算法/盐/hash/参数、epoch、权限 profile/revision、时间均为独立 SQL 列。仅 overrides、preferences、project 列表等复合业务字段使用 JSON；**没有整份用户或 credential ledger blob**。
- 原业务计算保留：scrypt/SHA-256、外部 token/session 格式、邀请 TTL、同用户邀请码替换、最后 owner 保护、epoch、权限 revision/CAS、triage、credential kind/scope、PKCE 与 device TTL。没有创建 session 表或额外持久化明文 token。
- 旧算法仍使用内存行集合完成业务变换；写回比较逐行差异，只 insert/update/delete 变化行，**不重写独立 JSON 文件、不清空整表、不 INSERT OR REPLACE**。目前用户/凭证查询仍可遍历行集合，不声称已做高吞吐查询优化。
- 写临界区统一 `BEGIN IMMEDIATE`，嵌套操作借用同一连接；device `exchange` 调用 credential `issue` 与 consumed 更新处于一个 UoW。发证后异常，两表全回滚；调用者不得在 issuer 中加入外部副作用或 await。
- SQL PK/FK/unique 保持身份：用户 ID、邀请码 hash、device user_code/authorization hash、credential digest；live credential `(owner,kind,label)` 部分唯一索引。重登记不能使已撤销 digest 复活，异 owner/kind/label 冲突拒绝。
- [ApplicationServices](../../oc_app/bootstrap/services.py) 的 Account、device、ProjectAPI 绑定自己的 factory；不再配置模块级 `_project_api`。session secret/TTL 在实例装配时捕获，也可显式注入，不在 HTTP 每请求重新读环境。
- [认证装配](../../oc_app/bootstrap/authentication.py) 传独立 `AccountStore` 与只读 Project Repository view；Session/Credential verifier 每次重新读实时状态，不 audit、不 DDL、不初始化。SQL 故障向外传播，不变成匿名、空用户或后续 migration verifier 成功。
- `credentials_configured(store=...)` 只判断显式配置存在，不用 DB 错误表示“未配置”。Account 前缀 token 以及库中已有的非前缀 provisioned digest（包括 revoked tombstone）不能转入 legacy fallback。
- 全局函数仅在显式 `with bind(store)` 的 ContextVar 兼容范围使用；无绑定即拒绝，另一 app 构造不会改变它。活动连接不跨线程/进程；实例 adapter 内嵌调用必须同 factory，跨库拒绝。
- users 管理 CLI 改为必需 `--database`，只操作已激活库。旧 `configure_project_api` 明确报错引导实例注入；旧 ledger `selected` 不再接受 JSON 路径。旧 admission reconcile 仅审计，apply 退役且回执不输出 hash 前缀。

### Schedule

- [ownership.py](../../oc_app/modules/schedule/adapters/ownership.py) 的 `SqlScheduleOwnership(factory=...)` 只持 OC `cron:job_id → owner`；Hermes job/cron 数据没有搬迁。
- [filesystem.py](../../oc_app/modules/schedule/adapters/filesystem.py) 仅旧类名 alias，factory 必需，无文件 I/O；[adopt_system_jobs.py](../../oc_app/modules/schedule/adapters/adopt_system_jobs.py) 接受同 Repository、显式 manifest/provider，CLI 必需 `--database`。
- claim 同 owner 幂等，异 owner 拒绝覆盖；release 保留原应用授权边界并支持显式 `expected_owner` 条件。provider 操作仍归原应用/provider adapter；不在导入时调用或创建 job。
- 不调用旧 ownership JSON，旧文件损坏/存在均不能改变 runtime authority。未激活 Schedule 不能假装空 ownership。

## Schema 生命周期和权限

- [bootstrap/storage.py](../../oc_app/bootstrap/storage.py) 在历史 16 migrations 末尾追加 `account.v1`（依赖 `messaging.v2`）、`schedule.v1`（依赖 `account.v1`）。**总计 18 migrations、33 owner 表 + 1 migration ledger**。
- 7 张新表：`oc_account_user/invite/credential/device/authority`、`oc_schedule_ownership/authority`。顺序依赖只是共享 schema prefix；两个数据集有独立 source、plan、receipt、activation，不共用数据切换事务。
- 原 15 个 v1 与 `messaging.v2` checksum 不改；旧 16-ledger 库显式 upgrade 追加 2 个；冻结无 ledger v1 基线仍要求完整核验，登记 15 baseline 后应用 3 个追加 migration。原表、未知表、user_version 保留。
- schema init/upgrade **不激活 Account/Schedule**。普通构造/读取不自动建库、建表、导入或 bootstrap owner。
- Account 显式 apply 要求当前 UID 拥有普通 DB/sidecar，收窄为 **0600**；后续 sidecar 继承 DB 权限。这是敏感 authority 切换的明确权限动作，不在 verifier 内执行。共享数据库的其他进程 UID/GID 访问必须在生产窗口核验；未设计自动放宽到 0644。
- Account binding 拒绝位于 `users` 路径下的库，保持平台身份不能由用户 home writer 控制的边界。安装目录、挂载与 ACL 仍需实际部署审计。

## 导入合同与操作接口

入口：[owner_storage.py](../../oc_app/hosts/cli/owner_storage.py)，模块 `oc_app.hosts.cli.owner_storage`；核心 [owner_import.py](../../oc_app/bootstrap/owner_import.py)，转换分别归 [Account owner](../../oc_app/modules/account/adapters/migration.py) 与 [Schedule owner](../../oc_app/modules/schedule/adapters/migration.py)。本轮只在合成夹具运行。

| 阶段 | 明确输入 / 行为 |
| --- | --- |
| schema | 先由既有 SQL CLI 显式 init/upgrade；owner CLI 不代做 |
| plan（默认） | 必需 `--dataset account或schedule --database ABSOLUTE_DB`；Account 用三个 `--source users=... / credentials=... / devices=...`；Schedule 用 `--source ownership=...`；不扫描 root、不自动读取环境 overrides |
| 空部署 | 明确 `--empty`，不可同时带 source；缺文件不能当空部署。Python 隔离夹具可明确调用 `initialize_empty(dataset=..., factory=...)` |
| 计划文件 | plan 可用 `--plan-file` 独占新建 0600 受控 artifact；包含源路径和目标摘要，不含行/token/hash 列表，不能发布到普通源码 Git |
| apply | 使用同一 `--plan-file` 和 `--approved-plan-digest`；重读来源并校验 digest/版本/factory/schema、目标漂移；单 owner UoW 原子导入并登记 verified marker |
| verify | 重新读取相同来源，逐字段规范化等价比较，包括身份、hash、epoch、权限、时间与撤销，不仅计数；不输出比较值 |
| activate | 同 plan digest、`--writers-frozen`、仍匹配已验证数据；同一事务内复核并改 marker 为 active。布尔确认不是工具替人停写/备份或生产授权 |
| quarantine | 原文件不改写、不移动、不删除；runtime 无 fallback。只读隔离、旧写者为零和后续删除由批准窗口执行并另留证据 |

- 解析拒绝坏 JSON、重复 key、NaN、错误顶层版本/字段、坏行、重复身份、未知 Account 核心字段、孤儿引用和非法 hash/时间/权限。未知真实历史格式须由 owner 明确新增转换，不能吞成空数据。
- 源通过既有 `DirectoryBoundary` fd-relative/no-follow 只读打开，拒绝祖先/叶 symlink、特殊文件及读取中漂移；单文件 64 MiB 明确预算，超限需重新设计批次，不能静默截断。
- 导入 ID 绑定 dataset、源字节摘要和转换版本；plan 同时绑定 factory 路径、schema 和原目标摘要。来源空白变化也算漂移。同输入/未变化目标可重跑；已激活后新写入导致不等价，拒绝重新覆盖。
- 非空目标策略仅**全量逐字段完全匹配**，没有自动 append/合并/覆盖。匹配后补 marker 可幂等；任何行冲突拒绝。单事务无部分导入断点；失败全部回滚，再显式重试。
- 过期 device 时间原样导入，runtime TTL 拒绝，不延长、不复活。原密码哈希/算法参数原样保存，不重 hash 密码。
- CLI 错误仅输出脱敏 refusal，不输出 sqlite cause/源行；stdout receipt 只有 dataset、转换版本、整体源/plan 摘要和计数，不含路径、用户、credential/invite hash 或 token。hash 等价在进程内以摘要常数时间比较。
- 历史环境路径优先级只保留在 P0 的旧来源记录；SQL runtime 不使用这些 override。迁移操作者必须把最终已审核源显式列入 plan；不凭非空环境触发迁移，不由 CLI 猜旧目录。

## 独立只读 architecture：实测与生产 BLOCKED

[selftest_account_readonly.py](../../storage/storage-ops/selftest_account_readonly.py) 在 **WSL/Linux UID 1000，SQLite 3.53.1**：

1. 临时目录 0555、DB/WAL/SHM 0444；普通无特权 UID 读取真实 Account credential 成功。已打开的正常 writer 更新 revoked，读侧新连接立即拒绝；checkpoint truncate 后重连仍看到撤销。
2. `unshare --user --map-root-user --mount` 可用；独立 namespace 对临时目录 bind + remount ro，实际写入返回 **EROFS**。namespace UID0 映射宿主无特权 UID，不是宿主 root；另一个 chmod 测试保持普通 UID1000。没有改生产/宿主挂载。
3. mount ro 时活跃 WAL 认证成功、另一进程写撤销立即可见、checkpoint/reopen 保持新值。最后 writer 关闭删除 sidecars 后，认证为 **STORAGE_BLOCKED**。
4. WAL 与 SHM 各自缺失、二者均缺失均拒绝且不创建新 sidecar。未设置 immutable、未复制 snapshot、未改可写挂载、未用旧 JSON。

**技术阻塞真实存在：** SQLite mode=ro 在缺 WAL/SHM 且目录不可写时原始探针返回 `SQLITE_READONLY_DIRECTORY`。当前 verifier 在打开 DB 前检查 sidecars，缺失即失败关闭；它不能保证在可写目录上的检查/open 竞态绝不触碰 SHM，**真正不写文件的强制边界必须由只读挂载提供**。正常 live WAL 读取仍可能涉及 SQLite SHM reader marks，不能声称只是业务只读就等于所有文件零写。

本轮没有改变共享 Storage 工厂、引入 keeper 服务或放宽挂载。默认短连接 writer 可能在最后 close 清理 sidecars；HTTP 正向夹具显式持有一个正常临时 writer 连接，仅测试活跃 WAL 条件，**不代表默认生产启动/重启可用**。生产必须单独评审可靠 sidecar 生命周期或替代认证接线、验证实际镜像/UID/GID/0600 可达性、重启及只读恢复；不满足时保持 Account 切换 blocked。P1 远端恢复和安全单主窗口同样保留。

## 实际测试记录及失败处理

| 执行 | 结果 |
| --- | --- |
| 最初 Linux 只读探针 | UID1000 / SQLite3.53.1；sidecar 存在 + 新撤销 + checkpoint 可读；缺失原生 SQLITE_READONLY_DIRECTORY；unshare 可用 |
| 新 owner 首轮 | 9/9；随后 CLI/配置/fallback 扩展 12/12 |
| 全 SQL 首轮 | 48/50；两个套件失败共三条，仅固定 migration/装配数量断言未更新，不是隐藏通过 |
| 修正后定向 | P0 28/28；P3a 9/9；P2a 26/26；P2b 19/19 |
| 完整 files + SQL 通过轮 | files 10/10，SQL 50/50；P2a 26/26（79.743s），P2b 19/19（55.993s）；当时新增 owner 12 项、readonly 2 项 |
| Account HTTP 初轮 | 缺 sidecar 安全拒绝；加入明确 live writer 夹具后暴露 SQL NULL preferences 与旧缺省语义差异，修正 decode 后原 triage 断言通过 |
| 全 owner 专项 | domain-policies、permissions、credentials、device-authorizations、domain、Schedule domain/transport、Account HTTP 共 8/8 |
| 额外 Single Facade | 首轮旧夹具未激活 Account 返回500；补显式空初始化/活跃 writer 后通过，未改授权断言 |
| 末次增强复验 | owner **14/14（50.170s）**；readonly **3/3（7.867s）**；Single Facade HTTP **通过** |
| 最终静态核对 | 203 Python 文件 AST、P0 JSON、证据 18 本地链接、限定路径 WSL Git diff --check 均通过；检查核心文件无编辑器诊断 |
| 最后只读 UoW 补强 | verifier 拒绝借用活动写事务/旧快照；定向跨进程撤销用例 1/1（8.359s），真实 readonly 3/3（9.580s）再次通过；未把此定向复验说成重跑整个50入口 |

启动预算只在隔离 HTTP harness 显式 `OC_TEST_STARTUP_TIMEOUT=90`，默认 20 秒未改，不声称满足 20 秒冷启动 SLA。所有测试结束后回收临时服务子进程。Prefect 在隔离 HOME 冷导入发出创建目录警告；未修改 provider 压制警告。末次定向禁用 telemetry；未调用真实 provider。

扩展覆盖：三 spawn 邀请仅一次、权限 CAS 仅一次、device 发证+consume 仅一次、credential 撤销仅一次；回滚无半发证；完整字段/旧权限 schema 转换、幂等、源漂移、坏 JSON/坏行、非空精确匹配、CLI plan 默认不写 authority、权限0600、多 app/配置隔离、过期不续期、SQL 故障禁止 fallback、Schedule owner 冲突/adoption/权限拒绝/独立 activation。

Panel 端到端和 Distribution launcher 两个夹具已更新显式注入，但**本轮未执行这两个额外入口**；不把它们计入通过数字。既有完整 SQL 批次中的 Distribution binding 已执行通过。没有声称全仓所有测试、生产挂载或真实恢复通过。

## 给后续批次的接口与剩余门

1. 配置仍从 `configure_storage` 选一个 Catalog/runtime；Account/Schedule 各传同一 `runtime.relational`，不可重新从旧 JSON store ID 推断数据路径。
2. bootstrap registry 顺序冻结到 18 条；后续 migration 继续追加。schema ledger、owner authority/import receipt、layout activation、backup receipt 分开管理。
3. Account 旧算法模块不是默认全局 DB；新消费者使用 `store.adapter(users/credentials/device_authorizations)`，兼容 CLI 可显式 `bind(store)`，禁止跨 await 持写事务。只读 verifier 用实例，不得传带活动写连接的业务 UoW。
4. 部署前补齐真实旧覆盖路径/唯一内容、P1恢复、全 writer freeze、source final digest、实际逐字段校验、只读权限和重启生命周期。两 owner 独立批准/激活，不能把 Schedule 放行当 Account 放行。
5. 新密码、权限、邀请、撤销或 ownership 写入后，旧 JSON 已过时：默认前向修复；不得回滚旧 credential ledger 或删除 SQL marker 假装未迁移。旧材料仅只读隔离，删除另行批准。
6. [P0 清单](../../storage/core/oc-owned-resources.json) 只追加本批七表和旧路径读写退役事实；所有生产关门条件保留。P4、Team/Usage/provider/Ops 均未借本批推进。

## B01–B12

保持单机 SQLite+本地文件、零新增一级目录/服务；领域持 schema/业务算法、Storage 持机制；不改第三方 authority，不搬正文/native，不双写/fallback，不自动停写/清旧数据；真实备份和独立恢复门仍未关闭。Account 只读故障明确阻塞，不通过削弱安全默认来换取绿色验收。