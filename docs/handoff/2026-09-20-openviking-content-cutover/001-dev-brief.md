---
ticket: 2026-09-20-openviking-content-cutover
seq: "001"
side: dev
---

# OpenViking 正文与统一灾备生产切换 — 001 · dev → core

> **推送后不可变；补充请新增下一序号消息。** 用户授权代码推送 master，并交 core 执行剩余部署、测试、迁移。
> 本机未连接生产、未迁移或删除真实数据。**接单后逐门执行，不把本页一次性当脚本运行。**
> 不允许先全栈部署再补迁移：新版正文没有 local fallback，缺配置/未初始化会明确拒绝服务。

## 1. 发布锚点与范围

只有 one-creator 一个源码仓库，Cockpit 同仓。

- 实现基线：`d7fa922a7a1d616cb6c19feaa24a5c3beb464194`。
- 本次功能提交：**`37ba083531959be94c19cb13f56a550bfcafacad`**，184个相关变更路径；本消息随后独立提交，不使用自引用SHA。
- core 必须记录实际 HEAD、部署 image ID/digest、环境事实与每条命令退出码；后继源码变更需重新审核和验证。
- 开发提交保留原 Account recovery/first-Owner、手册、语音/Web Push、Tailnet 必填约束及原 E2E retain/异步行为。
并行工作区的相关删除/回退没有纳入本次发布，Hackathon、个人配置、team生成内容也不提交。

本次包含 Desk 命名与本地正文代码退役、Desk/Memory/Task/Project notes/resources/Goal 的唯一 OV authority、
scoped search 与 Cockpit入口、七来源迁移、required provider部署、统一 Ops GPG/Git/SSH recovery和灾后目标重定位。
SQL/Notebook/native Project Git原合同不变；旧实际内容目录仅 recovery-only，**未授权删除**。
主文档：[执行计划](../../briefs/openviking-content-backup-parity-execution-plan.md)、
[9/18分层证据](../../evidence/openviking-content-backup-parity-2026-09-18.md)、
[Provider运维](../../../storage/providers/openviking/README.md)、[Ops灾备](../../../ops/recovery/README.md)。

## 2. 本次发布快照验证与待完成项

在隔离 Linux Git 工作树验证精确暂存内容，而非混有并行改动的原工作目录：

| 项目 | 本机结果 / 限定 |
| --- | --- |
| Account HTTP | session、password recovery、first-Owner 全部通过；9/18混合树的匿名401不复现，不能沿旧结论删除/放宽认证 |
| 内容与灾备定向 | pack/recovery/managed/retirement/search联合111 PASS /33.336s；dispatcher23 PASS /0.419s |
| Provider/迁移/业务 | 联合107 PASS /95.952s；最终retirement5 PASS /3.672s（独立批次，不相加） |
| 快速统一验收 | quick5/5 PASS /15.108s，source首尾一致；不是full通过 |
| 声明/架构 | generator6产物/check、deploy plan、startup33、domain19×4、contracts293/150/20/18、role-map通过；干净树architecture19模块/8边/0legacy |
| 前端 | Node20.20.2；Panel构建+27测试通过；Web完整构建及18页handbook通过 |
| UI浏览器复验 | 三例未执行到断言：隔离WSL Chromium缺libnspr4.so；交core补齐浏览器系统依赖后重跑，不称通过 |
| 原版Provider灾备 | 9/18默认/换机2例通过（305/340检查，source/旧目标0连接）；真实GPG/file Git；只用loopback模型，非生产/模型质量证明 |

完整full、系统E2E、实际生产镜像/权限/网络/ACL/模型费用与old/new真实恢复演练均由core完成。
9/18记录的full96/108不是本提交的full结果；旧SQL/registry缺口已经修复并验证，勿重复当未实现。
一条历史研究文档EOF空行告警保留，不涉及运行代码；不把它当安全/业务失败豁免。

## 3. G0：防热加载、准确版本、私有执行记录

先盘点 Git watcher/webhook、cron/systemd、Compose watch、运行进程源码bind mount。
如 pull 会让旧writer加载新代码，先批准隔离触发器或使用不被运行态引用的独立checkout；不能假设pull无副作用。
已有在途修改先停，不reset/clean/autostash覆盖。保留旧源码、旧镜像、私有配置与所有权威数据。

