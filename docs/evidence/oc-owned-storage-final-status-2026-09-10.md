---
doc: evidence
title: "OC 自有存储 P0–P5/O1 最终执行状态"
status: local-implemented-production-blocked
last_reconciled: "2026-09-11"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OC 自有存储最终执行状态

## 结论与权限

**本地工程已实施，SSH增量后的最新 full 98/98通过；下文97/97保留为上一源码快照的完整历史验收。生产仍 BLOCKED。**
O1 后续新增显式 pinned SSH Git，真实 loopback 网络验证与新源码完整 full 结果单列于
[SSH 网络层证据](oc-owned-storage-remote-git-2026-09-10.md)，不把旧97与新增测试拼数。
没有生产授权：未读真实 env/DB/token/provider 私有数据，未部署/停生产服务/改真实 cron，
未 commit/push/fetch 源码或联系其远端。已有 P0–O1、P5SQL、P5FileOps 工作保留；
用户未跟踪 .claude/team 不纳入扫描/清理/提交。新增一级目录为零，历史 ADR/provider 内部不改。
早期宽源码检索曾返回 provider/upstream 调用行，随后收紧为遍历前剪枝；没有读取真实 provider 状态，
不把整段会话声称为“从未看过 provider 源码”。兼容核对只另读 Contexture 公开包 metadata，未修改其实现。

WSL Ubuntu 仓库同路径，实际解释器为 `.venv/bin/python`（3.14.7），并无名为 python3.14.7 的文件。
本轮另在 /tmp 隔离准备 CPython3.12.14/3.11.16 与兼容探针依赖，未替换 venv/默认解释器；
**准备过程下载过测试解释器/依赖**，旧完整验证本身不下载，Python 网络限制为 loopback，Git 仅 file。
后续 SSH 测试库也只隔离安装到 /tmp；新增网络测试在仅 lo 的独立 netns 内运行，未连接真实远端。
临时 GPG 口令和 bare Git commit/push 是 fixture，不是生产 key/远端或源码提交。

## 全阶段本地实现与证据

| 阶段 | 当前实现 | 证据 / 尚未完成生产部分 |
| --- | --- | --- |
| P0 | OC 资源/写者/退役清单、只读显式隔离 metadata preflight | [P0](oc-owned-storage-implementation-2026-09-10.md)；真实路径、容量、写者、override 未获准 |
| P1 | SQLite backup API + 受控文件材料、verify、空目标 restore | [P1](oc-owned-storage-recovery-2026-09-10.md)；真实离机 payload、key、领域恢复未验收 |
| P2a | 唯一 managed SQLiteFactory、显式 migration、结构/checksum/failclosed | [SQL](oc-owned-storage-sql-2026-09-10.md)；生产镜像/旧 schema 核对待做 |
| P2b | 15 原 Repo/host 同工厂、Information+Outbox 真 UoW、lease token | [事务](oc-owned-storage-transactions-2026-09-10.md)；旧 worker drain/同代发布待做 |
| P2c | FileStore 安全 fd/锁/CAS/fsync/stream；文本 facade 委托 | [文件](oc-owned-storage-files-2026-09-10.md)；native 写者/实盘窗口待做 |
| P3a | Account 逐 users/invite/credential/device 行、Schedule ownership SQL；独立 import/activate | [Account/Schedule](oc-owned-storage-account-schedule-2026-09-10.md)；旧源/身份/部署认证待做 |
| P3b | Team 逐机器记录、Usage event/cursor/status SQL，同事务 CAS；单向 taskset export | [Team/Usage](oc-owned-storage-team-usage-2026-09-10.md)；来源重叠、推送缺口接受、旧写者盘点待做 |
| P4 | Project/Workspace 同一 Desk policy/actor；无旧 docs fallback；文件 plan/import/verify/activate | [P4](oc-owned-storage-file-cutover-2026-09-10.md)；真实唯一内容/trash/native 对账待做 |
| O1 | owner recipe 编排、GPG 密文 file/显式 pinned SSH Git、取回/解密/restore、失败回执、verify-only cron | [原O1](oc-owned-storage-ops-recovery-2026-09-10.md)、[SSH补齐](oc-owned-storage-remote-git-2026-09-10.md)；HTTPS/LFS不支持，生产remote/key/window未验 |
| P5SQL | Catalog startup gate、Account Project 同库、managed WAL lastclose/read-only-first、pressure/checkpoint | [SQL 终审](oc-owned-storage-final-sql-review-2026-09-10.md)；本地技术问题已修复，实际镜像/UID/mount 未验收 |
| P5FileOps | 预置共享只读锁、no-clobber restore、source 身份、Ops binding/解密级 verify | [FileOps 终审](oc-owned-storage-final-files-ops-review-2026-09-10.md)；生产 native/权限/恢复/观察未做 |
| P5 final | AST 单一边界门+精确例外+mutation；去重串行/source lock 验收；当前文档/版本声明/Catalog 分类 | 本文最终结果区；不把本地通过写成生产完成 |

