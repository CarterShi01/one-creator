# Core host clean rebuild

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
3. Hermes/Claude/Codex 等需要延续身份时，Provider Home 有备份；若允许重新登录，可以不保留旧登录态；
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

容器停止后，入口只移除 Compose 中带 `build` 的镜像、本仓 Hermes 基础镜像、未启用的 Happy Server
镜像以及 dangling image；Happy 的 named volume 仍会保留。入口不会
执行 `docker system prune -a` 或 volume prune，也不会清理其他项目。若释放后仍未达到构建门槛，流程会
停止并保持维护状态，不以删除身份目录、secret 或业务数据来换空间。构建和后续镜像拉取都以并行度 1
执行；本地镜像按去重后的 build 定义逐个调用 Compose，避免 Bake 忽略全局并行参数后同时展开多组
包管理器和镜像中间层。
低容量策略还会在切换前及成功后执行 host-wide BuildKit cache prune；这会降低下一次增量构建速度，但不
删除运行镜像、容器、volume、bind mount、secret 或登录态。

### 2. 重建与验证

readiness 达到切换前门槛后，唯一写入口是：

```bash
./ops/deploy/up.sh
```

入口会获取 source lock、生成 runtime、构建/拉取镜像、Compose up、等待健康状态、执行功能探针和
post-apply reconciler，并在 `ops/.state/deployment-receipt.json` 留下本机回执。所有核心探针通过才算恢复。

### 3. 可选能力

核心健康后再按需启用 feature，例如：

```bash
./ops/deploy/up.sh --features n8n,information-connectors
# Happy Server 默认不启动；需要时单独加入
./ops/deploy/up.sh --features happy-relay
```

测试容器、历史手工 bridge、Shadowbox 和未选择的 feature 不属于核心恢复成功判据。

## 容量口径

`core.yaml` 要求切换前至少 4 GiB 可用空间；停止旧运行态、释放可再生成镜像后，构建前至少 8 GiB，
建议 12 GiB。该门槛用于容纳镜像下载、解压层和 BuildKit 中间层，不再为新旧两代镜像并存预留 30 GiB。
首次在真实宿主完成演练后，应以记录到的最低剩余空间校准数值，而不是无依据地继续放大余量。