```bash
set -euo pipefail
set +x
umask 077
: "${REPO:?批准且不会热加载的Linux源码绝对路径}"
: "${PY:?具备业务依赖的Python绝对路径，至少3.12}"
cd -- "$REPO"
test -z "$(git status --porcelain)"
git fetch origin master
git switch master
git pull --ff-only origin master
test "$(git rev-parse HEAD)" = "$(git rev-parse origin/master)"
git merge-base --is-ancestor 37ba083531959be94c19cb13f56a550bfcafacad HEAD
git --no-pager diff --stat 37ba083531959be94c19cb13f56a550bfcafacad HEAD
git --no-pager log -1 --format='%H %s' -- docs/handoff/2026-09-20-openviking-content-cutover/001-dev-brief.md
git --no-pager rev-parse HEAD
"$PY" -B ops/generate_runtime.py --check
"$PY" -B ops/recovery/cli.py --help
"$PY" -B -m storage.providers.openviking.operations --help
"$PY" -B ops/deploy/oc.py --help
```

私有日志/备份/sources/审批在源码外0700目录，文件0600。回报只贴脱敏摘要、计数、哈希及失败前后约20行。
不贴.env、Authorization、cookie、API key、密钥前缀、正文或整份配置；禁set-x、全环境dump、未脱敏compose config。

## 4. G1：隔离测试与部署预检（先于生产变更）

安装依赖仅使用获准测试环境；不要更换生产系统Python。主验收解释器记录精确版本，另外核验实际部署镜像的
Python/SQLite WAL、dbconfig与只读sidecar生命周期，3.14本机结果不代替生产3.12全业务。
full所需Python3.12/3.11、PyYAML和AsyncSSH测试依赖预先隔离准备；SSH必须loopback user/net namespace，不能跳过算绿。

```bash
: "${PY312:?兼容正向解释器绝对路径}"
: "${PY311:?拒绝探针解释器绝对路径}"
: "${COMPAT_DEPS:?兼容探针PyYAML目录}"
: "${SSH_TEST_DEPS:?隔离AsyncSSH依赖目录}"
"$PY" -B storage/storage-ops/verify_owned_storage.py --tier full --list
"$PY" -B storage/storage-ops/verify_owned_storage.py --tier full \
--python312 "$PY312" --python311 "$PY311" \
--compat-deps "$COMPAT_DEPS" --ssh-test-deps "$SSH_TEST_DEPS"
"$PY" -B tools/verification/check_domain_layout.py
"$PY" -B tools/architecture/check_oc_app_contracts.py
"$PY" -B tools/architecture/check_oc_app_architecture.py
# 先按Provider测试说明准备已拉取的固定digest镜像；测试不自动pull，不接生产key/模型。
OC_OPENVIKING_LIVE=1 "$PY" -B -m unittest \
storage.providers.openviking.test_operations_live \
storage.providers.openviking.test_recovery_live \
oc_app.tests.check_openviking_live oc_app.tests.check_openviking_live_http
```

full必须记录planned/completed/passed、changed=[]、source_start=source_end、所有退出码和0skip；期间冻结源码。
实际生产Python需完整业务依赖，不要把COMPAT_DEPS注入全部业务套件冒充镜像验收。

前端使用Node>=20.19，按lock安装；补齐Chromium及Linux系统库，再执行：

```bash
(cd cockpit/panel && npm ci && npm test)
(cd cockpit/web-next && npm ci && npm run build && \
npx playwright test --config playwright.ui-contract.config.ts ui-contract/content-search.spec.ts --workers=1)
bash e2e/run.sh check --all --plan
bash e2e/run.sh check --all
```

任何coverage schema/依赖/fixture错误真实记失败，不移除旧suite换绿。release/live E2E只在批准的隔离/生产窗口执行。
本次保留原handbook与Account入口；不要照原混合工作树的故障去删功能。

```bash
: "${DEPLOY_ENV:?源码外获准私有部署env绝对路径}"
"$PY" -B ops/source_manager.py validate-locks
"$PY" -B ops/deploy/oc.py plan --env-file "$DEPLOY_ENV"
"$PY" -B ops/deploy/oc.py readiness --env-file "$DEPLOY_ENV"
"$PY" -B ops/deploy/oc.py preflight --offline --env-file "$DEPLOY_ENV"
"$PY" -B ops/deploy/oc.py preflight --require-sources --env-file "$DEPLOY_ENV"
```

