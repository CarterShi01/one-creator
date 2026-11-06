# Ops recovery：数据灾备与 clean rebuild

> **local-implemented / production-blocked**。统一验收、真实 CLI 模板与必要生产输入见
> [最终状态](../../docs/evidence/oc-owned-storage-final-status-2026-09-10.md)。
> 本期 OC 存储切换必须定向维护，**不得执行下方全栈 clean rebuild 作为迁移步骤**。
> 顺序：外部备份配置/获准 metadata → freeze → old backup → 显式 SQL init/upgrade →
> owner import/verify/activate → file plan/import/verify/activate → Catalog scope → readonly/check →
> 定向启动 → 观察/新格式恢复。freeze/observability/部署没有自动完成。
> publication 保留私密 local-file，并新增显式 pinned SSH Git；HTTPS/LFS 暂不支持。
> [网络层证据](../../docs/evidence/oc-owned-storage-remote-git-2026-09-10.md) 使用真实 loopback SSH，
> 不是生产远端验收。真实 production remote/key/window 仍未配置/获准；网络代码不再以此为未实现借口。
> SQL 要求 Python >=3.12 和实际 SQLite lifecycle 能力。

## O1 已实现的数据灾备 CLI

[cli.py](cli.py) 是手工隔离入口；`--help` 可执行。
[orchestrator.py](orchestrator.py) 仅从 [core 声明](../environments/core.yaml) 的 units 与现有 required projects 选择
代码白名单中的 [OC recipe](../../storage/storage-ops/recovery.json) 与
[Kanboard Work recipe](../../storage/providers/kanboard/recovery.json)、
[Notebook recipe](../../oc_app/modules/notebook/operations/recovery.json)，以及
[OpenViking recipe](../../storage/providers/openviking/recovery.json)。没有扫描目录执行任意脚本、
动态 plugin、第二份 service catalog 或 provider 私有 DB 接口。
Omnigent 只公开引用其 owner wrapper，manual/partial（PG dump/artifacts 不等于完整恢复）；
无完整合同的 provider 为 not-configured，不以全覆盖名义补内部耦合。

### 2026-10-31 增量：Kanboard Work owner

Personal runtime 的 Work 权威不再被 OC 本体备份隐含覆盖。固定
`kanboard-owned` owner 选择 `db.sqlite` 与完整 `files/` 附件树；停止五个服务并确认
ExitCode 0 后，维护适配器使用同一 digest-pinned Kanboard 镜像把 data bind 交回非 root
Instance owner，再调用现有 owner engine。恢复只写入不存在的隔离目录。cache、debug log、
插件代码、TLS material 和 API credential 不属于 Work 业务内容；业务探针和显式 cutover
仍是独立发布门。来源声明见
[recovery-sources.json](../../storage/providers/kanboard/recovery-sources.json)，执行证据见
[Kanboard recovery evidence](../../docs/evidence/contextoctopus-kanboard-recovery-2026-10-31.md)。

### 2026-09-18 增量：OpenViking OC 正文子树恢复

自动化 OC 子树 backup/verify/restore **已实现并 local-tested**，不是完整 Provider 灾备。
[recovery.py](../../storage/providers/openviking/recovery.py) 为 owner，[pack.py](../../storage/providers/openviking/pack.py)
负责包处理；固定 handler/job 为 `openviking-content`。recipe 声明在现有
`core.deployment.required_projects.openviking` 下，**不向 generated core stack 增加重复 unit**。
既有 GPG、file Git、显式 pinned SSH、create-only ref、兼容审批与累计 deadline 合同保持不变；
未新增 LFS/HTTPS 支持，未改变原 OC/Notebook recipe 或 bundle v1 的恢复语义。

Project notes/resources 与 Goal Context 已分别唯一位于 `content/projects/{slug}/{notes|resources}`、
`content/goals/{slug}/context`，与 Desk/Memory/Task 共用 store；七个本地正文 ID recovery-only，
Notebook/native Project Git 不变。旧 OC bundle v1/SQL/Notebook 仍可恢复；旧本地正文只恢复到离线
source staging，显式 reimport 到 OV 后当前应用才可读取，不是恢复本地 fallback。

