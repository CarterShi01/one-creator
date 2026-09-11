---
doc: evidence
title: "O1 Ops 薄备份编排：本地代码、CLI、加密 Git payload 与恢复证据"
status: local-verified-production-blocked
last_reconciled: "2026-09-11"
branch: refactor/oc-owned-storage-convergence
---

# O1 Ops 薄备份编排实施证据

## 结论

依照[执行计划 §10](../briefs/oc-owned-storage-execution-plan.md)，交付实际代码和可执行 CLI，
不是仅设计。本轮没有源码 commit/push、部署、停服务、真实网络远端访问、生产 crontab 安装、
读取真实 env/DB/home/token 或安装系统软件。只在 WSL Ubuntu `/tmp` 生成自包含 fixture。
**本地 O1 验收通过；生产门、网络远端、真实密钥托管和全系统恢复保持 blocked。**

保留工作区已有 P0–P4 改动；零新增顶层目录、零 provider 内部修改、零新 service registry、
未改 generated stack。所需接线直接放在现有环境 unit 上，没有重写 deploy/generator。

## 实际实现

| 入口 | 实现内容 |
| --- | --- |
| [CLI](../../ops/recovery/cli.py) | plan/run/status/verify/restore、显式 job、apply/source-stopped/approved-window、可用 --help |
| [编排器](../../ops/recovery/orchestrator.py) | trusted owner recipe 白名单；unit 选择；required missing/disabled/partial 非成功；独立 job 继续；私密 atomic receipt |
| [进程器](../../ops/recovery/process.py) | 固定 argv/no shell、净化环境、丢弃 stderr、有限累计进程时间、进程组 kill + Linux subreaper reap |
| [payload](../../ops/recovery/payload.py) | OC bundle tar → GPG AES256 → 独立私有 Git worktree → 新 run ref → 独立 clone → 大小/digest → 解密和安全解包 |
| [锁原语](../../storage/recovery_locks.py) | 与 schema migrate 同 `.migration.lock`；owner import apply/activate 同锁；与 FileStore/Context 相同 tree write.lock |
| [OC owner recipe](../../storage/storage-ops/recovery.json) | 调已有 owner backup/verify/restore；不改其包格式、不另造业务备份引擎 |
| [Notebook recipe](../../oc_app/modules/notebook/operations/recovery.json) | 独立 tree-only 灾备；不把双向 sync 当备份，不 pull/rebase live |
| [环境](../../ops/environments/core.yaml) | 复用 oc-app/Notebook unit 引用；Omnigent 仅公开 wrapper 路径、manual/partial；其他 provider not-configured |
| [cron](../../ops/deploy/reconcile_host_cron.py) | opt-in 已发布 run 的 verify-only 行、旧 recovery 行去重、已知旧 backup 重叠拒绝；无配置不加 recovery cron |

[Storage README](../../storage/README.md)、[Ops README](../../ops/README.md)、
[恢复合同/配置/命令](../../ops/recovery/README.md)、[Notebook operations](../../oc_app/modules/notebook/operations/README.md)
已按实际实现更新。clean rebuild 与业务数据 restore 明确分离。

### 发布证据并非只有 manifest

使用已有安装的 GPG，`--no-options`、临时私有 homedir、`--no-autostart`、
`--no-symkey-cache`、显式成熟 S2K count 65011712；不读个人 keyring，不自造 crypto。
真实密文文件 `payload.gpg` 是备份 Git commit 的唯一文件；明文 tar 不提交，密钥只保存引用 ID。
仅允许当前 UID 私有本地 bare repo，禁用网络协议、LFS 明确 unsupported。

复用 [backup_git](../../storage/storage-ops/backup_git.py) 的单向/no-force/remote-ref 相等合同，
不调用其 live durable Git add-A、例外 scanner 或未脱敏 subprocess；该旧工具实现未修改。
新发布 worktree 不借用源仓库/运行数据 Git，fixture 作者为个人 `cartarshi`，无 AI 尾注。
独立 clone 使用 `--no-local --no-checkout`，不借用硬链接对象；取回 blob 后比较可信 receipt 的
commit/ref/bytes/SHA256。若 remote 缺 blob、推送失败/配额拒绝，不以 manifest/HEAD 相等冒充通过。

### Receipt 的精确含义

`exported`、`published`、`verified` 是独立阶段布尔证据；job `status` 保留当前失败/partial。
`local-checksum`、`remote-payload`、`isolated-owner-restore` 不混称。
每个 run 带开始/结束、job capture 开始/结束、owner code_version、入口/recipe SHA256、
manifest SHA256/backup_id、bytes、远端 ref/head、coverage/exclusions/uncovered、consistency、failure_stage。
实际业务探针由 fixture 检查，CLI 明确 `owner-required-not-run`，不假称生产业务恢复。