core核实真实磁盘/内存/CPU、Docker/Compose、UID/GID、挂载、全部writer清单。preflight缺sources只按受信source locks准备；
不要直接执行无--only的up/apply：全量replace-before-build可能stop/prune并重开调度，不是迁移步骤。

## 5. G2：冻结全部写者，先证明旧材料可恢复

1. 确认维护窗口、全reader/writer/同步器/后台任务和入站流量清单，记录停写批准与UTC。
停止并排空OC App、automation/Prefect触发器、相关Hermes/cron、直接OV调用者、旧本地编辑器与同步任务。
具体service清单以core实际运行事实审查，不能只停一个容器或只拿文件锁代表全停写。
2. 原SQL/Account/Notebook/storage cutover若尚未完成，先执行
[原存储交接的SQL/owner闸门](../2026-09-11-oc-owned-storage-cutover/001-dev-brief.md)，但**不要运行其中已退役的本地正文迁移CLI**；
七类正文改走本单G4。不能对已有SQL使用fresh初始化，也不能改变migration id/checksum。
3. 审核既有oc-owned、notebook-dr等sources确实覆盖旧SQL、七类旧正文和Notebook；Catalog不是实际覆盖证明。
保留其他provider既有灾备，不把新增OV示例覆盖整个Ops配置。明文材料、可信receipt、sources、代码版本及解密凭据独立保管。

仅在已冻结且旧config审核通过后，对**每个实际已配置owner job**执行下列流程；先选oc-owned再独立选notebook-dr等：

```bash
: "${RECOVERY_CONFIG:?合并保留既有jobs的私有配置绝对路径}"
: "${OLD_JOB:?本轮审核的一个既有owner job，如oc-owned或notebook-dr}"
"$PY" -B ops/recovery/cli.py plan --config "$RECOVERY_CONFIG" --job "$OLD_JOB"
"$PY" -B ops/recovery/cli.py run --config "$RECOVERY_CONFIG" --job "$OLD_JOB" \
--apply --source-stopped --approved-window
# 从成功捕获回执人工核对run，不能猜latest或拿失败run顶替。
: "${OLD_RUN:?对应job成功捕获run id}"
: "${OLD_RESTORE:?源码外不存在的隔离目标，父目录0700}"
"$PY" -B ops/recovery/cli.py verify --config "$RECOVERY_CONFIG" --job "$OLD_JOB" \
--run-id "$OLD_RUN" --verification-level decrypted-owner-verify
"$PY" -B ops/recovery/cli.py restore --config "$RECOVERY_CONFIG" --job "$OLD_JOB" \
--run-id "$OLD_RUN" --target "$OLD_RESTORE" --apply --approved-window
```

必须是真实独立备份目的地取回、解密、空目标restore并验证SQL字段/ref/字节/权限/空目录/trash；同盘file Git不算离机灾备。
如身份版本改变返回compatibility挑战，人工核验后只批准精确摘要，不改来源集合/manifest/key_ref。
不启动恢复副本业务，不恢复旧本地writer；旧材料只作offline staging与恢复依据。任何缺项/恢复失败都阻断G3/G4。

## 6. G3：只准备和启动 Provider，不启动业务写者

- 审批embedding端点/model/key/dimension/费用；VLM可不配但embedding不可冒称零成本。
生成私有[配置](../../../storage/providers/openviking/config.example.json)，替换全部REPLACE标记，literal渲染值，不含$。
- 预建home为Provider非root UID/GID、0700，配置单链接0600；coordination由OC writer同一UID管理。
所有OC消费者与主机CLI必须同endpoint/root/credential且同一物理coordination目录，不允许两个active协调根。
- 宿主loopback不是OC容器的宿主地址；核对实际bridge gateway字面私域IP、防火墙、容器可达性、restricted key及ACL。
禁止照抄172.x示例、Docker DNS别名、公网0.0.0.0；主机CLI与容器endpoint必须完全一致。
- 运维CLI不自动读dotenv。使用批准的secret注入方法向本shell提供OC_OPENVIKING_* / OC_DESK_OWNER等变量，
不把密钥放argv/聊天/源码，不对未经审核.env执行source。

