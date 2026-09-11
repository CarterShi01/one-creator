---
ticket: 2026-09-11-oc-owned-storage-cutover
seq: "001"
side: dev
---

# OC 自有存储生产切换 — 001 · dev → core

> **推送后不可变。** 发布后补充必须发下一条消息。
> dev 已完成源码合并与本地验收；本单交 core 执行生产准备、切换和真实环境测试。
> 接单不等于具体维护窗口已放行；本机未执行任何生产数据操作。
> **当前结论：生产 BLOCKED；必须逐闸门放行，不可整页一次性执行。**

## 1. 基线、交付状态与责任

本单只有 **one-creator 一个源码仓库**；Cockpit 位于同仓 [cockpit/](../../../cockpit/)，不编造第二个仓库 SHA。

| 锚点 | 值及口径 |
| --- | --- |
| 原实现基线 | `107ae63f9d94f3f84bdf40423efed60913d2baca` |
| 2026-09-11 主代理 fetch 得到的 master | `07a7a3d75e8127b178eb213b1695a64ecb1d5ef6` |
| 本地开发提交 | `8e636bbbd24467ea70a196b604c06d043d6a8a04` |
| master 合并提交 | `f232459b438dc7cc7b91566f8d31e4af50dad475` |
| 已验收的最终功能源码提交 | **`4b8eaf4c77a8e1f6c112b48af9cc0e6551abe525`**（合并后补齐上游测试夹具及验收清单） |
| 本消息发布方式 | 随后只增加本单文档提交，再普通 fast-forward push 到 origin/master；推送失败不得报告发布成功 |
| 发布可核验锚点 | core fetch 后须确认上述完整功能 SHA 是 origin/master 祖先；本消息的提交可用下方命令查询，无自引用 SHA 占位符 |
| 合并后验证 | **full 99/99、0失败、0skip，1784.528秒；945文件 source 起止一致、changed=[]**；详情见下一节 |

用户已明确授权提交、合并和推送 origin/master，源码提交作者/提交者均为
`cartarshi <cartarshi@users.noreply.github.com>`，无 AI 署名。
235 个本任务开发路径已独立提交；用户原有未跟踪目录不纳入提交或清理。
后续发布只定向处理本消息，不使用全树 add、autostash、reset、clean 等处理其他 agent 在途工作。
用户已确认 [storage/files.py](../../../storage/files.py) 末尾空行是可保留的 nonfunctional warning；
此前编辑器三次未能删除，不再为此修改源码或卡交付。其他实际错误不可据此豁免。

合并保留上游 25 commits：Automation 的 `failed_grace_seconds` 与本地 `configure_storage` 共享 factory 接线、
RuntimeCenter 的 agent 缺省补齐、E2E 更新均保留；Git 合并无文本冲突。
**无文本冲突不是语义验证通过**，core 必须核对实际发布版本及合并后的业务行为。

历史依据为 [最终状态](../../evidence/oc-owned-storage-final-status-2026-09-10.md)：
合并前 SSH 增量 full **98/98、0失败、1900.312 秒**，945 source 文件起止摘要
`b9f4f289eb40fbd29f51244e075bc0e484ccdf5009cb068f92995f92a7d54d64`，`changed=[]`。
这是**历史源码快照**，不证明合并后的新代码。更早 97/97 同样只作历史，不能拼接测试数。
历史主业务解释器为 **3.14.7**；3.12.14 只做 SQL lifecycle probe，3.11.16 做拒绝探针，
**不能写成整套业务已在 3.12 或真实生产 image 通过**。

### 1.1 合并后完整验收（本机实际执行）

候选源码 `4b8eaf4c77a8e1f6c112b48af9cc0e6551abe525`，WSL Ubuntu，主解释器3.14.7。
实际命令（只展示复现记录，下面的 `/tmp` 依赖路径属于 dev，core 须按 §4.2 准备自己的环境）：

```text
.venv/bin/python -B storage/storage-ops/verify_owned_storage.py --tier full --python312 /tmp/oc-p5-python-compat/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12 --python311 /tmp/oc-p5-python-compat/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 --compat-deps /tmp/oc-p5-python-deps --ssh-test-deps /tmp/oc-o1-ssh-test-deps
```

- exit 0；`status=passed, planned=99, completed=99, passed=99, failure=null, changed=[]`。
- source-start/end 均为 `9365a99f2bb734876715c60424d5b82246322698e4fdd36011677543d9a3297e`，945文件。
  完整结束后独立只读复算一致，日志没有 skipped 标记；后续只改本单文档。
- 1784.528秒；本机临时日志 `/tmp/oc-owned-acceptance-1grjkb6l`，含逐项argv/group/exit及summary、source-start/end；
  临时原始日志不随源码发布，也不把此 dev 路径当作 core 可取证据。
- 真实 loopback SSH13/13、Ops恢复37/37+终审10/10、Python3.12.14 lifecycle与3.11.16拒绝探针均重新执行。
  RuntimeCenter 原已在SQL组，新增 upstream-integration 标签后去重；Automation新增唯一入口，故从98变99而非100。
- 首轮定向检查发现上游新增 Automation fixture 在真实 startup gate 前未初始化/激活，明确失败；
  在测试独立临时根显式初始化及激活，并断言 app 接收同一Catalog/runtime后通过。**生产门禁未放宽**。
  修复提交后整轮从第一项执行，不拼接旧98或失败轮。
- 额外生产镜像、Python3.12整套业务、contract regression 和 live E2E **本机未执行**，由 core 按后文完成。
- strict Git 空白检查只有用户批准保留的 FileStore EOF 空行告警；未豁免业务/安全/测试错误。

确认源码更新安全后（先读 §4.1），可查询实际承载交接消息的提交并核验功能祖先：

```bash
git --no-pager log -1 --format='%H %s' -- docs/handoff/2026-09-11-oc-owned-storage-cutover/001-dev-brief.md
git merge-base --is-ancestor 4b8eaf4c77a8e1f6c112b48af9cc0e6551abe525 origin/master
```

任何远端证据缺失、HEAD 有后续功能变更或机器测试不齐都暂停相应门；
测试明确交 core 的项目，由 core 执行并留下证据；“交 core”不是略过任何测试门槛。

## 2. 阶段闸门（每项记录负责人、授权引用、起止 UTC、退出码）

| 闸门 | 可执行范围 | 放行事实 / 必须停止的情形 |
| --- | --- | --- |
| G0 版本与发布 | 声明/CLI help；确认 pull 不触发部署后才更新源码 | full SHA、远端可取、合并后验收证据齐全；未知版本/热加载/自动发布未隔离即停 |
| G1 隔离验收与资源审批 | fixture 全套测试、真实 image 隔离测试；获准最小运行元数据盘点 | Python3.12 业务、SQL/ro 生命周期、全写者/介质/容量/命令/密钥托管已确认 |
| G2 冻结与旧版灾备 | 批准窗口内精确 freeze/drain；旧格式备份、真实离机恢复演练 | 所有权威材料与旧 binary/schema 可恢复、领域探针通过；任何缺源/未停写/恢复失败不可 migration |
| G3 SQL 与 owner | 唯一 migration 执行者；schema 一分支；逐 owner plan/apply/verify/activate | schema/ledger、字段等价、源/目标指纹、独立 authority 均正确，无冲突或漂移 |
| G4 文件与 Catalog | 文件 plan/import/verify/activate；独立 object-db scope | 唯一内容/权限/ref/trash/native 完整，两个 scope 及四 owner authority 不互相冒充 |
| G5 同代部署与验收 | 获准的定向部署；先只读、认证，再受控写，再后台 | 所有消费者同一代、旧 writers 为零；auth/Desk/Information/Usage/cron/native 及授权 E2E 通过 |
| G6 观察和新格式恢复 | 观察窗口、新 backup/clone/decrypt/空目标 restore、保留决策 | RPO/RTO/容量/WAL/业务对账达标，新格式可恢复；全部必需项通过才 done |

任何失败保留已完成阶段、失败目标、receipt 和冻结状态事实；**不自动 resume、不自动 rollback、不继续下一闸门**。
权限/机器能力/输入不足记 `blocked`；需代码或合同修正记 `needs-dev`，写清哪台机器、谁有权限、需要什么。
仅还在可执行窗口内继续工作才用 `in-progress`；`done` 为粘性关单，不得为结束会话提前填写。

## 3. 安全边界、资源清单与可复制模板约定

### 3.1 审计与机密

- 本机不读取真实环境文件、DB、key、业务 payload 或 provider 内部。core 仅在相应授权后由获准 owner 工具访问选定材料，
  不递归扫描整个 HOME/live root，不将 provider 私有 DB/schema/目录作为迁移对象。