- 整棵配置 Resource 子树由主 OVPack + 上游过滤 `tasks`/`_system` 补充包 + 保留文件及
  `.oc-meta` 下保留目录 raw companion 材料联合覆盖。备份阶段发现 tasks 漏导出后已修复，未删除测试。
  源字节、空目录、Desk metadata/trash 全量前后 union 与 verify；公开 stat 探测 `.relations.json`
  存在即拒绝。生成 `.abstract.md`/`.overview.md` 包内校验，恢复可重建、不承诺字节相等。
- 私有 envelope/hash 锚定材料及来源；不要求源服务、源数据或源 API key 尚存，仍需解密与目标凭据。
  目标不同 endpoint、同名 root 叶节点，远端 root 必须不存在；本地目标不存在且父目录私密。
- import 前写 `PENDING`；失败保留本地/远端结果，不自动删目标、清 pending 或重试。
  全部公开 readback 前不写 active binding，不自动启动业务。
- Provider Home/auth/模型/watch/queue 灾备仍在范围外。已提供 [sources 模板](../../storage/providers/openviking/recovery-sources.example.json)
  与 [Ops 配置模板](../../storage/providers/openviking/recovery-config.example.json)；须合并保留原有 jobs，不代表生产配置或 keys 已就绪。

最新 **208 combined PASS / 126.344s**、真实 **4 unittest PASS / 241.453s**；后者包含双服务
Ops 源丢失恢复 304 checks（Project/Goal owner 路由、binary、trash、保留名称 raw）、七来源迁移、
原 content 14 scenarios + HTTP 5。模型仅 loopback、无付费 tokens、无质量声明。
既有 Ops **37 PASS / 102.492s**、final recovery **10 PASS / 78.681s**、owned backup **40 PASS / 19.314s**；
SSH **13 PASS / 46.132s** 使用 netns loopback 和临时 AsyncSSH 依赖，不是生产远端验证。
其余回归及完整边界见[执行计划](../../docs/briefs/openviking-content-backup-parity-execution-plan.md)。
B0/B1/B2/C1/C2 local-tested；generator、registry覆盖、SQL旧基线兼容已修复并验证。
2026-10-30 统一身份切换后，原 Account 匿名密码重置路由已退役；旧 full 记录不得继续作为当前门禁结论；
最新分层结果见[本轮证据](../../docs/evidence/openviking-content-backup-parity-2026-09-18.md)。
9/10、9/17 与早期 9/18 证据保留；未配置生产/keys、迁移、部署、删除真实数据或 commit/push。

### 配置与命令合同

WSL/Linux + 仓库 Python。配置 JSON 必须为当前 UID 的单链接普通文件、mode 0600；
state root 必须预先人工创建于源码 checkout 外、mode 0700，不能与 live root 重叠。
下面仅为假占位配置，不是部署值；不在源码存业务数据、key value、真实 repo/path。

```json
{
  "schema": "oc.ops-recovery-config/1",
  "state_root": "/fixture/private-state",
  "secret_refs": {"backup-key": "/fixture/private-key-file"},
  "jobs": {
    "oc-owned": {
      "root": "/fixture/live-boundary",
      "sources": "/fixture/owner-sources.json",
      "timeout": 300,
      "publication": {
        "transport": "file",
        "remote": "/fixture/independent-private-bare.git",
        "key_ref": "backup-key",
        "max_bytes": 104857600,
        "lfs": false
      }
    }
  }
}
```

sources 沿用 [OC 本地 backup 合同](../../docs/evidence/oc-owned-storage-recovery-2026-09-10.md)，
不从 Catalog/P0 推断实际数据位置。Notebook 配置 job ID 为 `notebook-dr`，只准 tree resource，
必须显式包括原生正文/元数据；其 sources 与 OC 重复选同一物理树时，仍共用物理锁。
key file 由用户以安全方式提供（0600，非空）；GPG 的 passphrase-file 读取第一个换行前的口令，
请提供足够随机强度的一行口令，不能复用短密码。回执只记 `key_ref`，不记内容或 key 路径。