## 本次 P5 代码与分类审计

- [边界门](../../storage/storage-ops/check_owned_boundary.py) 自动发现 OC owner Python，排除 provider/upstream、
  fixture 目录与私有状态；无需为新 owner 文件更新白名单。connect 别名、执行型 DDL/PRAGMA、旧 mechanics import、
  Storage→业务反向 import、central root env 和直接文件写均检查。
- [例外](../../storage/storage-ops/owned-boundary-exceptions.json) 绑定精确路径、symbol、AST 表达式和出现次数，带 owner/reason。
  owner schema 字符串不是运行 DDL；恢复/显式 import/native 导入/fixture/control receipt 精确登记。
  新调用、同表达式复制、移动函数、过期例外均失败；不批量放行旧 pathguard 的 18 项。
  静态解析不是任意动态 Python 的完整证明，动态 dispatch/新介质必须代码审查及运行合同补充。
- 去掉 Goal/Project Repo 每次写入探测 context_json 的旧 PRAGMA 分支：冻结 schema 不含该列，
  strict lifecycle 原本拒绝异构 schema，不能声称支持未知旧布局。没有改 20 migrations 的 SQL/checksum。
- 删除无生产消费者的旧 atomic_file YAML 残留；测试改断言模块已不存在。保留 ContextTree 文本 facade、
  Account/ownership 业务接口与仍有消费者的 Team SQL aliases，不以文件名像 legacy 就误删领域。
- [Catalog](../../storage/core/layout.yaml) 保留 32 ID/地址、provider 声明及 layout_version 2。
  旧 platform JSON、project suggestions/docs、usage ledger 标 recovery/normal_read=false；Team 正常文件用途为 derived taskset export。
  [资源清单](../../storage/core/oc-owned-resources.json) 同步逐 owner SQL、legacy recovery、新 export 与 active gate。
  同根旧 Team 文件仍是恢复材料，不可按 derived 整树删除。**未改任何旧 activation digest，也不声称生产旧 layout 自动兼容。**
- 机器大 JSON 审查：Account 逐实体/列，Team 逐 Draft/run/routine/promotion/acquisition/taskset/learning/suggestion 记录，
  Usage 逐 event/cursor/status；不是把旧整份 ledger 存为一个 SQL blob。复合偏好、approval body/proposal/evidence 是业务 payload，
  不为形式上的外置重写业务；独立 Markdown/native 保留。taskset export 不读回 SQL，无双主。
  原 SQL doc/payload 亦按实体/消息/receipt 粒度，不宣称所有嵌套字段已关系化。
- 主 [pyproject](../../pyproject.toml) 的 OC 最低 Python 修为 >=3.12，并显式补 jsonschema。
  OC/Automation 既有 python:3.12-slim 镜像补同一 Catalog 依赖，未构建部署；Contexture vendor 自身 >=3.11 不改，
   Contexture 的既有版本约束和本地 source 依赖不变，不替 provider 声明 Python 版本。
  实际镜像安装 pin/Contexture依赖及 SQLite 编译能力必须另行构建验证，本地 venv 通过不等于镜像通过。

## 统一验证入口与计数口径