- 真实路径用私有映射表保存；回报仅记稳定别名（例如 `DB_A`、`NATIVE_A`）、挂载对应关系、UID/GID、权限、格式、数量与不透明摘要。
  同 DB 不同容器路径、bind mount、inode/hardlink 别名必须归一；重叠父子树不能重复计算，也不能伪装为两个独立锁根。
- 为每个数据集列 owner/store/resource、authority 类型、源/目标及 override、全 readers/writers、schema/format、容量/最大文件、
  backup recipe、迁移批、退役条件。Catalog 默认不是生产事实；路径冲突/未知唯一内容/未知 writer 一律停止。
- 不打印环境、HTTP Authorization/cookie、密码、token、credential hash、用户 ID 明细、正文、原始 plan/sources 或完整日志。
  不运行 `set -x`、全环境 dump、未脱敏 Compose config/inspect；HTTP 仅取必要状态与脱敏断言。
- 原始审计日志、计划、sources、审批、receipts、明文备份只在专用受控介质；目录 0700、文件 0600，位于源码 checkout 外，
  与 live/restore root 不重叠；禁 symlink，验证当前执行 UID、单链接普通文件、所有父路径的安全性。
  恢复所需 config、sources、recipe/entrypoint 版本、可信 receipt、key locator 要独立于失效主机保管；不能只备份密文。
- 源码 Git 绝不承载真实 payload 或 secrets；灾备 Git 是独立私有目的地，并非“第二个 Cockpit 源码仓”。
  日志入 Git 前人工脱敏：单片段不超过 100 行，失败前后约 20 行即可；不要记录密钥前缀或真实业务样本。

### 3.2 Bash 模板规则

以下代码块**仅供 core 分阶段执行**，本消息没有执行它们。命令与标志已按本地实现核对；core 在目标 SHA 再核对 help。
每个变量由操作者在当前受控会话填写；路径必须是**获准 Linux 绝对路径**，不是本机 Windows 路径、默认 root 或示例字符串。
digest 必须来自人工复核的特定 plan/身份，不可把当前输出自动当批准；审批变量只是防误执行护栏，不代表授权证据。

```bash
set -euo pipefail
set +x
umask 077
: "${REPO:?填写已批准且不会热加载的源码绝对路径}"
: "${PY:?填写目标环境Python绝对路径}"
require_abs() {
  case "$1" in /*) ;; *) printf 'absolute path required\n' >&2; return 64;; esac
  test "$1" != / || return 64
}
require_abs "$REPO"
require_abs "$PY"
cd -- "$REPO"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$REPO"
# 主动记录每条命令的UTC起止、argv（路径用受控别名）、exit，原始输出留私有日志。
# 不将本页批量当脚本；失败立即停，审批点需人工复核后才粘贴下一块。
"$PY" -B -m oc_app.hosts.cli.storage_sql --help
"$PY" -B -m oc_app.hosts.cli.owner_storage --help
"$PY" -B storage/storage-ops/migrate_context_storage.py --help
"$PY" -B storage/storage-ops/backup_oc_owned.py --help
"$PY" -B ops/recovery/cli.py --help
"$PY" -B storage/storage-ops/verify_owned_storage.py --help
"$PY" -B ops/deploy/oc.py --help
bash e2e/run.sh --help
```

help 也要求依赖可导入；E2E help 会先运行 Node selector，不是零依赖入口。
授权前只用 help/声明 plan；**不得“试一下” run/backup/restore/checkpoint/init/activate**。
owner/file plan 会读业务源且创建私有计划，只有获准数据审计/冻结阶段才执行，并非任意生产只读豁免。
Ops `verify` 会下载/解密并写新回执；文件 `verify` 会更新控制 receipt，不能宣称二者不写任何介质。

## 4. G0/G1：先防自动部署，再拿准确版本并隔离验收

### 4.1 更新源码不等于部署

在任何源码 pull 之前核对实际 Git watcher/webhook、systemd path/timer、cron、Compose watch/reload、
运行进程 bind mount 和开发热加载入口。必要时在**独立不被运行态引用的 checkout**准备版本；
如已有自动部署，先获准关闭触发器并验证旧进程仍加载旧代码。不能靠“只是 pull”假定无影响。
若禁用触发器需要权限而未获批，G0 blocked。不要直接套用协议 README 的开头 pull。

确认主代理已发布、批准目标 full SHA 且源码更新安全后，core 才可执行：

```bash
: "${SOURCE_UPDATE_APPROVAL:?填写防自动部署确认及源码更新批准引用}"
: "${APPROVED_SOURCE_SHA:?填写主代理确认的完整源码提交SHA}"
[[ "$APPROVED_SOURCE_SHA" =~ ^[0-9a-f]{40}$ ]]
git --no-pager -C "$REPO" status --short --branch
# 工作树如有其他人的改动先停；不autostash、不清理、不改变其内容。
git -C "$REPO" fetch origin master
git -C "$REPO" pull --ff-only origin master
git -C "$REPO" merge-base --is-ancestor "$APPROVED_SOURCE_SHA" HEAD
git --no-pager -C "$REPO" rev-parse HEAD
git --no-pager -C "$REPO" diff --stat "$APPROVED_SOURCE_SHA" HEAD
```

记录实际 HEAD、候选源码 SHA、镜像构建 SHA。若 HEAD 更前，必须审核全部差异；新增功能源码即重新锁定候选及测试，
不能用 ancestor 成功冒充字节相同。只增加本单文档的后继提交仍记录明确。Cockpit 同版本处理。
保留旧 image ID/digest、旧源码及依赖 lock、旧运行配置安全备份；不得以 prune/clean-rebuild 换空间。

### 4.2 先跑 fixture full，再真实 Python3.12 和 image

Linux/WSL **Python >=3.12** 是 SQL 必需而非建议；实际 SQLite 还必须支持受管 WAL 的 dbconfig/NO_CKPT_ON_CLOSE。
不只比较版本字符串。准备依赖必须是隔离、获准安装，不修改默认解释器/生产环境；测试失败不得 skip 成绿色。

```bash
: "${PY312:?填写已安装完整业务依赖的Python3.12绝对路径}"
: "${PY311:?填写拒绝兼容探针用Python3.11绝对路径}"
: "${COMPAT_DEPS:?填写SQL探针专用PyYAML依赖目录绝对路径}"
: "${SSH_TEST_DEPS:?填写隔离AsyncSSH2.22.0依赖目录绝对路径}"
for p in "$PY312" "$PY311" "$COMPAT_DEPS" "$SSH_TEST_DEPS"; do require_abs "$p"; done
"$PY" -B storage/storage-ops/verify_owned_storage.py --tier full --list
"$PY" -B storage/storage-ops/verify_owned_storage.py --tier full \
  --python312 "$PY312" --python311 "$PY311" \
  --compat-deps "$COMPAT_DEPS" --ssh-test-deps "$SSH_TEST_DEPS"
# 额外整套业务必须确实由3.12作为主解释器运行，而非只传--python312。
"$PY312" -B storage/storage-ops/verify_owned_storage.py --tier full \
  --python312 "$PY312" --python311 "$PY311" \
  --compat-deps "$COMPAT_DEPS" --ssh-test-deps "$SSH_TEST_DEPS"
bash e2e/run.sh contract regression
```

上面两次 full 如果 `PY` 本来就是同一个完整业务 3.12，可以只执行一次并明确双重满足；不是重复计数。
compat deps **只**给 SQL-only probes，不把其他 ABI 的依赖注入主套件。SSH 测试仅显式入口使用 AsyncSSH；
生产用原生 Git/OpenSSH/GPG，不依赖 AsyncSSH。必须有 `/usr/bin/unshare`、user+net namespace 权限、loopback 启用能力、
Linux subreaper、只读 bind mount/chmod 测试能力。依赖或 namespace 不可用就记 **blocked**，不可去掉该入口或放开公网。
fixture 中 Git commit/push、临时 key、HTTP/GPG/SSH 只针对合成材料；不是源码推送或真实离机证据。

每次 full 记录 planned/completed/passed、0失败/0skip、所有子进程已 wait/reap、`status=passed`、
`source_start=source_end`、`changed=[]`、耗时与 summary 私有引用。入口数由当前清单产生，不硬套历史 98；
`--list` 展示基础清单，full 执行另追加两个 Python probes。运行期间不允许任何 agent 修改被测 source；漂移整轮 invalid。