### 显式 SSH transport（默认关闭）

省略 `transport` 保持旧私密本地 file 行为，不根据 URL 自动开网络。独立可信配置的 publication
可替换为下面形状，同时把两个 SSH 引用加入顶层 `secret_refs`；示例全是假定位符，不含 key value：

```json
{
  "transport": "ssh",
  "remote": "ssh://backup@git.example.invalid:22/approved/private-backups.git",
  "key_ref": "backup-key",
  "max_bytes": 104857600,
  "lfs": false,
  "ssh": {"identity_ref": "ssh-backup-identity", "known_hosts_ref": "ssh-backup-pin"}
}
```

```json
{
  "secret_refs": {
    "backup-key": "/fixture/private/gpg-passphrase",
    "ssh-backup-identity": "/fixture/private/ssh-identity",
    "ssh-backup-pin": "/fixture/private/pinned-known-hosts"
  }
}
```

- SSH grammar 仅 `ssh://user@host[:port]/absolute-repo`；user 必填，port 1–65535。
  host 为 ASCII DNS/IPv4；repo 使用 ASCII 字母数字、`_ . - /`，拒绝空/`.`/`..` segment。
  password/token、query/fragment、percent escape、shell 字符、scp 式、IPv6、HTTPS、remote helper 均拒绝；
  不隐式规范化危险输入或 `~` 路径。服务端须提供标准 Git upload-pack/receive-pack 和可写备份仓，ACL 由管理员配置。
- identity 和 pinned known_hosts 必须是当前 UID 的 0600 单链接普通文件，父目录私密0700，路径各层拒绝 symlink；
  fd 重验后安全冻结到本次私密 staging，清理随 job 生命周期。不扫描或读取真实用户 `~/.ssh`。
  pinned known_hosts 只准一条 exact host/key：默认22端口为 host，其他端口为 `[host]:port`；
  不接受 wildcard、CA、额外注释或动态 keyscan。可信 pin 必须通过独立渠道提供。
- 固定 `/usr/bin/ssh`、`/usr/bin/python3 -I`；固定 no-shell trampoline 严格复核 Git 生成的 host/port/repo/service argv。
  OpenSSH `-F /dev/null`、`StrictHostKeyChecking=yes`、`BatchMode=yes`、`IdentitiesOnly=yes`、`IdentityAgent=none`；
  禁 password/KbdInteractive/GSSAPI/hostbased、agent/X11/端口转发、ProxyCommand/ProxyJump、ControlMaster、
  local/remote config command、hostkey DNS/update 和 certificate 自动加载。只适用无需交互解锁的专用机器身份，
  不支持 agent、证书、交互私钥 passphrase 或 proxy；配置中不存私钥内容。
- 每次 Git 调用 `protocol.allow=never` 加**唯一** file 或 ssh allow；clone 同策略，不放开全部协议。
  PATH/HOME/env 固定净化，无 `SSH_AUTH_SOCK`、`GIT_SSH_COMMAND`、proxy、LD/Python 或 credential 环境继承。
  stdout 只作内部协议结果，stderr 不记录，CLI/receipt 只存静态错误码与摘要。
- SSH、Git 和 owner 共用累计 deadline/进程组/subreaper；trampoline `execve` 不另起逃逸 session。
  SSH staging 路径目前只接受 `/[A-Za-z0-9_./-]+`，避免 OpenSSH option expansion；不兼容空格路径。

```text
.venv/bin/python -B ops/recovery/cli.py --help
.venv/bin/python -B ops/recovery/cli.py plan
.venv/bin/python -B ops/recovery/cli.py plan --config <private-json> --job oc-owned
.venv/bin/python -B ops/recovery/cli.py run --config <private-json> --job oc-owned --apply --source-stopped --approved-window
.venv/bin/python -B ops/recovery/cli.py status --config <private-json> --run-id <run-id>
.venv/bin/python -B ops/recovery/cli.py verify --config <private-json> --job oc-owned --run-id <run-id>
.venv/bin/python -B ops/recovery/cli.py restore --config <private-json> --job oc-owned --run-id <run-id> --target <new-isolated-root> --apply --approved-window
```