```bash
: "${OC_STORAGE_ROOT:?批准的真实受管根}"
"$PY" -B -m storage.providers.openviking.operations validate-config --storage-root "$OC_STORAGE_ROOT"
# 已获准拉取的固定镜像必须先存在，核对ID/RepoDigests；这不是全容器inspect，不输出环境。
OV_IMAGE=ghcr.io/volcengine/openviking@sha256:b9827753d035f4157b5b318865907fd18f738924ad6398c86feb1182f209825b
docker image inspect --format '{{.Id}} {{json .RepoDigests}}' "$OV_IMAGE"
# 仅此一个服务；保留其他writer停服，不执行全栈up。
"$PY" -B ops/deploy/oc.py apply --confirm-apply --env-file "$DEPLOY_ENV" \
--only openviking:openviking --skip-build
"$PY" -B -m storage.providers.openviking.operations status --storage-root "$OC_STORAGE_ROOT" --online
```

绑定未初始化时本地ready=false、root缺失可以是迁移前预期；/ready=200不代表认证、ACL或内容验收通过。
fixed v0.4.20 digest必须核对。实际restricted account/user创建走上游公开管理流程，不能用admin key长期跑业务。
现有OV已承载部分正文时先做其完整备份和恢复演练；禁止fresh、覆盖已有root或手改binding来“对齐”。

## 7. G4：七来源只读盘点、显式迁移、逐字节核验

来源：desk.files、memory.global、project.memory、memory.task-context、project.notes、project.resources、goal.context。
Notebook/native Project Git/执行工作区不迁；七旧路径保留，normal_read=false。
如source权威已部分迁到OV或目录布局与声明不符，先记录实际authority并停在plan，不擅自从旧副本覆盖新内容。

```bash
"$PY" -B -m storage.providers.openviking.operations plan --storage-root "$OC_STORAGE_ROOT" --hashes
```

审查所有blocked/skipped、计数/bytes/最大文件/空目录与完整源清单。
单正文8MiB上限；symlink/hardlink/special file、隐藏未知条目、非空旧trash/内部payload必须交原owner处置，不能删除或忽略。
旧树需已有稳定owner锁；copy不替旧树偷偷初始化。所有writer仍停服。

```bash
# 有旧内容只选copy；只有全部旧源证明为空、批准全新安装时才能改成fresh。绝不两种依次运行。
"$PY" -B -m storage.providers.openviking.operations migrate --storage-root "$OC_STORAGE_ROOT" --mode copy
"$PY" -B -m storage.providers.openviking.operations verify --storage-root "$OC_STORAGE_ROOT"
"$PY" -B -m storage.providers.openviking.operations status --storage-root "$OC_STORAGE_ROOT" --online
```

copy create-only，同hash显式续传、异hash冲突即停；不删旧源、不dual-write、不回退local。
首次initialize就可能binding active，**不能据此启动业务**：必须全部字节/ref/目录核验、目标无非预期内容、ACL正确。
unknown/PENDING保留并停写，按Provider受控reconcile/恢复合同处理，禁止盲清、重试或创建第二coordination绕过。

## 8. G5：新格式真实离机备份、隔离目标恢复、业务探针

在原私有Ops配置中追加openviking-content；来源/目标/root叶名、配额、源coordination必须为批准定位。
参考[sources](../../../storage/providers/openviking/recovery-sources.example.json)、
[Ops config](../../../storage/providers/openviking/recovery-config.example.json)、
[换机目标](../../../storage/providers/openviking/recovery-destination.example.json)，只复制形状，不用fixture值。
恢复目标必须不同endpoint、远端root不存在，本地目标不存在且父目录0700。

```bash
"$PY" -B ops/recovery/cli.py plan --config "$RECOVERY_CONFIG" --job openviking-content
"$PY" -B ops/recovery/cli.py run --config "$RECOVERY_CONFIG" --job openviking-content \
--apply --source-stopped --approved-window
: "${OV_RUN:?成功发布的可信捕获run id}"
: "${OV_RESTORE:?不存在的隔离本地恢复目标绝对路径}"
"$PY" -B ops/recovery/cli.py verify --config "$RECOVERY_CONFIG" --job openviking-content \
--run-id "$OV_RUN" --verification-level decrypted-owner-verify
"$PY" -B ops/recovery/cli.py restore --config "$RECOVERY_CONFIG" --job openviking-content \
--run-id "$OV_RUN" --target "$OV_RESTORE" --apply --approved-window
```