还需在**实际将部署的 image**（OC/Automation/只读消费者及同仓 Cockpit 受影响部分）验证：
Python3.12 完整业务依赖、jsonschema/PyYAML/Contexture 版本、SQLite 编译能力、UID/GID、DB/WAL/SHM 0600、
真实相同文件系统和 ro bind mount。镜像内缺测试工具可在同 digest 的隔离测试环境补齐，但不得改被测业务依赖且必须注明差异。
测试 image 创建/运行命令由 core 审核实际 Dockerfile/Compose 后生成，不能用本机 3.14 结果替代。

独立生命周期必须覆盖：显式建库、写入/事务回滚、最后一个 managed writer 关闭、ro-first 连接、再开 writer、
凭证撤销实时可见、writer 重启、reader 重连、checkpoint、backup/restore 后再启动。ro 进程不得 DDL/建文件/修改 journal，
不能临时把挂载改 rw，不能使用 `immutable=1` 或陈旧导出库绕过。unmanaged SQLite/native writers 可能破坏侧车生命周期，
须在 G2 全关死。任何该合同失败阻止 Account 切换。

### 4.3 P0 不提供生产放行捷径

[preflight_oc_owned.py](../../../storage/storage-ops/preflight_oc_owned.py) 无参数只检查声明，正常 **exit 2 = blocked**；
exit 1 是输入错误。`--isolated` 仅为真正隔离 metadata fixture；**绝不可把真实生产根标 isolated 伪报 P0**。
CLI 不获取真实 row/schema/hash/writer 证据，也没有 production override。生产清单必须另经获准 owner/运维流程采集。

## 5. G1/G2：专用灾备配置、冻结、旧格式真实恢复

### 5.1 外部私有配置与原生 SSH/GPG

执行前人工准备而非把真实配置写到仓库：

- config：schema `oc.ops-recovery-config/1`，当前 UID 的 **0600、单链接普通文件**；`state_root` 预建 **0700**，
  源码外且不与 live 重叠。`secret_refs` 只放安全 locator；`jobs.oc-owned` 给显式 `root`、`sources`、`timeout`、`publication`。
- `publication` 明确 `transport: ssh`（省略默认 file），`remote`、`key_ref`、`max_bytes`、`lfs: false`；
  `ssh` 字段为 `identity_ref`、`known_hosts_ref`。file 仅本地 adapter；同盘 bare 成功不满足真实离机要求。
- 仅接受 `ssh://user@host[:port]/absolute-repo`；标准 Git upload-pack/receive-pack、专用备份仓 ACL/容量事先获批。
  ASCII DNS/IPv4；不支持 scp 写法、IPv6、HTTPS、LFS、密码 URL、query/fragment、percent escape、remote helper、proxy。
- identity 与 pinned known_hosts 各为当前 UID 的 0600 单链接普通文件、父目录 0700、各层无 symlink。
  known_hosts **只有一条 exact host/key**：22 端口用 host，其他用 `[host]:port`；不能 wildcard、CA、动态 keyscan 或首次自动接受。
  host key 通过独立可信渠道核实；只报告 pin 指纹/审批，不打印原文或私钥。身份是无需交互解锁的专用机器 key，禁 agent/证书/交互 passphrase。
- 固定 `/usr/bin/ssh` 和 `/usr/bin/python3 -I` trampoline；Git/GPG 必须在净化 `/usr/bin:/bin` 可执行，
  OpenSSH strict pin、`-F /dev/null`、IdentitiesOnly、禁 agent/proxy/转发/交互；不可通过 ambient SSH 配置补洞。
- GPG 使用原生 AES256/S2K，对称 passphrase 由安全渠道提供在 0600 文件，**高强度单行**；不可复用短密码。
  config、key 托管、receipt、sources 和相应工具源码需要独立恢复方案；不将 key 与唯一密文副本置于同一失效域。
- 配额需包含明文 staging、打包、密文、clone、恢复副本及每个新 ref 的增长；SLA 包含 GPG/网络/磁盘。
  timeout/进程回收不等于内核磁盘 I/O 有硬截止。pin/identity 地址变化需明确兼容批准，不能禁严格校验救急。

获准 config 存在后可以先执行**配置形状 plan**（不遍历业务 sources/不创建锁/不跑子进程）：

```bash
: "${RECOVERY_CONFIG_OLD:?填写旧格式灾备私密config绝对路径}"
require_abs "$RECOVERY_CONFIG_OLD"
"$PY" -B ops/recovery/cli.py plan --config "$RECOVERY_CONFIG_OLD" --job oc-owned
```

exit 0/ready 仅表示计划形状可用，不代表文件权限、磁盘、key、SSH 或恢复已经验证。
缺少 required 配置、disabled required、partial/failed/unsupported 都不算通过。授权前不得执行下面写操作。

### 5.2 备份 sources 与迁移 sources 是两种不同合同

备份 sources JSON schema 为 `oc.owned-backup-sources/1`，顶层恰为 `schema/code_version/resources/uncovered`；
每个 resource 恰为 `id/kind/path/datasets/format_version/sensitivity/exclusions`。
`kind` 只有 `sqlite` 或 `tree`；path 为显式 live boundary 内相对路径；没有任意单文件 kind。
多表同库合并一个 sqlite resource，多个 owner 同树按物理锁根合并，禁止父子重叠。
选 tree 必须是 **owner lock root**，不得把子树冒充独立锁根；只针对锁文件精确排除
`.oc-storage/write.lock` 并附 reason，不排除整个 `.oc-storage`/trash/owner metadata。
敏感级别显式填写；`code_version` 记录捕获时实际旧数据/owner 格式语境，另存执行工具 SHA，不能把旧数据伪标新 authority。

核实所有旧 JSON/JSONL、DB、正文、metadata/trash、Notebook/native 内容及引用均有恢复去向。
旧工具若不能完整保护旧格式，可用已在隔离恢复验证的新 recovery adapter 捕获**未迁移的旧数据**，
但不能为使备份成功先运行 init/upgrade/import。任何本批权威材料留在 uncovered 就不可过 G2。
ACL/xattr/所有者/mtime、hardlink 拓扑、原生 Git refs/dirty/untracked/LFS/submodule/alternate/promisor 对象闭包不由通用 recipe 完整保证，
必须有各 owner 的额外获准 recipe/恢复证据；不能只保存 Git pointer 或直接复制活跃 SQLite/WAL 文件。

Notebook `notebook-dr` 是独立 job、显式 tree sources；双向 sync 不等于 backup。第三方由各 owner 独立公开 backup/restore wrapper 处理，
不读其内部表、不迁其存储、不要求同仓同格式同捕获时点；manual/partial/not-configured 如实列出。
本单只验收 OC 闭包，不能称整机灾备；若 OC 恢复依赖某第三方公开材料，仍须落实相应 recipe/对账。

### 5.3 Freeze/drain：必须关死所有旧写者

本仓**没有 freeze CLI**。`--source-stopped` / `--writers-frozen` 都是人工断言，不是自动停服证据。
core 按实际 unit/Compose/主机清单生成、审核并在回报记录逐条停止/恢复命令；不编造 unit 名。

1. 记录维护批准、起止/超时、值守人、RPO/RTO、业务拒写入口与退出条件。先确认管理通道不会被自身暂停切断。
2. 暂停选定 OC API 写入口、Information/outbox delivery、Automation/Prefect worker、CLI/sweep/OTel collector、cron/systemd timer，
   包括主机和容器副本；旧 retry/supervisor/watchdog 不得自动拉起。
3. 同步冻结所有相关跨机器 Agent/Hand、Notebook/Git 同步、编辑器/native filesystem writer 和离线重连上送。
   不全栈停 provider；仅停向本批 OC 数据写入的入口/消费任务，第三方自治系统另按 owner 批准流程。
4. 排空在途 HTTP 写、SQL transaction、文件写/同步、消息 claim/lease、后台队列；未完成外部副作用逐项定责对账。
   消息状态未知不能“重放全部 pending”；到期 lease 不是证明外部没有执行。
5. 将每一 writer 的主机、身份、旧版本、实际 PID/container、停止/禁重启证据、drain 结果登记。
   同步停写后再定冻结源/目标指纹，持续监控旧介质无新写。锁只协调合作的 migration/backup/FileStore，不能替代此步骤。

### 5.4 旧格式 backup → 离机取回 → 解密 → 不存在的空目标 restore

**G2 写操作，仅在授权窗口和上述 freeze 已验证后**：