plan 只读声明/配置，不读取 sources、枚举数据、不执行进程、不创建目录/锁；ready 只是配置形状就绪，
不是磁盘/密钥/可恢复证明。未配置 required、disabled required、partial/failed/unsupported 均 non-success。
run 三项审批缺一拒绝；不自动停止服务，不自动 resume。restore 拒绝已经存在的目标（空目录也拒绝），
拒绝与 live/state 重叠，不运行应用、不启动投递/采集；父目录须私密。verify 会写私密临时下载和新回执，
不会写 live；status 只读指定 run 的回执。

### 阶段证据和异常

- `exported`：owner backup + owner verify 成功、确有材料，保留于私密 state/run/job。
- `published`：新私有 Git worktree 仅提交 `payload.gpg`，推送新 run ref 并核对 remote HEAD。
- `verified / remote-payload`：`clone --no-local --no-checkout` 独立取回普通 Git 对象，
  检查 commit/ref、payload 字节数和 SHA-256；不是 remote HEAD 相同就算验证。
- `isolated-owner-restore`：取回、解密、安全解包、owner manifest 锚定和实际 restore；
  CLI 仍标 `business_probes=owner-required-not-run`。测试中的业务字段探针不等于生产领域探针。
- run ID 只是批次；各 owner 有独立 capture start/end/code_version 和 owner backup ID，非一致性 checkpoint。
  每次 verify/restore 生成新的尝试回执，不覆盖旧成功伪装本次成功。status 需查看该次新 run ID。
- 失败保留已完成阶段与静态 reason，不打印 subprocess stderr/exception 原文。
  存储写失败不能伪造绿色；SIGKILL/断电可能只留下 `running, ok=false`，要求人工核查，不能自动续跑。
  run 回执始终留 `paused-operator-assertion-manual-resume-required`，没有自动恢复写者的承诺。

[process.py](process.py) 使用净化环境、固定 argv、无 shell，绝不执行 receipt 的 command 字段；
每个 job 有累计子进程 deadline，进程组 SIGKILL + Linux subreaper 回收子/孙进程，成功 wrapper
留下的同组子进程也会清理。可信 owner 不得 daemonize/setsid 逃逸，未来此类 owner 需 cgroup 托管；
当前 OC、Notebook 与 OV recovery owner CLI 不启动 daemon。GPG 禁止 autostart，显式 S2K count，不触碰个人 GPG home。
纯 Python tar/quota/文件 I/O 不具备内核硬截止 SLA；磁盘阻塞和断电仍是 production gate。

### P5 receipt 身份与解密级验证

verify/restore 先绑定旧 receipt 的 job/unit/handler/owner、recipe 与 entrypoint SHA256、
sources 内容 SHA256/owner code_version、配置摘要、key_ref/密钥定位摘要、publication ref 和
expected manifest。sources JSON 在每次执行中冻结后才传给 owner，摘要内容敏感但不保存原始路径、
口令或正文。仅声明文件必须可恢复；**live root/其数据已丢失不阻止 restore**。
旧 receipt 缺绑定字段、未完成/running/failed、job 对调、manifest 不匹配均拒绝，不执行 receipt 命令。

合法入口版本或地址变化默认拒绝并返回 `required_compatibility_approval_sha256`。
只有人工复核后的 restore 可同时提供 `--apply --approved-window --approve-compatibility <该摘要>`；
摘要绑定特定旧 run 与新旧身份，配置再次变化即失效。不可据此绕过 job/owner/来源集合、
owner version/key_ref 或 manifest 校验；不能把任意旧无身份 receipt 直接升级为可信证据。