[verify_owned_storage.py](../../storage/storage-ops/verify_owned_storage.py) 默认 full，`--list` 展示精确 argv/group。
命令模板（本地隔离验证，不涉及生产）：

```text
.venv/bin/python -B storage/storage-ops/verify_owned_storage.py --help
.venv/bin/python -B storage/storage-ops/verify_owned_storage.py --tier quick
.venv/bin/python -B storage/storage-ops/verify_owned_storage.py --tier full --python312 <prepared-python3.12> --python311 <prepared-python3.11> --compat-deps <isolated-PyYAML-directory> --ssh-test-deps <isolated-AsyncSSH-directory>
```

完整清单展开旧 SQL/storage 53 + 新边界/harness 两自测、file 10、TeamUsage 17、Account 专项/HTTP、
Ops37/10/cron/plan/catalog、layout 红例和两个真实 Python probe。P4 20、P5SQL9、P5File8 已在 Storage 组内，
**不将嵌套测试数与入口数相加**；重叠 argv 执行一次且保留两组 membership。未减少旧测试。
测试以干净 HOME/root、临时 DB/树、local HTTP/GPG/file Git 执行；stdout/stderr 每行即时输出，失败保留日志/exit 并停止。
SSH 增量另注册唯一 Ops/SSH loopback 入口；该入口及 server/trampoline/transport 都纳入 source-start/end。
只给该入口显式注入测试库并通过 unshare 的 user+net namespace 限制到 loopback，不依赖 ambient 网络开关。
source-start/end 包含未跟踪源码、tests、schema/layout/recipes/metadata（不含证据 Markdown/真实 .env/DB/provider）
的 SHA256 和 mtime/ctime/size；增加/删除/修改/编辑后恢复都使本轮 invalid。source lock 不是抵御恶意时间戳篡改的安全边界。
所有子进程组 wait/reap 完成后才写 summary，不用 CPU time、sleep 或轮询作为完成证据。

### 上一轮完整实际结果（SSH 实现前，历史保留）

最终同步完整轮 **97/97 个去重入口，0失败，1775.755秒**；所有子命令退出后才记录。
日志在 WSL 临时目录 `/tmp/oc-owned-acceptance-p_lto5kr`，含逐项001–097日志、完整 argv/group/exit 的 summary.json、
source-start/end.json。日志为本机临时验收材料，不是源码提交或长期远端证据。
开始/结束摘要均为 `6e5725b15e22e0a68e4cc5faf6280b1291d8db287ee6459734bacf7fcdb5ea7b`，
**940 个源码/声明文件，changed=[]，status=passed**；结束后的只读审计再次计算一致。
当时本证据、brief 和历史链接更正不在被测 source 集合内；当时收尾未编辑被测代码/owner README/schema。
后续 SSH 实现修改了 source，旧摘要不再代表当前源码；新的 full 必须整轮重跑并另记证据。

| 完整轮实际覆盖 | 结果（分组会重叠，不相加） |
| --- | --- |
| SQL/storage 原53 + 两个新增门禁/harness入口 | 55/55 |
| 原 file-business / TeamUsage / Account-HTTP | 10/10、17/17、9/9 |
| boundary / harness / layout + layout-red | 2/2、1/1、2/2；静态558文件/57精确表达式例外/0错误，9门禁红例、5harness测试、12layout红例 |
| P0 / Catalog / owner backup / FileStore | 29/29、27/27、40/40、31/31；58数据集，32stores |
| relational / transactions / Account-Schedule / readonly | 26/26、19/19、14/14、5/5 |
| TeamUsage 专项 / P4 / P5 SQL / P5 File | 22/22、20/20、9/9、8/8 |
| Ops 原 / 新 / cron / deploy plan / startup catalog | 37/37、10/10，后三入口均exit0 |
| 真 CPython3.12.14 / 3.11.16，SQLite3.53.1 | 两入口exit0；3.12显式建库/写/撤销/lastclose/只读成功；3.11打开前拒绝且不建文件 |