run ID 不是跨 owner checkpoint。新 verify/restore 尝试产生新的 receipt，旧 run 不改成“本次通过”。
run 始终留停写人工确认/人工恢复提示；没有自动 stop/resume 全栈。中断记录 failed/interrupted，
SIGKILL/断电可能只留下 running+ok=false，需要人工核对，不自动续跑或清扫孤立 staging。
atomic 写失败（ENOSPC fixture）不能产生成功回执；私有状态/密文/明文不写入源码。

## 实际测试记录

Windows 发起同步 WSL 命令，仓库 `.venv/bin/python` 3.14.7；全部最终测试已退出后记录。

| 测试入口 | 最终实测 |
| --- | --- |
| [selftest_recovery](../../ops/tests/selftest_recovery.py) | **37/37，59.613 秒，OK** |
| [host cron](../../ops/tests/selftest_host_cron.py) | PASS |
| [deploy plan](../../ops/tests/selftest_deploy_plan.py) | PASS |
| [startup catalog](../../ops/tests/selftest_startup_catalog.py) | PASS，33 items |
| [verify_oc_files_batch](../../storage/storage-ops/verify_oc_files_batch.py) | **文件业务10/10；SQL/storage51/51；0失败** |
| 同批 relational / transactions | 26/26（86.635秒）与19/19（64.712秒） |
| [verify_oc_team_usage_batch](../../storage/storage-ops/verify_oc_team_usage_batch.py) | **17/17；其中合同22/22（48.400秒）** |
| [P4切换](../../storage/storage-ops/selftest_migrate_context_storage.py) | **20/20，42.729秒**（完整SQL批次亦通过） |

O1 37项包括：只读 plan 禁执行/禁 sources 数据读取、trusted recipe/unknown job/disabled、
required missing、审批缺项、fake owner 非零/无产物/timeout、超时及成功 wrapper 孤儿清理、
实际 schema/FileStore 跨进程锁冲突、owner import 装饰锁、partial 和失败后继续独立 job、
GPG 缺工具/mock加密失败、错误key、quota、mock remote push拒绝、remote真实缺blob、
receipt command注入拒绝、非空/已存在空restore拒绝、CLI整链、cron未配置/去重/重叠与verify-only。

**真实本地恢复 fixture**：SQLite project(id/title/body_ref) + 中文 Notebook 正文 → OC bundle →
已安装 GPG 加密 → 临时 bare Git push → 新 clone 获取对象 → digest → 解密 → 新空目标 owner restore →
查询恢复库 title/body_ref 并读中文正文逐值相等。校验远端 commit 仅有 payload.gpg、作者 cartarshi，
回执0600且不含假key内容/remote路径；不是只mock成功。

本轮发现并修复：多行测试with补丁缩进、GPG默认S2K协商试图启动agent（改显式count并no-autostart）、
tar data_filter丢弃目录mode（保留安全过滤并恢复owner认证POSIX模式）。
原 deploy-plan fixture依赖 `/var/run/tailscale`，只新增 `OC_TAILSCALE_RUN_DIR=临时fixture`，不改生产逻辑。
P4单独调用首次缺PYTHONPATH；按既有入口合同补仓库根后20/20，未修改P4实现或降低断言。
回归中Prefect只报告临时HOME目录警告；未读取真实HOME。没有用定向全绿替代51/10/17原回归。

## 尚未完成与生产阻塞

1. **网络 remote 尚不支持**：只交付本地 bare transfer fixture；SSH/HTTPS/secret transport/真实 quota/离机证据未接。
   LFS 为 unsupported，native Git/submodule/promisor 外部闭包没有补齐，不能称全量灾备。
2. **owner 覆盖不齐**：Omnigent manual/partial（仅 wrapper 路径引用，不执行）；其余 provider not-configured。
   Notebook Hermes身份/未选资源/ACL/xattr仍排除。
3. **停写是人工合同**：普通 SQL runtime/native编辑器不遵循维护锁；必须冻结并排空全部写者和旧sync。
   tree sources 必须是 FileStore owner lock root，不能用共享祖先锁的子树假冒独立资源。
   旧二进制/直接 owner CLI 不自动获得本次多资源Ops锁，需受控统一入口，未做生产混跑。
4. **进程托管边界**：支持本次不daemonize的可信owner，组内子孙均回收；故意setsid逃逸需未来cgroup。
   子进程累计deadline已实现；Python本地tar/文件I/O的内核硬截止与资源上限不是生产SLA。
5. **调度保守**：没有自动停写的夜间capture cron；仅已发布指定run验证可选接线。
   无自动latest发现、轮转、GC或强推删历史；保留成本/恢复预算需实盘测量。
6. **可信证据托管**：receipt由私密本地atomic状态保存；恢复需单独保管sources/config/可信receipt/key引用和密钥。
   不把包内自洽hash当外部信任锚，不宣称抵抗同UID恶意修改或生产权限/认证探针已验证。
7. P0实际路径/写者核查、P3a只读认证WAL/sidecar门、真实备份窗口、恢复业务/跨介质对账等既有生产门不改变。

本次不授权任何生产authority切换、停服务、部署或源码发布。