publication 对打包得到的确切 tar 隔离解包并执行真实 owner verify，再检查 tar hash、加密前后
输入一致性，保存 `plain_sha256` 和 `manifest_sha256`；不要求发布者做私钥解密验证。
默认 verify 的 `remote-payload` 仍只证明密文对象取回，不宣称恢复。
`--verification-level decrypted-owner-verify` 显式取回、解密、plain hash、安全解包、owner manifest
校验，设置 `decrypted_verified`，不设置 `restored`。restore 完成同级校验后再执行 owner restore，
仅成功后设置 `restored` 与 `isolated-owner-restore`。后续失败保留已完成阶段但总状态为 failed/partial。

### OpenViking 灾后恢复目标重定位

旧 sources 内预填的 restore 地址可能随机器丢失。不要修改原 sources 或借 compatibility approval
改变来源集合；仅 `openviking-content` 的显式 restore 支持独立 `--restore-destination`。
[目标模板](../../storage/providers/openviking/recovery-destination.example.json) 使用
`oc.openviking-restore-destination/1`，字段仅 schema、endpoint、root_uri、api_key_file，
无凭据值；替换 fixture 定位后以0600保存在私密运维目录，新 key 单独安全提供。

1. 保留原 sources/config 和可信捕获 run ID。向现有 restore 命令增加
`--restore-destination <private-json>`，仍需单一 `--job openviking-content`、
`--run-id <original-run>`、不存在的 `--target`、`--apply --approved-window`。
2. 首次预期 non-success，job 回执返回 `reason=destination-approval-required` 与
`required_destination_approval_sha256`。这一步只验证声明和身份、写审查回执，
不取回远端包、不读取源/目标 API key、不创建恢复目标。
3. 人工复核原 manifest/来源身份、旧目标声明和新目标后，在同一请求增加
`--approve-destination <exact-sha256>`；继续使用**原可信捕获 run ID**，不是失败挑战回执的 ID。
目标任一字段变化必须重新审批。摘要不是签名，也不代替可信操作员和私密配置边界。
4. Ops 冻结已批准目标为0600临时文件；owner 再次核验同一审批。原 sources hash、manifest、
publication 和解密 key_ref 不变。新目标仍须不同于源 endpoint、相同根叶名、远端根不存在，
旧/新凭据定位均受本地 overlap 保护；只读取实际新目标 key。

Ops 回执记录 `restore_destination_sha256` / `destination_approval_sha256`，owner 标记记录
`destination_sha256` / `destination_approval_sha256`，不披露原始目标定位或凭据。
不自动启用生产，不覆盖失败后的部分目标，不绕过现有版本/配置的独立 compatibility gate。
旧 `oc-owned` / `notebook-tree` 不接受这些参数；不指定时原默认恢复合同不变。

### 互斥和生产边界

[recovery_locks.py](../../storage/recovery_locks.py) 复用 DB 的 `.migration.lock` 和
FileStore 的 `.oc-storage/write.lock` 物理文件。schema migrate、owner import apply/activate
与备份交叉互斥；Notebook 及仍适用的 FileStore 写者使用同一个 tree lock。
历史 Context cutover/本地 Desk writer 已退役；OV owner 使用其 coordination 稳定锁，
不能以旧本地树锁替代远端停写，也不能把 recovery PENDING 当 operations unknown 自动清掉。
锁按 parent device/inode/name 固定排序、跨进程、有限等待、永不删除；restore 还锁目标父目录。
**tree resource 必须是 owner lock root，不能把共享祖先锁的任意子树当独立资源。**
sources 应只排除 `.oc-storage/write.lock`（附 reason），不能排除整个 owner metadata。
不同 state 目录不能规避物理资源锁。旧二进制/原生编辑器/普通 SQL runtime 不因此停止：
`source-stopped` 仍要求人工停写并排空所有 SQL/native/同步写者；不允许直接在线生产运行冒充一致备份。