```bash
: "${BACKUP_WINDOW_APPROVAL:?填写旧格式灾备发布及停写窗口批准引用}"
"$PY" -B ops/recovery/cli.py run --config "$RECOVERY_CONFIG_OLD" --job oc-owned \
  --apply --source-stopped --approved-window
# 人工检查本次run成功，填回实际run-id；不能拿历史成功回执覆盖失败。
: "${OLD_RUN_ID:?填写本次已published的真实旧格式run-id}"
: "${RESTORE_OLD_TARGET:?填写外部私密父目录下尚不存在的恢复目标绝对路径}"
require_abs "$RESTORE_OLD_TARGET"
test ! -e "$RESTORE_OLD_TARGET" && test ! -L "$RESTORE_OLD_TARGET"
"$PY" -B ops/recovery/cli.py verify --config "$RECOVERY_CONFIG_OLD" --job oc-owned \
  --run-id "$OLD_RUN_ID" --verification-level decrypted-owner-verify
"$PY" -B ops/recovery/cli.py restore --config "$RECOVERY_CONFIG_OLD" --job oc-owned \
  --run-id "$OLD_RUN_ID" --target "$RESTORE_OLD_TARGET" --apply --approved-window
```

restore 目标即使是已存在的空目录也拒绝；**只预建私密父目录，不能 mkdir 目标**；拒绝 live/state 重叠。
verify/restore 每次生成新尝试回执；保存原 backup run 及 verify/restore 返回的新 run ID，
通过 `status --config ... --run-id <本次尝试>` 核验，不能只查看旧成功 receipt。
需要真正独立离机 Git 上的密文 payload：证明 clone（非只比 HEAD）、ref/commit/bytes/hash、解密 plain hash、manifest、实际 owner restore。
验证级别必须达到 `decrypted-owner-verify`，恢复必须有 `isolated-owner-restore`；默认 `remote-payload` 只是密文取回。

工具会保留 `business_probes=owner-required-not-run`，**不能以 restore exit 0 替代领域验收**。
先在隔离、无投递/采集/模型/第三方写权限的恢复目标验证旧 binary + 旧 schema/所有介质，再试候选代码的迁移流程。
用精确旧 receipt 绑定的 recipe/entrypoint/config/sources/key locator 执行。身份变化默认拒绝；
只有 restore 支持 `--approve-compatibility`，操作者复核返回的 `required_compatibility_approval_sha256` 后才填精确值：

```bash
# 仅在确有身份差异、已复核且另有批准时追加到上述restore命令；不是默认重试策略。
: "${APPROVED_COMPATIBILITY_SHA256:?填写经人工审核的本次身份challenge摘要}"
[[ "$APPROVED_COMPATIBILITY_SHA256" =~ ^[0-9a-f]{64}$ ]]
# restore ... --apply --approved-window --approve-compatibility "$APPROVED_COMPATIBILITY_SHA256"
```

不能据此绕过 job/owner/source 集合、owner version/key_ref/manifest 校验；verify 无自动兼容放行。
若源漂移或窗口中断，停止并记录是否仍维持维护；重开窗口必须重新冻结和重新取得有效最终旧备份。

**G2 领域必验**：Account ID/权限/password/credential hash/撤销/session_epoch/invite/device consumed 与 TTL，
Schedule owner/resource 对应，Team body/proposal/evidence/ref/状态/revision，Usage source/event/cursor/总量，
Desk/native 正文、权限、ref/trash、旧唯一内容。只在私密环境逐字段比较，Git 仅收计数与不透明摘要/断言结果。
记录真实离机 RPO（捕获结束至当前的间隔）、RTO（取回至业务可用总时间）及旧所有介质的一致捕获窗口。

## 6. G3：schema 唯一分支与四个 owner 独立切换

### 6.1 schema 判定，不靠试错 init

先在恢复副本核对 metadata/ledger/checksum/约束，再在冻结生产源以获准只读元数据流程复核身份一致。
当前 CLI **没有独立 schema-inspect/plan 子命令**；`storage_sql check` 是完整 startup（含 object-db activation），
不能把未激活造成的 blocked 当作需要 init 的证据。由 core/Storage owner 在私密副本核验
[MigrationRegistry](../../../storage/migrations.py) 的 ledger prefix 和严格 schema 合同，保存判断依据，不能输出业务行。

| 实际状态 | 唯一获准动作 |
| --- | --- |
| 明确新目标，无库/真正空 schema；或无 ledger 且匹配完整冻结 legacy baseline | `init`；必须有 G2 和新建/基线登记批准 |
| 已有合法 ledger，migration identity/checksum/dependency 为确定性前缀且实际 schema 匹配 | `upgrade`；若已完整可显式验证/完成 WAL，不再盲跑 init |
| DDL/ledger 已提交但 WAL 激活中断 | 核验 ledger/schema 后显式 `upgrade` 完成；禁止删侧车 |
| 未知/过新/洞状 ledger、checksum 不符、无 ledger 的部分 baseline、表/列/约束不匹配 | **停止 needs-dev**；不能 IF NOT EXISTS 修补、删表/清 ledger、补空数据或 reset user_version |

合法的“已登记前缀”不等于损坏的 partial schema。未知对象需 owner 分类和保护，不擅自删除或当作迁入第三方表。
实现中 `init` 对已有 ledger 也可走后续处理，但本次运维规范**只选上表正确分支**，不以宽容行为混淆证据。

```bash
: "${SQL_MUTATION_APPROVAL:?填写备份恢复已通过后的schema修改批准引用}"
: "${DB:?填写获准OC数据库绝对路径}"
: "${STORAGE_ROOT:?填写与DB一致的Catalog绝对根路径}"
: "${SCHEMA_ACTION:?填写经owner核对后的init或upgrade，不可猜测}"
require_abs "$DB"; require_abs "$STORAGE_ROOT"
case "$SCHEMA_ACTION" in init|upgrade) ;; *) exit 64;; esac
"$PY" -B -m oc_app.hosts.cli.storage_sql "$SCHEMA_ACTION" --database "$DB"
```

成功 exit 0、`status=ready`；`registered` 是**本次 pending 数**，不是最终 ledger 总数。
期望完整注册 **20 migrations、48 owner 业务表**，另有 `oc_storage_migration` ledger 表；
core 要报告**实际** counts/ID/checksum/schema 摘要并解释差异，不照抄设计数字。保留 unknown 表，不借机修改 migration SQL/checksum。
schema 操作 exit 2/blocked、约束/完整性/外键异常或版本偏离，立即停；普通启动不自动建库/升版。

### 6.2 Owner migration sources 精确表

下列 `--source NAME=ABSOLUTE_FILE` 指**冻结的普通文件**，不是备份 sources JSON。
每个输入限 64 MiB；不能为绕过限制切碎并假称同一格式，需要 owner 评审。源/计划均私密、不得 symlink。

| dataset | 必填 NAME / 文档形状 | 按实际清单补充与等价验收 |
| --- | --- | --- |
| account | **恰好** `users`、`credentials`、`devices`。users 为 schema_version 1/2 + users/invites；credentials 为 oc.account-credentials/1 + credentials；devices 为 oc.account-device-authorizations/1 + authorizations | users 含 invites，不存在独立 invites source。逐用户、邀请、credential、device 保持 ID/权限 revision/scrypt 参数及 hash/撤销/session_epoch/TTL/approved/consumed_at，不续期、不复活旧授权 |
| schedule | **恰好** `ownership`；schema_version 1、own 映射 | key 为 cron:resource、value 为 owner；只迁 OC ownership，不迁第三方 cron job authority，不运行 run-now |
| team | **至少** `drafts`（draft_id 列表，含 body/status/created_at）、`ops`（schema_version 1，runs/routines/promotions）、`learning`（schema_version 1，tasks/batches/recommendations） | `acquisition:<id>`：id 为 `ta_` 加24位小写十六进制，task_id 对应、schema_version 1/2/3；`taskset:<id>`：`tset_` 标识、skillopt_sleep.tasks.v1、reviewed=true；`suggestions:team`、`suggestions:project:<slug>`。逐文件显式列出全部实际存在类别，不自动扫描；校验 promotion→draft、acquisition→draft、run/routine→taskset、learning 引用、body/proposal/evidence、业务 revision；SQL初始record revision与payload revision分开记录 |
| usage | **至少一个** `events:<source>` JSONL，加**必填** `cutover` | cutover **恰好** overlap_reconciled=true、cursor_scopes 数组，必须真有重叠对账审批；每个 scope 对应 `cursor:<scope>`，内容为非负整数counter映射。`sweep` 可选但实际有就必须纳入：恰好 at/results；at 非负、results 对象。cursor scopes 与所选 cursor 集合严格相等 |

Team 必需类别即使为空也要提供已证明真实为空的合法文档；“optional”仅表示 parser 可省，不表示可以丢掉线上存在数据。
Usage JSONL 必须完整换行、无空行/坏行/尾部半行；历史 identity 为 `legacy:<source>:<file-digest>` + 物理行号，
不以 payload hash 合并合法独立事件。同一物理 event 文件的不同路径别名/硬链接（相同 device/inode）重复选取拒绝。
旧 ledger 之间及历史/运行采集重叠由 owner 对账，不保证自动去重。
缺 users/credential/device/ownership/Team/Usage 旧源必须 blocked，**不能用 `--empty` 代替缺源**；
`--empty` 仅另有“真正全新部署且无任何历史数据”证据才可使用，本次不提供捷径模板。

