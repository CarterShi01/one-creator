# Core host clean rebuild

本文定义核心机未来执行“放弃历史容器状态，从 `origin/master` 恢复功能”的边界。它是人工受控 runbook，
不包含也不自动执行 `docker rm`、prune、containerd 删除或宿主重启。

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

### 1. 选择恢复方式

- 空间充足：先构建新镜像再切换，保留短期回退能力；
- 空间不足且接受停机：保存非 Git 输入后，进入明确维护窗口，人工清理旧运行态，再从 master 构建。

第二种方式不会在仓库中提供“一键清空 Docker”按钮。清理目标必须在现场重新解析和确认，避免把同机
其他项目或数据卷误删。

### 2. 重建与验证

清理完成、readiness 达到 bootstrap 门槛后，唯一写入口是：

```bash
./ops/deploy/up.sh
```

入口会获取 source lock、生成 runtime、构建/拉取镜像、Compose up、等待健康状态、执行功能探针和
post-apply reconciler，并在 `ops/.state/deployment-receipt.json` 留下本机回执。所有核心探针通过才算恢复。

### 3. 可选能力

核心健康后再按需启用 feature，例如：

```bash
./ops/deploy/up.sh --features n8n,content-ingress
```

测试容器、历史手工 bridge、Shadowbox 和未选择的 feature 不属于核心恢复成功判据。

## 容量口径

`core.yaml` 当前要求首次构建至少 30 GiB 可用空间，建议 50 GiB；已有部署回执的日常更新至少 8 GiB。
首次构建门槛用于容纳镜像下载、解压层和 BuildKit 中间层，不代表稳定运行后永久占用双份空间。