[payload.py](payload.py) 复用 [backup_git](../../storage/storage-ops/backup_git.py)
单向、不覆盖既有 ref/无 pull/rebase、remote-ref 校验思想，但不复用 live durable Git `add -A`、
凭证扫描例外、默认账号或未脱敏命令器。独立私有 bare repo 必须为当前 UID、0700；
这是本地 file adapter 的权限要求；SSH 使用显式身份和 pin，远端权限不能用本地 stat 证明。
LFS/HTTPS 明确 unsupported，不把 pointer 当对象。
备份提交及本任务 Git fixture 作者/提交者固定 `cartarshi <cartarshi@users.noreply.github.com>`，不加 AI 签名。
新 ref 使用 `--force-with-lease=<ref>:` 的 **empty-expected create-only CAS**，不是无条件 force；
即使竞争写者的 commit 是本次 HEAD 的 ancestor，也不能覆盖。并校验 `push --porcelain` 确为 new ref，
相同 OID 的竞态 `up-to-date` 不能冒充新发布。
先打包再 GPG AES256 对称加密（成熟 GPG S2K），只发布密文，不自造 crypto。
错误 key/缺工具/配额/缺对象/推送错误真实 failed；受控本地明文包保留，不自动 GC 或轮转，
不强推删历史。每次新 ref 的独立包有空间增长成本，保留策略待单独批准。

SSH receipt 在旧身份合同上增加 transport/user/host/port/repo、pin/identity定位的组合摘要和
pinned hostkey 内容 SHA256（只 hash 公共 pin，不记录原文）；不记录或 hash 私钥内容。
地址、transport、identity/pin定位或pin内容变化默认拒绝，沿用上述 exact compatibility approval，
仅批准的 restore 可以放行，verify 不隐式批准；old file receipt 原合同保持兼容。

### 本地网络验收入口

统一 full 增加 `--ssh-test-deps <isolated-AsyncSSH-directory>`，只给 SSH fixture 注入测试依赖；
生产代码不依赖 AsyncSSH。测试通过 `unshare --user --map-root-user --net` 创建独立 network namespace，
确认接口只有 lo 并显式启用；server 只监听 `127.0.0.1` 临时端口。
原测试仍是 file-only Git；Python audit guard 限制 connect/bind/DNS，SSH fixture 的 native Git/OpenSSH
额外受内核 netns 约束，无公网接口/路由。不自动安装依赖，不允许以缺少权限/依赖为由 skip 后算全绿。

### 最小调度与 observe

[host cron reconciler](../deploy/reconcile_host_cron.py) 新增 `--recovery-config`、
`--recovery-run-id`、`--recovery-job`；仅对配置齐全且已有 published 回执的指定 run
生成每日 **verify-only** 行，未配置不新增 recovery cron。指定 config/run 均由操作员受控更新；
没有自动“最新备份”发现或无人值守停服。旧 recovery CLI cron 去重；同时存在旧 OC/Omnigent
backup 行时拒绝并要求人工处理，不静默改 unrelated cron。原 Notebook 双向 sync cron 保持语义，
它不是 backup，人工停写窗口必须同时冻结该同步任务。
本次测试只调用文本 reconciler，未调用生产 crontab。status JSON 即最小 observe 接口，未改 doctor/deploy/generator。

## Core host clean rebuild（与业务数据 restore 分开）

本文定义核心机执行“放弃历史容器状态，从 `origin/master` 恢复功能”的边界。它是人工受控 runbook。
统一入口会停止并移除 Ops 管理的容器、定向移除本仓可再生成镜像，并清理 dangling image；它不会传递
`--volumes`，不会 prune volume，不直接删除 containerd 文件，也不会重启宿主。

## 恢复目标

- 默认是一台 `converged` 宿主：同机开发、构建、部署和运行；
- Git 中的 `origin/master`、source locks、owner Compose/Dockerfile 和 `ops/environments/core.yaml`
  是功能重建事实源；
- 数据库内容、历史容器、build cache 和旧 image tag 都不是功能恢复前提；
- `.env`、账号登录态、证书与 Provider Home 等非 Git 输入必须单独提供。

## Git 管理什么

- 服务选择、可选 feature、镜像 pin 与源码 commit lock；
- Dockerfile、Compose fragment、健康契约和功能探针；
- 环境变量名称、长度/格式规则和持久化路径合同；
- 部署、验证、回执及本 runbook。