```bash
: "${USERS_SOURCE:?填写冻结users绝对文件}"
: "${CREDENTIALS_SOURCE:?填写冻结credentials绝对文件}"
: "${DEVICES_SOURCE:?填写冻结devices绝对文件}"
: "${ACCOUNT_PLAN:?填写私密外部目录下尚不存在的account计划绝对文件}"
for p in "$USERS_SOURCE" "$CREDENTIALS_SOURCE" "$DEVICES_SOURCE" "$ACCOUNT_PLAN"; do require_abs "$p"; done
"$PY" -B -m oc_app.hosts.cli.owner_storage plan --dataset account --database "$DB" \
  --source "users=$USERS_SOURCE" --source "credentials=$CREDENTIALS_SOURCE" \
  --source "devices=$DEVICES_SOURCE" --plan-file "$ACCOUNT_PLAN"

: "${OWNERSHIP_SOURCE:?填写冻结ownership绝对文件}"
: "${SCHEDULE_PLAN:?填写新的私密schedule计划绝对文件}"
require_abs "$OWNERSHIP_SOURCE"; require_abs "$SCHEDULE_PLAN"
"$PY" -B -m oc_app.hosts.cli.owner_storage plan --dataset schedule --database "$DB" \
  --source "ownership=$OWNERSHIP_SOURCE" --plan-file "$SCHEDULE_PLAN"

: "${DRAFTS_SOURCE:?填写冻结drafts绝对文件}"
: "${OPS_SOURCE:?填写冻结Team ops绝对文件}"
: "${LEARNING_SOURCE:?填写冻结learning绝对文件}"
: "${TEAM_PLAN:?填写新的私密team计划绝对文件}"
: "${TEAM_SOURCES_APPROVAL:?填写完整可选来源清单及逐项存在或不存在的批准引用}"
for p in "$DRAFTS_SOURCE" "$OPS_SOURCE" "$LEARNING_SOURCE" "$TEAM_PLAN"; do require_abs "$p"; done
TEAM_EXTRA_SOURCES=()
# 操作者在执行plan前按清单逐个追加，不用glob、不自动扫描。例如：
# TEAM_EXTRA_SOURCES+=(--source "acquisition:${ACQUISITION_ID:?}=${ACQUISITION_FILE:?}")
# TEAM_EXTRA_SOURCES+=(--source "taskset:${TASKSET_ID:?}=${TASKSET_FILE:?}")
# TEAM_EXTRA_SOURCES+=(--source "suggestions:team=${TEAM_SUGGESTIONS_FILE:?}")
# TEAM_EXTRA_SOURCES+=(--source "suggestions:project:${PROJECT_SLUG:?}=${PROJECT_SUGGESTIONS_FILE:?}")
# 每个追加路径先require_abs，核对清单无遗漏；空数组必须有实际不存在证据。
"$PY" -B -m oc_app.hosts.cli.owner_storage plan --dataset team --database "$DB" \
  --source "drafts=$DRAFTS_SOURCE" --source "ops=$OPS_SOURCE" --source "learning=$LEARNING_SOURCE" \
  "${TEAM_EXTRA_SOURCES[@]}" --plan-file "$TEAM_PLAN"

: "${HISTORICAL_SOURCE_ID:?填写获准稳定历史source标识}"
: "${EVENTS_SOURCE:?填写冻结JSONL绝对文件}"
: "${CUTOVER_SOURCE:?填写人工对账后的cutover绝对文件}"
: "${USAGE_PLAN:?填写新的私密usage计划绝对文件}"
: "${USAGE_SOURCES_APPROVAL:?填写完整events/cursor/sweep清单及重叠处置批准引用}"
for p in "$EVENTS_SOURCE" "$CUTOVER_SOURCE" "$USAGE_PLAN"; do require_abs "$p"; done
USAGE_EXTRA_SOURCES=()
# 按清单追加所有其他events、每个cursor_scopes项及现存sweep；路径逐个require_abs。
# USAGE_EXTRA_SOURCES+=(--source "events:${OTHER_SOURCE_ID:?}=${OTHER_EVENTS_FILE:?}")
# USAGE_EXTRA_SOURCES+=(--source "cursor:${CURSOR_SCOPE:?}=${CURSOR_FILE:?}")
# USAGE_EXTRA_SOURCES+=(--source "sweep=${SWEEP_FILE:?}")
"$PY" -B -m oc_app.hosts.cli.owner_storage plan --dataset usage --database "$DB" \
  --source "events:$HISTORICAL_SOURCE_ID=$EVENTS_SOURCE" --source "cutover=$CUTOVER_SOURCE" \
  "${USAGE_EXTRA_SOURCES[@]}" --plan-file "$USAGE_PLAN"
```

计划是独占创建的 0600 artifact；先建私密父目录，不覆盖旧计划。逐 dataset 审批、执行下面三步，**不一次批量激活四个 owner**：

```bash
: "${DATASET:?填写account或schedule或team或usage}"
: "${OWNER_PLAN:?填写该dataset已审查计划绝对文件}"
: "${APPROVED_PLAN_DIGEST:?填写人工核准的该owner plan_digest}"
: "${OWNER_CUTOVER_APPROVAL:?填写该owner授权与全writer停写排空证据引用}"
require_abs "$OWNER_PLAN"
case "$DATASET" in account|schedule|team|usage) ;; *) exit 64;; esac
[[ "$APPROVED_PLAN_DIGEST" =~ ^[0-9a-f]{64}$ ]]
"$PY" -B -m oc_app.hosts.cli.owner_storage apply --dataset "$DATASET" --database "$DB" \
  --plan-file "$OWNER_PLAN" --approved-plan-digest "$APPROVED_PLAN_DIGEST"
"$PY" -B -m oc_app.hosts.cli.owner_storage verify --dataset "$DATASET" --database "$DB" \
  --plan-file "$OWNER_PLAN"
# 人工检查equivalent及字段/计数后，仍保持维护，才执行：
"$PY" -B -m oc_app.hosts.cli.owner_storage activate --dataset "$DATASET" --database "$DB" \
  --plan-file "$OWNER_PLAN" --approved-plan-digest "$APPROVED_PLAN_DIGEST" --writers-frozen
```

对应成功状态 `verified-not-activated` → `equivalent` → `active`，每步 exit 0；失败 exit 1 立即停止。
apply **没有自动停写**；即使只有 activate 强制要求 `--writers-frozen`，全程仍须冻结。
owner CLI 非空目标只接受**每个字段完全一致**，没有 `--allow-nonempty`、追加或覆盖开关，不能 INSERT OR REPLACE/清表“修复”。
verify 对 Usage 同时核对 owner/source/hour 总量。Account apply 是显式权限切换，会将 DB/已有侧车设 0600，
core 必须先核准执行 UID 和所有消费者的访问模型，不临时 chmod 放宽只读认证。
激活后旧 JSON/JSONL 是只读 quarantine，不再作为 authority；不能让旧进程/脚本继续写。

## 7. G4：文件物理切换与 SQL Catalog scope 分开

只选择已批准 legacy Desk principal root 和具体 Project docs；project-docs 映射到中央 Desk 的 projects/slug/documents。
当前支持六个 collection：product/design/adr/research/runbook/reference；其他 native/notes/resources 路由须独立盘点，
不能硬塞未知 collection 或对 Notebook/Git 工作树运行该迁移。

```bash
: "${FILE_PLAN:?填写新的私密文件计划绝对路径}"
: "${DESK_OWNER:?填写已审核中央Desk custody principal}"
: "${LEGACY_DESK:?填写冻结legacy Desk绝对根}"
: "${PROJECT_SLUG:?填写本批明确Project标识}"
: "${PROJECT_DOCS:?填写该Project冻结docs绝对根}"
for p in "$FILE_PLAN" "$LEGACY_DESK" "$PROJECT_DOCS"; do require_abs "$p"; done
"$PY" -B storage/storage-ops/migrate_context_storage.py plan \
  --storage-root "$STORAGE_ROOT" --plan "$FILE_PLAN" --owner "$DESK_OWNER" \
  --legacy-desk "$LEGACY_DESK" --project-docs "$PROJECT_SLUG=$PROJECT_DOCS"
```