需要换目标时增加--restore-destination私有JSON，首步必须拒绝并返回required_destination_approval_sha256；
人工审批后原请求加--approve-destination精确摘要，**仍使用原OV_RUN，不使用失败挑战run**。
原sources/manifest/publication/key_ref不可修改，细则见[重定位合同](../../../ops/recovery/README.md#openviking-灾后恢复目标重定位)。

验收必须超出receipt成功：独立目标读取Desk二进制/空目录/trash恢复、Memory原文追加与去重、Task Context refs，
Project notes/resources与Goal正文/CAS/权限/归档/终态；受控并发冲突只有一个成功，不丢写。
检索命中必须由原owner读正文，跨project、hidden、无权用户不得泄漏；真实embedding质量与费用另记。
可隔离源访问完成演练，**不要销毁生产源/key来模仿fixture源丢失**。所有探针仅用获准样本，记录并保留恢复后副本。
owner receipt的production_gate仍blocked、business_probes未运行是真实默认；core另附业务探针结果，不能修改receipt强行绿。
范围仅OC Resource子树，Provider Home/auth/API keys/模型/watch/queue不是全包承诺；密钥与配置仍须独立安全恢复。

## 9. G6：同代应用与Cockpit部署，最后放开后台写者

前五门通过、SQL/owner就绪且仍封住业务写入口后，先启动新版OC App与只读架构面：

targeted apply使用--no-deps，**不会自动启动依赖**。core先审查同版本Compose和实际依赖：
只提供存储/服务的必要基础依赖须健康；已停的依赖按批准清单先恢复，Prefect调度保持暂停、Hermes/cron不先放开写入。
如某必需依赖自身含writer无法隔离，先明确受控恢复方案，不为通过health提前恢复所有后台。

```bash
"$PY" -B ops/deploy/oc.py apply --confirm-apply --env-file "$DEPLOY_ENV" \
--only one-creator:oc-app,one-creator:oc-architecture
```

这一步会启动应用，操作员应先验证访问控制能阻止非演练写入；所有旧应用/automation必须保持停止，不能混代。
确认MCP+REST鉴权、Account session/reset/first-owner回归、Project/Goal/Desk/Memory正文、授权拒绝、native Notebook/Project Git无回归。
Cockpit Panel+Web也需按同一SHA发布，完整手册与Account入口保留。
已提交的release-remote脚本属于北京发布目录，**不要在core直接运行**；同样不要整段运行tools/release-cockpit，
该包装器会改Hand配置并启动automation/cron，破坏当前停写顺序。只在批准后执行其末尾的payload同步和北京发布阶段：

```bash
: "${BEIJING_HOST:?已核验SSH host key的获准发布机别名}"
: "${REMOTE_APP_DIR:?已批准的北京发布目录}"
test "$REMOTE_APP_DIR" = /home/deploy/oc-cockpit
REVISION="$(git rev-parse --short=12 HEAD)"
# 先dry-run核对删除清单；未确认前不能执行下一行正式同步。
SYNC_EXCLUDES=(--exclude='.git/' --exclude='.env' --exclude='.env.local' --exclude='.env.backup-*'
--exclude='docker-compose.override.yml' --exclude='tailscale-state/' --exclude='tailscale-panel-state/'
--exclude='web-next-dist/' --exclude='web-dist/' --exclude='web/' --exclude='node_modules/'
--exclude='dist/' --exclude='storybook-static/' --exclude='test-results/' --exclude='output/'
--exclude='.handbook-source/' --exclude='.release-host/')
rsync -azn --delete "${SYNC_EXCLUDES[@]}" -e 'ssh -o BatchMode=yes -o ConnectTimeout=8' \
"$REPO/cockpit/" "$BEIJING_HOST:$REMOTE_APP_DIR/"
# 此处需人工复核dry-run仅为可再生源码payload，不影响.env、Tailnet身份、真实数据。
rsync -az --delete "${SYNC_EXCLUDES[@]}" -e 'ssh -o BatchMode=yes -o ConnectTimeout=8' \
"$REPO/cockpit/" "$BEIJING_HOST:$REMOTE_APP_DIR/"
rsync -az --delete -e 'ssh -o BatchMode=yes -o ConnectTimeout=8' \
"$REPO/docs/handbook/" "$BEIJING_HOST:$REMOTE_APP_DIR/.handbook-source/"
ssh -o BatchMode=yes -o ConnectTimeout=8 "$BEIJING_HOST" \
"mkdir -p '$REMOTE_APP_DIR/.release-host'"
rsync -az -e 'ssh -o BatchMode=yes -o ConnectTimeout=8' \
"$REPO/deployment/release-host/oc.enjoyapier.cloud.nginx.conf" \
"$BEIJING_HOST:$REMOTE_APP_DIR/.release-host/oc.enjoyapier.cloud.nginx.conf"
ssh -o BatchMode=yes -o ConnectTimeout=8 "$BEIJING_HOST" \
"cd '$REMOTE_APP_DIR' && OC_NEXT_BUILD_REVISION='$REVISION' \
OC_RELEASE_NGINX_SOURCE='$REMOTE_APP_DIR/.release-host/oc.enjoyapier.cloud.nginx.conf' bash release-remote.sh"
```

core先阅读该**已提交版本**脚本与[cockpit部署说明](../../../cockpit/DEPLOY.md)，确认当前部署拓扑/权限/目标。
若实际已迁离上述拓扑则停止，回报真实事实和替代发布方案，不假装core本机已发布公网前端。
浏览器检查Desk路径限定搜索、Memory授权project过滤、Task搜索结果原ref读取、服务不可用明确报错且无local fallback。

批准恢复后台后再执行：

```bash
"$PY" -B ops/deploy/oc.py apply --confirm-apply --env-file "$DEPLOY_ENV" \
--only one-creator:oc-work-automation
```

确认automation与App的endpoint/root/key及共享coordination完全一致；再逐项恢复已登记调度/cron/其他writer。
targeted apply不自动完成所有host-cron/post-apply钩子，按实际停用清单显式恢复并验证，禁盲目全栈up。
全部批准清单恢复后才能跑全量verify；在服务仍有意停服期间，其失败不能作为提前启用writer的理由：

```bash
"$PY" -B ops/deploy/oc.py verify --env-file "$DEPLOY_ENV"
```

健康检查通过后，受控写入、重启读回、再次冻结窗口并做新写后的backup/verify/restore，记录RPO/RTO/容量/模型费用。
没有数据库或正文自动回滚：故障先封流量、停止全部writer、保留partial目标和receipt，按批准方案恢复，不启动旧local writer。

## 10. 成功、失败与回报

只有同时满足下列条件才可在下一条core报告中写done：

- 全部目标机实际源码/image版本已记录，生产配置/权限/私网可达/ACL/费用审查齐全，无旧writer混跑。
- 隔离full、实际镜像、原版provider、UI及E2E按实际范围通过；不能拿分组通过或9/18历史结果代替缺测。
- 七源清单与目标原文/ref/二进制/空目录等价、没有截断/隐式跳过；Notebook/SQL/native边界无损，旧数据仍保留。
- old及new均完成真实独立备份取回、解密、空目标恢复和业务探针；换机审批也有演练证据。
- 已按批准清单恢复写者与调度，观察和新增写入后的恢复测试通过；失败现场/unknown均有明确处置，无盲清或自动重放。

缺权限/模型/密钥/容量/停写窗口：blocked；缺代码/合同：needs-dev；有可执行后续才in-progress。
任何失败立即停止相应后续门，不为赶部署skip、不降低认证、不删源、不覆盖恢复目标或force push。

下一条文件应为本目录的 **002-core-report.md**（尚未创建，由core写）：按[报告模板](../_template/NNN-core-report.md)，
包括实际完整SHA、各门UTC/负责人/批准引用、命令+退出码、最小脱敏错误、源/目标计数与hash、备份run/恢复层级、
业务探针、缺测/阻塞及仍暂停的writer。不要修改本brief；新消息独立提交再普通push master。