Git 不管理 secret value、OAuth/session、TLS 私钥、真实数据库和个人 Provider Home。`.env.example` 只保存
名称和无敏感默认值；真实 `.env` 必须通过安全备份或密码管理器恢复。

## 非 Git 输入

执行窗口前至少确认：

1. 根目录 `.env` 可恢复，且 `python3 ops/deploy/oc.py readiness` 只报告变量齐备、不输出变量值；
2. 若启用 DERP/Tailscale/OAuth/Lark 等 feature，相应证书、身份目录和 token 有独立备份；
3. 外部 Agent 需要延续身份时，其 owner-local Home 有独立备份；若允许重新登录，可以不保留旧登录态；
4. `OC_STORAGE_ROOT`、`OC_NOTEBOOK_DIR`、`HANDS_WORKSPACE` 的去留已经人工决定。

环境和 Compose 中新增恢复必需项时，应更新 `ops/environments/core.yaml` 或 owner fragment，让 readiness
自动发现；不要在本文复制第二份变量表。

## 将来的执行阶段

### 0. 只读确认

从干净的 master checkout 运行：

```bash
git fetch origin master
git switch master
git pull --ff-only origin master
python3 ops/deploy/oc.py plan
python3 ops/deploy/oc.py readiness
python3 ops/deploy/oc.py preflight --offline
```

记录当前容器、端口、Docker 磁盘统计和需保留输入。任何停止或删除动作仍需单独人工授权。

### 1. 维护式等价替换

`core` 固定采用 `replace-before-build`。source lock 获取、源码物化、runtime 生成和 Compose 配置校验均在
停机前完成；随后统一入口只停止当前计划及已登记的 legacy Compose project。命令刻意不带
`--remove-orphans` 和 `--volumes`：未选择的 optional 容器不会被隐式下线，named/anonymous volume 与
bind mount 也全部保留。此宿主 tailnet DERP map 唯一的自建 DERP，以及承载
`a-browser`/`a-win`/`a-cu` 的三个 Windows hand bridge，都是默认必需项目，不再是 optional。

容器停止后，入口只移除本次 Core Compose 中带 `build` 的可再生成镜像、未启用的 Happy Server
镜像以及 dangling image；外部 Agent 镜像、容器和 volume 不在 Core 清理范围。Happy 的 named volume
仍会保留。入口不会
执行 `docker system prune -a` 或 volume prune，也不会清理其他项目。若释放后仍未达到构建门槛，流程会
停止并保持维护状态，不以删除身份目录、secret 或业务数据来换空间。构建和后续镜像拉取都以并行度 1
执行；本地镜像按去重后的 build 定义逐个调用 Compose，避免 Bake 忽略全局并行参数后同时展开多组
包管理器和镜像中间层。
低容量策略还会在切换前及成功后执行 host-wide BuildKit cache prune；这会降低下一次增量构建速度，但不
删除运行镜像、容器、volume、bind mount、secret 或登录态。

### 2. 重建与验证

readiness 达到切换前门槛后，唯一写入口是：

```bash
./ops/deploy/up.sh --all
```

入口会获取 source lock、生成 runtime、构建/拉取镜像、Compose up、等待健康状态、执行功能探针和
post-apply reconciler，并在 `ops/.state/deployment-receipt.json` 留下本机回执。所有核心探针通过才算恢复。

### 3. 可选能力

核心健康后再按需启用 feature，例如：

```bash
./ops/deploy/up.sh --all --features n8n,information-connectors
# Happy Server 默认不启动；需要时单独加入
./ops/deploy/up.sh --all --features happy-relay
```

测试容器、历史手工 bridge、Shadowbox 和未选择的 feature 不属于核心恢复成功判据。

## 容量口径

`core.yaml` 要求切换前至少 4 GiB 可用空间；停止旧运行态、释放可再生成镜像后，构建前至少 8 GiB，
建议 12 GiB。该门槛用于容纳镜像下载、解压层和 BuildKit 中间层，不再为新旧两代镜像并存预留 30 GiB。
首次在真实宿主完成演练后，应以记录到的最低剩余空间校准数值，而不是无依据地继续放大余量。