上例仅适用于这两个源都真实存在；按审批明确删去未选源或重复 `--project-docs` 增加其他项目，不能以缺路径冒充空树。
目标非空时必须**计划阶段**人工批准并追加 `--allow-nonempty`，否则 import 会拒绝；不要在 import 临时补旗标。
plan 可能 exit 0 但 `counts.conflict > 0`，这不是可迁移。检查 old-only/new-only/equal/conflict、字节、权限与实际 root identity。
所有 conflict 人工/领域决策，保留双方原件和决策记录；**不得按 mtime 自动选新**。审批后如内容变化，重新生成新 plan/digest。
source/target 重叠、重复映射、symlink/hardlink、ACL/xattr、Git metadata、非空旧 trash、未解释临时文件均先停止专项恢复评审。
不删除/排除旧 trash 让程序过关；只有新空安装才可另批 `--fresh`，不是本次迁移默认。

```bash
: "${APPROVED_FILE_PLAN_DIGEST:?填写人工审核的文件plan_digest}"
: "${FILE_CUTOVER_APPROVAL:?填写文件迁移及native全写者冻结批准引用}"
[[ "$APPROVED_FILE_PLAN_DIGEST" =~ ^[0-9a-f]{64}$ ]]
"$PY" -B storage/storage-ops/migrate_context_storage.py import \
  --storage-root "$STORAGE_ROOT" --plan "$FILE_PLAN" \
  --approved-plan-digest "$APPROVED_FILE_PLAN_DIGEST" --writers-frozen
"$PY" -B storage/storage-ops/migrate_context_storage.py verify \
  --storage-root "$STORAGE_ROOT" --plan "$FILE_PLAN"
# 审核verified-not-active及内容/权限/ref后执行：
"$PY" -B storage/storage-ops/migrate_context_storage.py activate \
  --storage-root "$STORAGE_ROOT" --plan "$FILE_PLAN" \
  --approved-plan-digest "$APPROVED_FILE_PLAN_DIGEST" --writers-frozen
```

期望 exit 0，`imported-not-active` → `verified-not-active` → `active`。文件 verify 会写 context-import receipt；
source/target/receipt 漂移即停。部分 import 保留中间态，不盲目重跑：

```bash
: "${FROZEN_FILE_ROOT:?填写需诊断的已冻结OC文件绝对根}"
: "${FILE_RECOVERY_REPORT:?填写外部私密目录下新的诊断报告绝对文件}"
require_abs "$FROZEN_FILE_ROOT"; require_abs "$FILE_RECOVERY_REPORT"
( set -o noclobber
  "$PY" -B storage/storage-ops/plan_file_recovery.py --root "$FROZEN_FILE_ROOT" > "$FILE_RECOVERY_REPORT"
)
```

此诊断 plan 包含私有路径/hash，留私密，不入 Git；无 apply/delete/GC 参数。保留失败目标供 owner 决策。
FileStore 只读要预置 `.oc-storage/write.lock`，普通 reader 不 mkdir/chmod；缺锁是能力失败，不是空数据。
中央 Desk import 建相应锁；其他原位 Goal/Task/Memory/Notebook 根必须由获准 owner writer 生命周期显式初始化并验收，
不在只读服务启动时补锁、不自造统一初始化 CLI。

文件激活仅授予 **context-files**；四 owner 的 SQL authority、schema ledger 与 **object-db** scope 是另外的独立证据。
所有相关物理切换、owner verify、DB 路径/Catalog 对应完成后才执行 SQL scope：

```bash
: "${APPROVED_PHYSICAL_CUTOVER_DIGEST:?填写人工核准的物理切换证据SHA256，不是随意复制旧摘要}"
[[ "$APPROVED_PHYSICAL_CUTOVER_DIGEST" =~ ^[0-9a-f]{64}$ ]]
"$PY" -B -m oc_app.hosts.cli.storage_sql activate --database "$DB" \
  --storage-root "$STORAGE_ROOT" --mode migrated \
  --source-digest "$APPROVED_PHYSICAL_CUTOVER_DIGEST" --approved
"$PY" -B -m oc_app.hosts.cli.storage_sql check --database "$DB" --storage-root "$STORAGE_ROOT"
```

不复制旧 layout/activation digest 冒充新布局已验证；现存旧 scope 是否兼容须实际 check。
scope 成功也不证明业务正确或自动改变所有运行进程。激活不放行旧 fallback；缺 SQL/authority/layout 要 fail closed，
不降级匿名、不自动重建 founder、不回读旧 JSON/旧 Project docs。

## 8. G5：精确定向服务部署，保证真正同代

core 根据当前 [Ops 环境声明](../../../ops/environments/core.yaml)、实际生成的 Compose、systemd/native writer 清单，
核准 **project ID + service name** 与 unit 的映射。不能把 unit ID 直接当 `--only` service，不能猜服务名。
所有 API、Account ro reader、Information delivery、Automation worker、CLI/cron/native/cross-machine caller 均逐一锁定版本、DB/root、image digest。
旧部署反复重启、常驻模块仍加载旧源码、旧 cron 指向另一个 checkout 都算混代，不能只证明一个 HTTP 容器更新。

已核对 [Ops CLI](../../../ops/deploy/oc.py) 支持定向 `--only PROJECT:SERVICE`（可重复/逗号分隔）、
`--skip-build`、`--force-recreate`；后两者必须配 `--only`。**禁止本单执行全栈 up.sh/无 --only apply/clean rebuild/prune**。
定向 up 使用 `--no-build --no-deps`，但 apply_targeted 仍会获取/物化 source locks、生成 runtime、准备 managed paths；
选中特定 cron 服务还会 reconcile schedule。`apply` 的 preflight 是在线模式，且 target plan 并不提前证明 service 真存在。
必须审核这些旁效应和实际命令；如不能保证本批边界，维持 blocked，改用另经 Ops 批准的精确部署方案，不能绕门全栈重建。

```bash
: "${DEPLOY_ENVIRONMENT:?填写实际Ops environment标识}"
: "${APPROVED_TARGETS:?填写审核过的非空PROJECT:SERVICE列表，逗号分隔}"
"$PY" -B ops/deploy/oc.py plan --environment "$DEPLOY_ENVIRONMENT" --only "$APPROVED_TARGETS"
```

plan 默认不读取真实 env 内容；但只能验证 project 选择形状。core 在获准私密环境核对实际 Compose `config --services`，
不能打印展开后的 secrets。部署前准备好已通过隔离测试的精确 image 并核验本地 image/tag 绑定；
`--skip-build` 不负责拉取/固定 image，不能指望旧 tag 自动变成新版本。

```bash
# 只有G2–G4通过、实际命令清单获批、旧writer仍关闭时执行。
: "${DEPLOY_WINDOW_APPROVAL:?填写定向部署与在线preflight旁效应批准引用}"
: "${DEPLOY_ENV_FILE:?填写获准私密环境文件绝对路径，仅由部署工具读取}"
require_abs "$DEPLOY_ENV_FILE"
"$PY" -B ops/deploy/oc.py apply --environment "$DEPLOY_ENVIRONMENT" \
  --env-file "$DEPLOY_ENV_FILE" --only "$APPROVED_TARGETS" \
  --skip-build --force-recreate --confirm-apply
```

若确需现场定向 build，须另批构建依赖/网络/磁盘并重新验收 image，再决定不用 `--skip-build`；不可默认现场编译替换已测镜像。
服务恢复按**先只读/认证 → 受控写入口 → 一般流量 → 后台/采集/cron/native**分批选择 targets；
worker 如随 API 同进程启动，必须先有已验证的维护/出口隔离机制，否则不能声称“先只读”，维持 blocked。
每批记录真实部署命令、停止/启动命令、exit、receipt、container/PID、image ID/digest、启动时间及旧进程消失证据。
Ops 定向验证只是 running/health，不是业务 E2E 通过。

### 8.1 业务验收顺序和成功判据

1. **隔离恢复/候选栈**先过全部数据/故障合同；真实服务先认证和 ro 读取，不能用线上数据做故障注入。
2. **Account/auth/ro**：现有短期会话/token、登录、禁用/撤销及时生效、session_epoch/权限变更、邀请、device 一次性 consume/TTL、
   Project membership；DB 缺失/损坏/版本错要拒绝而非匿名开放。ro 挂载不能写，writer lastclose/重启后仍见实时撤销。
3. **Desk/Project/Workspace**：同一文档两个入口修改 CAS/配额/trash/ref 一致，actor/owner 与 founder-only 边界不变；
   Goal/Task/Memory/Notebook 原生正文与路由正常，旧独有内容不丢，旧 docs fallback 已禁。