97份日志没有 unittest skipped 标记；真实 Account/File chmod + bind-ro 合同执行，无平台 skip。
完整轮保留旧 provider admin 的**合成临时 fixture**自测，不代表读取或迁移真实 provider。
主程序/HTTP在3.14.7运行；3.12只跑上述SQL机制探针，不宣称整套业务或生产容器均已在3.12验证。
源码 mutation 使用真实子进程修改独立临时源码，子命令exit0但整轮status=invalid/退出1，未触碰正式源码。

收尾：任务改动及未跟踪新增文件 **177 Python AST、4 JSON**解析通过；当前25份相关Markdown的693个本地链接、
行尾空白与 WSL `git diff --check`通过，IDE对新增门禁/探针/清单及本轮代码无错误。
初始215个状态路径与最终231个对比，没有原有状态路径消失；新增16个均属本任务，
唯一原有状态类型变化是无消费者 atomic_file 从修改变为删除。用户 .claude/team 仍原样未跟踪；
无provider/vendor/upstream改动路径、无新增一级目录。不声称工作树干净，也没有reset/clean或源码提交。
未留下匹配本任务验收/测试入口的子进程；不是以系统CPU或用户其他服务状态推断完成。

调试失败如实记录：首次 AST 变量展开过度耗时被终止后修成有界；补丁删除未落盘/缩进失真后核实修复；
误将3.12 ABI依赖注入3.14定向环境导致 jsonschema import 失败，分离环境后通过。不是生产问题或被隐藏的通过。
第一完整轮在第23/97的P0清单校验失败（新增recipe JSON不在旧扩展名合同），22过/1败、摘要一致，
日志 `/tmp/oc-owned-acceptance-cprqw8xb`。精确允许两份owner recipe且新增拒绝任意JSON/provider引用反例后，
从第一项完整重跑得到上表结果；未复用失败轮通过数。旧 quick 为5/5，不拿它替代full。

## 准确 CLI 与未来生产顺序（以下仅模板，未执行）

### SSH增量后的最新 full（整轮重跑）

最终同步 **98/98、0失败、1900.312秒**；日志 `/tmp/oc-owned-acceptance-nychmcea`。
945个source文件起止摘要均为 `b9f4f289eb40fbd29f51244e075bc0e484ccdf5009cb068f92995f92a7d54d64`，
`changed=[], status=passed`，结束后只读复算一致。第96入口真实loopback SSH13/13，
第97/98为既有3.12/3.11探针；其余所有原入口均重跑，没有拼接历史97。
新增实现、严格SSH策略、测试隔离和逐项证据见[网络层报告](oc-owned-storage-remote-git-2026-09-10.md)。
本轮之后只写docs证据，不再改被测source；HTTPS/LFS unsupported，生产remote/key/window仍未验。

### 未来生产顺序

已在隔离 HOME 实际核实 SQL/owner/file/preflight/Ops CLI 的 `--help`，没有编造 freeze/deploy 参数。
用获准绝对路径替换占位符，plan artifact/receipt/sources/key locator 放私密位置，不入源码 Git。

1. **外部备份配置 + 获准 metadata**：确认 owner sources、唯一资源/全写者、容量/RPO/RTO、私有远端/key 托管和取回。
   Ops 支持私密 file 与显式 SSH Git，须独立配置身份引用和 pinned known_hosts；HTTPS/LFS 暂不支持。
   真实离机还须批准的 remote/key/window/ACL/配额，并真实取回恢复；本地 loopback 不能代替该 gate。
   P0 CLI 只支持隔离 metadata，不要把真实生产根伪称 isolated：

   ```text
   .venv/bin/python -B storage/storage-ops/preflight_oc_owned.py
   .venv/bin/python -B storage/storage-ops/preflight_oc_owned.py --root <isolated-metadata-fixture> --isolated --source store:oc.object-db=<relative-fixture-db>
   .venv/bin/python -B ops/recovery/cli.py plan --config <private-config> --job oc-owned
   ```

   P0 正常阻塞返回2，不是生产放行；metadata 生产采集需单独获准 owner 程序。
2. **freeze**：只暂停本批 OC API/worker/CLI/cron/sync/native 写者并排空；记录每个身份/版本，不能广停 provider 全栈。
   无自动 freeze CLI；`--writers-frozen` / `--source-stopped` 是人工确认，不是自动停写证明。