4. **Information/Outbox/token lease**：事件和 Outbox 真 UoW，同 payload 幂等、异 payload 冲突，过期 token/旧 worker 不得 ack/release 新 claim；
   故障注入只在隔离。线上未知投递先公开接口/receipt 对账，不重放产生重复外部消息。
5. **Automation/RuntimeCenter**：合并保留的 failed_grace_seconds、configure_storage 同 factory、agent 缺省及 E2E 更新均用实际候选验证；
   不得因存储切换退回上游旧行为或连接到另一个 DB。
6. **Team**：draft body/审批状态、acquisition 恢复、taskset 引用/单向导出、learning/suggestion；不借验证重新审批/发布。
7. **Usage**：固定来源 endpoint/实例身份与 cursor scope 映射，启动/重启/分页保持稳定；event+cursor 同事务/CAS，失败 cursor 不前进。
   按 owner/source/hour 记录迁前后数量/计量差异；counter 缺失/降低、source generation 变化按合同对账，不能清零 cursor“治好”。
   推送无稳定 ID/无缓冲时丢重风险与实际缺口显式记账；fail-soft 不等于无损。provider 仅公开接口，第三方 cursor 不改。
8. **Cron/Notebook/native/跨机器**：所有旧写者为零，新版本指向唯一 authority；sync 与 backup 分离，恢复 schedule ownership 不更改 provider cron 真相。
   逐个恢复后复核锁、路径、旧源无写与事件/正文对账；未确认重连写者不能结束观察。

### 8.2 实际 E2E 是另一个明确授权门

[E2E 入口](../../../e2e/run.sh) 的 `contract regression` 是隔离 stack，不能代替真实 Agent/跨机路线。
`full` 会真实访问部署与 provider，可能创建任务/消息、调用模型和消耗 token；
须授权**专用 test tenant/account/project/workspace**、provider 副作用/费用/清理范围，不能用真实日常项目试跑。

```bash
: "${E2E_LIVE_APPROVAL:?填写测试租户及真实provider副作用/费用/清理授权引用}"
: "${OC_E2E_COCKPIT_ORIGIN:?通过受控环境注入测试部署origin}"
: "${OC_E2E_PROJECT:?通过受控环境注入专用测试project}"
# 认证由安全通道注入进程环境，不在命令行/历史/文档中赋真实值。
# 需OC_E2E_SESSION_TOKEN，或OC_E2E_USER与OC_E2E_PASSWORD。
bash e2e/run.sh full regression
```

当前 full 只选择有 full 资格的 J03/J08/J10/J11/J12；不能把未覆盖 journey 当实际线上通过。
J11/J12 还要求 `OC_E2E_{CORE,BEIJING,SINGAPORE}_HOST_ID`、对应 workspace、
`OC_E2E_{CODEX,PI}_AGENT_ID`、`OC_E2E_{BEIJING,SINGAPORE}_{PROJECT,RUNNER}` 的真实授权拓扑，
变量只经进程环境注入；选择/主机/权限/浏览器依赖不齐即 blocked，不允许零测试/skip 假绿。
记录所选 journey、实际测试数、exit、清理结果和脱敏证据；原始 Playwright artifact 可能包含 payload/截图/token，禁止进 Git。
测试覆盖空白由上节专门探针补，不能只报页面打开成功。

## 9. G6：观察、checkpoint 与新格式灾备

观察窗口由 owner 根据实际风险/业务周期和 RPO/RTO 批准，填写开始/结束、阈值、采样频率和响应人，不能固定“等几小时即可”。
持续核对：新写入/旧写入零、SQL busy/lock wait/失败、WAL bytes/frames/增长率与磁盘余量、checkpoint busy/pressure admission、
只读认证/撤销延迟、进程重启、Outbox claim/重投、Usage source/cursor/丢重缺口、文件 CAS/配额/ref/native 对账。
不以无报警替代可核实的指标；RPO 包含最后**可恢复离机**材料时点，RTO 包含依赖/解密/所有介质/领域恢复而非仅下载时间。

```bash
# 有单独维护批准时，默认受控PASSIVE checkpoint；它不是纯读取。
: "${CHECKPOINT_APPROVAL:?填写checkpoint窗口与reader影响批准引用}"
"$PY" -B -m oc_app.hosts.cli.storage_sql checkpoint --database "$DB"
# 若busy且需RESTART，仅在已批准reader gap再单独执行；不能自动重试升级。
# "$PY" -B -m oc_app.hosts.cli.storage_sql checkpoint --database "$DB" --restart
```

checkpoint exit 2 / busy 不算成功，保持保护并诊断 reader/writer。**禁 immutable、TRUNCATE、unlink WAL/SHM/锁文件**，
不直接拷贝活跃 DB+侧车、不让旧 unmanaged SQLite 进程清侧车；侧车和稳定锁不是可随手清理的垃圾。

新 authority 放量并达到约定观察点后，必须再次冻结/排空相应 writers，在新窗口执行**新格式** backup：

```bash
: "${RECOVERY_CONFIG_NEW:?填写新authority覆盖完整且版本正确的私密config绝对文件}"
: "${NEW_BACKUP_WINDOW_APPROVAL:?填写新格式停写/离机发布授权引用}"
require_abs "$RECOVERY_CONFIG_NEW"
"$PY" -B ops/recovery/cli.py plan --config "$RECOVERY_CONFIG_NEW" --job oc-owned
"$PY" -B ops/recovery/cli.py run --config "$RECOVERY_CONFIG_NEW" --job oc-owned \
  --apply --source-stopped --approved-window
: "${NEW_RUN_ID:?填写该次成功published的新格式run-id}"
: "${RESTORE_NEW_TARGET:?填写另一尚不存在的隔离恢复绝对目标}"
require_abs "$RESTORE_NEW_TARGET"
test ! -e "$RESTORE_NEW_TARGET" && test ! -L "$RESTORE_NEW_TARGET"
"$PY" -B ops/recovery/cli.py verify --config "$RECOVERY_CONFIG_NEW" --job oc-owned \
  --run-id "$NEW_RUN_ID" --verification-level decrypted-owner-verify
"$PY" -B ops/recovery/cli.py restore --config "$RECOVERY_CONFIG_NEW" --job oc-owned \
  --run-id "$NEW_RUN_ID" --target "$RESTORE_NEW_TARGET" --apply --approved-window
```

新 sources 必须包含 SQL owner authority、schema ledger、Catalog activation、正文/native/metadata 等实际新闭包，
先在隔离目标校验再按批准恢复 writer。新配置/路径/receipt 不覆盖旧配置和旧 backup 证据。
再次完成新 image 的 ro/auth/正文/hash/ref/Usage cursor/lease 等领域探针；工具 restore 成功仍不是 business probe 成功。

调度只支持**指定已 published run 的 verify-only cron**，不是自动备份/自动停服或自动发现 latest。
[cron reconciler](../../../ops/deploy/reconcile_host_cron.py) 支持 `--recovery-config/--recovery-run-id/--recovery-job`、`--check`、`--env-file`；
先获准检查现有整份 cron 变更影响，不直接 reconcile 导致被暂停的同步恢复：

```bash
# 只在获准读取cron及指定env路径后执行；--check仍会读取crontab，不是离线fixture。
: "${CRON_REVIEW_APPROVAL:?填写cron审计授权引用}"
"$PY" -B ops/deploy/reconcile_host_cron.py --check --env-file "$DEPLOY_ENV_FILE" \
  --recovery-config "$RECOVERY_CONFIG_NEW" --recovery-run-id "$NEW_RUN_ID" --recovery-job oc-owned
```

exit 0 表示文本已 reconcile，exit 1 表示 drift；不是 backup 健康证明。去掉 `--check` 会写实际 crontab，
必须单独批准完整 diff，去重旧 OC/第三方重叠 backup 项而不改 unrelated cron；原 Notebook sync 不自动视为灾备。
保留策略要写清旧源、旧 snapshot、旧 key/receipt/config、每个 owner 远端 ref、明文 staging 的期限/空间/责任人。
**本单默认不删除任何旧源、旧 snapshot、WAL/SHM/锁、backup ref 或 volume**；保留决定可为“继续保留至某条件”，
删除与 key 退役单独批准，不能随切换自动 GC。

## 10. 回退不是无损恢复旧快照

| 失败时点 | 允许路径与证据 | 禁止做法 |
| --- | --- | --- |
| 尚未改数据 | 若原 schema/介质完全未变，可保持旧 authority；确认新旧 binary 兼容后决定是否仅回退代码 | 新旧进程混跑、未知 schema 上直接起旧 binary |
| schema/import/activation 后但尚无新业务写/外部副作用 | 再冻结新进程，证明无新写；使用**已演练的旧 binary + 旧 schema + 同一窗口所有相关介质/配置**在空目标恢复并切回，记录停写缺口 | 只回 DB 不回文件/authority/配置，或旧 binary 配新 schema；覆盖活跃库/删除失败目标 |
| 已有新写（包括测试创建的账号/撤销/正文/计量/投递） | 默认维护状态下**前向修复**；若需回旧版，先设计/验证增量反迁移和公开副作用对账，或由用户明确接受数据丢失并界定时间/范围 | 直接旧 snapshot 覆盖后宣称无损；复活已撤销 credential、倒退 session_epoch、重复 device consume、单独回退 cursor/lease |
| 灾难恢复/跨 owner | 每个 owner 用自身 recipe/version/capture time 独立恢复，公开接口核对跨域 ref/外部执行和缺口 | 把不同捕获时点 backup 拼成“全系统统一 checkpoint”或自动重放 provider 副作用 |

“切换时间很短”不是无新写证据。恢复旧 authority 之前必须关死所有新写者和自动重启入口。
保持旧源、失败目标、侧车、旧 snapshot/refs 供诊断；不清空共享库、不重置 metadata、不删除旧文件腾空间。
如需损失接受，报告实际缺口、撤销/权限安全影响、Usage 计量修正和重复消息处置批准，不用笼统“可回滚”。

## 11. core 下一条 002 回报必填模板（仅内嵌，不预创建 core 消息）

按 [交接协议](../README.md) 和 [core 模板](../_template/NNN-core-report.md) 新建下一条 002-core-report.md；
若已有更高序号先协调，不覆盖。推送后该 report 同样不可变；新失败/继续进展用下一条新消息。
下列 `status` 默认 blocked，**仅当 G0–G6 全部适用必需项满足才改 done**。未执行填 NOT RUN 与原因，不能留空或写推测 PASS。

````markdown
---
ticket: 2026-09-11-oc-owned-storage-cutover
seq: "002"
side: core
status: blocked
---

# OC 自有存储切换 — 002 · core → dev

## 结果与闸门
- 一句话结论：
- G0/G1/G2/G3/G4/G5/G6：各自PASS/BLOCKED/FAILED/NOT RUN、批准人/引用、UTC起止。
- 停在哪个闸门；当前维护/旧新writer状态；下一步谁做、哪台机器、缺什么权限/输入。
- 仅需代码/合同修正用needs-dev；status done只在全部必要验收完成时填写。

## 实际版本、镜像与运行环境
- 实际git HEAD完整SHA、批准候选SHA、与origin/master关系、差异审查；同仓Cockpit SHA。
- 主代理合并后验收引用，不能使用合并前98full替代。
- 每个受影响unit/project/service/container/PID：old/new image ID+digest、构建SHA、启动时间、依赖版本。
- OS/kernel、Python完整版本、SQLite版本/dbconfig能力、UID/GID、mount ro/rw与DB/WAL/SHM权限。
- 真实路径私密映射表引用；Git中只给DB/root/native/backup/restore别名与别名去重关系。
- pull前自动发布/热加载核验、禁用/隔离审批及旧进程未随源码更新的证据。

## Writer 清单和审批
- API/worker/CLI/cron/timer/sweep/sync/native/跨机器writer逐项版本、停写/禁重启/排空/恢复证据。
- 授权窗口、RPO/RTO/容量预算、maintenance和外部副作用未决项；人工freeze命令原文及exit。

## 旧格式备份与恢复（G2前置）
- 每owner recipe/entrypoint SHA、code_version、sources摘要、覆盖/排除/未覆盖、capture start/end。
- old run/owner backup ID、远端ref/commit/payload bytes/hash、verify尝试ID、restore尝试ID。
- SSH pin/identity locator审批（不含原文/key）、GPG托管与独立取回证明、可信receipt保存位置别名。
- 真实离机clone/decrypt/manifest/不存在空目标restore结果，旧binary/schema/所有介质领域探针。
- 实测RPO/RTO与恢复缺口；兼容challenge批准（若有），不能只报remote HEAD。

## schema / owner / 文件 / activations
- schema分支init或upgrade及依据；实际20 migrations/48业务表预期与实测、ledger/checksum/schema摘要。
- account/schedule/team/usage：完整source名称清单的私有引用、计划digest、源/目标摘要、各表counts、apply/verify/activate状态和时间。
- Account hash/session_epoch/撤销/device consume/TTL等价；Team body/ref/revision；Schedule ownership；Usage source/cursor及按owner/source/hour对账。
- 文件old-only/new-only/equal/conflict计数、人工冲突决策、nonempty批准、唯一内容/ref/trash/native/ACL闭包。
- context-files与object-db scope分别记录；四owner authority另列；旧fallback禁用、旧源写入0证据。

## 部署、测试和命令记录
- 真实unit/Compose审核后的精确停止/启动/定向部署命令、旁效应范围、exit、receipt；未使用全栈clean rebuild。
- 隔离full：实际主解释器、完整argv、planned/completed/passed、source start/end、changed、耗时、summary引用、无skip/残留子进程。
- Python3.12整套业务与实际生产image额外验收；compat3.12/3.11、ssh-netns、GPG/Git/只读生命周期依赖状态。
- contract E2E与授权full E2E分开：test tenant/project别名、journey/数量/exit、provider费用/副作用/清理证据。
- ro/auth/Desk/Information+Outbox tokenlease/Automation/RuntimeCenter/Team/Usage/cron/Notebook/native对账各项结果。
- 每条命令原文（值仅用稳定脱敏别名）、退出码、UTC起止、相关错误前后约20行；每片段≤100行。
- 原始命令与日志私密留存引用；不含secret、真实env全文、credential hash、cookie、业务payload或原始截图。

## 观察、新格式恢复与保留决定
- 观察窗口/阈值/采样记录，RPO/RTO、最低空间、WALpressure/checkpoint busy、锁/认证/消息/Usage/file指标。
- 新格式backup run/ref/verify/restore尝试ID与clone/decrypt/空目标restore/领域探针；每owner独立capture时点。
- verify-only cron引用和diff审批、旧重叠调度处置；自动backup/stop/resume未实现的边界。
- 旧源/旧快照/侧车/旧image/config/key/receipt/远端ref的保留期限或条件、负责人；删除单独批准。
- 如回退：是否已有新写、介质一致性、前向修复或损失接受/反迁移/外部副作用对账结果。

## 阻塞/需dev行动/长期结论
- 每个BLOCKED或NOT RUN：机器、权限、缺失输入/依赖、风险、解除责任人；不以skip代PASS。
- 需要dev改什么；需要用户批准什么；没有则明确“无”。
- 关单时哪些结论应上浮到ADR/runbook及责任人，不在已推001中补写。
````

## 12. 本消息核对依据及 CLI 易误用点

已阅读 [dev 模板](../_template/NNN-dev-brief.md)、[执行计划](../../briefs/oc-owned-storage-execution-plan.md)、
[最新最终状态](../../evidence/oc-owned-storage-final-status-2026-09-10.md)、[Ops recovery README](../../../ops/recovery/README.md)，
并逐项核对 [owner CLI](../../../oc_app/hosts/cli/owner_storage.py)、[owner runner](../../../oc_app/bootstrap/owner_import.py)、
[Account converter](../../../oc_app/modules/account/adapters/migration.py)、[Schedule converter](../../../oc_app/modules/schedule/adapters/migration.py)、
[Team converter](../../../oc_app/modules/team/adapters/migration.py)、[Usage converter](../../../oc_app/modules/team/adapters/usage_migration.py)、
[SQL CLI](../../../oc_app/hosts/cli/storage_sql.py)、[文件 CLI](../../../storage/storage-ops/migrate_context_storage.py)、
[文件迁移实现](../../../storage/context_cutover.py)、[owner backup CLI](../../../storage/storage-ops/backup_oc_owned.py)、
[backup sources 合同](../../../storage/owned_backup.py)、[Ops recovery CLI](../../../ops/recovery/cli.py)、
[full harness](../../../storage/storage-ops/verify_owned_storage.py)、[E2E README](../../../e2e/README.md)。

待 core 判定而非文档猜测的点：真实 schema inspection 工程流程、完整 sources、原位非 Desk 根的 writer 初始化、
部署 targets/热加载/定向旁效应、真实 image/UID/mount 能力及业务探针命令。任何缺项维持 blocked。
明确无该 CLI：自动 freeze/drain、全局 checkpoint、自动 rollback/GC、schema-inspect、owner 非空强制覆盖。
明确不同旗标：owner 用 `--plan-file` + `apply`；file 用 `--plan` + `import`；backup run 的审批不是 SQL/owner/部署审批。
上述内容是**可执行交接计划，不是已经执行的生产结果**。