3. **old backup + 验证可恢复**：按旧格式完整 sources 捕获，保证 window 覆盖所有 writer；可信 receipt 独立保管。

   ```text
   .venv/bin/python -B ops/recovery/cli.py run --config <private-config> --job oc-owned --apply --source-stopped --approved-window
   .venv/bin/python -B ops/recovery/cli.py verify --config <private-config> --job oc-owned --run-id <backup-run> --verification-level decrypted-owner-verify
   .venv/bin/python -B ops/recovery/cli.py restore --config <private-config> --job oc-owned --run-id <backup-run> --target <new-isolated-root> --apply --approved-window
   ```

   这些适用 file/显式 SSH 发布合同，不代替真实生产远端 gate；恢复目标须不存在，父目录私密。
   restore 后另执行 owner 权限/正文/ref/业务探针，默认无投递/采集/provider 副作用。
4. **explicit schema init/upgrade**：新库或无 ledger 完整合法基线用 init，已登记合法前缀用 upgrade，不两者盲跑。

   ```text
   .venv/bin/python -B -m oc_app.hosts.cli.storage_sql init --database <approved-db>
   .venv/bin/python -B -m oc_app.hosts.cli.storage_sql upgrade --database <approved-db>
   ```

5. **owner imports/verify/activate**：四 owner 独立审批。Account sources 为 users/credentials/devices，Schedule 为 ownership；
   Team 为 drafts/ops/learning + 明确 acquisition/taskset/suggestions；Usage 为 `events:<source>/cutover` + `cursor:<scope>/sweep`。
   无真实空数据证明不得用 `--empty` 替代缺源。

   ```text
   .venv/bin/python -B -m oc_app.hosts.cli.owner_storage plan --dataset <account|schedule|team|usage> --database <approved-db> --source <name>=<frozen-absolute-file> --plan-file <new-private-plan>
   .venv/bin/python -B -m oc_app.hosts.cli.owner_storage apply --dataset <dataset> --database <approved-db> --plan-file <private-plan> --approved-plan-digest <reviewed-digest>
   .venv/bin/python -B -m oc_app.hosts.cli.owner_storage verify --dataset <dataset> --database <approved-db> --plan-file <private-plan>
   .venv/bin/python -B -m oc_app.hosts.cli.owner_storage activate --dataset <dataset> --database <approved-db> --plan-file <private-plan> --approved-plan-digest <reviewed-digest> --writers-frozen
   ```

6. **file plan/import/verify/activate**：只选明确旧 Desk/项目，非空目标必须计划阶段审批 `--allow-nonempty`，冲突不自动择新。

   ```text
   .venv/bin/python -B storage/storage-ops/migrate_context_storage.py plan --storage-root <root> --plan <new-private-file-plan> --owner <custody-principal> --legacy-desk <frozen-desk> --project-docs <slug>=<frozen-docs>
   .venv/bin/python -B storage/storage-ops/migrate_context_storage.py import --storage-root <root> --plan <file-plan> --approved-plan-digest <digest> --writers-frozen
   .venv/bin/python -B storage/storage-ops/migrate_context_storage.py verify --storage-root <root> --plan <file-plan>
   .venv/bin/python -B storage/storage-ops/migrate_context_storage.py activate --storage-root <root> --plan <file-plan> --approved-plan-digest <digest> --writers-frozen
   .venv/bin/python -B storage/storage-ops/plan_file_recovery.py --root <frozen-file-root>
   ```

   file verify 更新控制 receipt，并非完全只读媒体调用；recovery plan 无 apply/delete/GC。native/非空旧 trash/ACL/外部对象需独立核验。
7. **Catalog scope**：文件上一步授予 context-files，SQL 单独 object-db；不能复制旧 digest 冒充新验证。

   ```text
   .venv/bin/python -B -m oc_app.hosts.cli.storage_sql activate --database <approved-db> --storage-root <root> --mode migrated --source-digest <reviewed-physical-cutover-digest> --approved
   ```

8. **readonly/check**：实际镜像/UID/GID/0600、独立 ro mount、managed lastclose/readonly-first/撤销/重启/备份流程。

   ```text
   .venv/bin/python -B -m oc_app.hosts.cli.storage_sql check --database <approved-db> --storage-root <root>
   .venv/bin/python -B -m oc_app.hosts.cli.storage_sql checkpoint --database <approved-db>
   ```

   checkpoint 可明确 `--restart` 在受控 reader gap 执行；busy 返回2，不能 TRUNCATE/unlink 侧车或用 immutable。
   check 是完整 startup（含 Catalog），不是给未激活目标的 schema-only 接口。
9. **定向启动同代 OC 消费者**：批准确切镜像/进程清单，先读/受控写，再后台。没有交付可乱用的全栈 stop/start 模板；
   Ops clean-rebuild/up.sh 不是本次迁移默认步骤。未知外部消息先对账，不重放 provider 副作用。
10. **观察 + new-format restore**：旧源只读隔离，记录旧写0、新写、认证/锁/WAL压力、Usage source/cursor/丢重、文件CAS与对账。
    新格式 sources/owner version 重新 backup→取回→解密→空目标restore→业务探针；更新受控run/cron引用，保留窗口/删除须批准。

## 剩余生产 gates / DoD

- [ ] 获准真实 metadata/数据规模/唯一内容/全部 API/worker/cron/native/跨机器 writer 清单。
- [ ] 外部备份目的地/访问方式/配额、密钥托管、可信配置/sources/receipt 独立保存；真正离机完整 payload 取回/解密/恢复。
- [ ] 实际镜像依赖、SQLite dbconfig、UID/GID/只读 mount/sidecar/备份和 unmanaged writer 生命周期。
- [ ] 经批准 freeze/old backup、schema、逐 owner 导入等价、文件冲突/唯一内容、activation、旧源 quarantine。
- [ ] 定向同代部署/API/worker/CLI/cron/native 协调；不广停 provider。生产客户端 smoke/full E2E 未运行。
- [ ] RPO/RTO/空间/停写/观察预算、真实 observability、字段/ref/权限/外部副作用对账、新格式恢复。
- [ ] 保留与删除批准；有新凭证撤销/计量/正文后不能拿旧快照宣称无损回滚。

| 决策 | 本地落实 | 生产边界 |
| --- | --- | --- |
| B01 单机 | SQLite多进程/UoW，不增HA/分片/服务 | 负载/停写预算未测 |
| B02 OC范围 | OC机器状态SQL；外部引用不复制第三方业务真相 | 真实来源身份/范围需批准 |
| B03 第三方自治 | 无provider内部修改，source/endpoint只在OC接线 | 不授权provider迁移/全栈停机 |
| B04 SQLite+本地文件 | 原位机制收口，无PG/ORM前置 | 实际SQLite镜像/挂载未验 |
| B05 按语义选介质 | 逐机器记录入SQL；业务payload/native正文保留 | 旧独有内容/体量未扫描 |
| B06 native保留 | Notebook/Git/Markdown和明确锁限制 | native编辑器不受flock保证，需freeze |
| B07 不吞领域 | 20 owner migrations/48表；Storage只机制 | 各owner独立导入与业务验收 |
| B08 Git真实payload | file与显式pinned SSH的真实GPG密文push/clone/decrypt/restore | HTTPS/LFS unsupported；生产离机/key/window门blocked，不再把SSH代码缺口归为配置问题 |
| B09 owner/Ops分离 | trusted recipe/独立运行，无全系统checkpoint | 覆盖不齐/全系统恢复未完成 |
| B10 先保护再单主 | schema/import/verify/activate分离，无双写/fallback/自动删除 | oldbackup/freeze/切换/newformatrestore未做 |
| B11 外围生命周期 | budget/spool/client不强迁、不宣称可丢 | 外围闭包/恢复纳入实际盘点 |
| B12 继承Storage | 无新增一级目录；零consumer机制残留删除、领域facade保留 | 不改旧activation摘要冒充布局兼容 |

生产 B08/B10 及上线/观察门未满足，不能宣称总目标全达成。只剩上述真实生产权限/输入时应停止并交主代理验收，不自行放行。
