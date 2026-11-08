---
doc: runbook
title: "oc-cockpit 一句话发布入口"
status: superseded
summary: "把核心机 + 北京机的日常发布压成一个受控命令:核心机 tools/release-cockpit.sh 同步 `one-creator/cockpit/` 到北京机并触发本地发布。"
last_reconciled: "2026-09-12"
---

# oc-cockpit 一句话发布入口

> **状态：已退役（2026-11-08）。** `tools/release-cockpit.sh`、`cockpit/release-remote.sh`、`cockpit/deploy-*.sh`
> 以及被同步的 Panel/Gateway 源码已删除，北京机 `oc-cockpit` 工作区不再是发布目标，本文仅作历史记录保留。
> 替代：产品前端位于 `frontend/`（网页版构建 `frontend/web` 由 Personal Edge 镜像打包），服务端按
> `deployment/personal/README.md` 的 Personal release 发布；官网与官方身份服务按 `deployment/release-host/README.md`
> 发布（`deployment/release-host/official-home.compose.yaml`、`website/operations/`）。

目标:在核心机 Codex 里执行一条命令完成日常发布:

```bash
cd ~/workspace/one-creator && bash tools/release-cockpit.sh
```

这条命令不 push,不改凭证,不接受任意远端路径。它只拉远端 `master`，运行统一离线闸、编译三种
Hand release、刷新核心机 OC App/Runner/Hermes Cockpit，再通过 `rsync` 把 `one-creator/cockpit/`
同步到北京机 `/home/deploy/oc-cockpit`,最后 SSH 触发北京机工作区里的
`release-remote.sh`。

## 结构与边界

| 位置 | 文件 | 权限 | 作用 |
|---|---|---|---|
| 核心机 repo | `tools/release-cockpit.sh` | repo 管理 | 一句话入口，验收 + 编译 Hand release + 重启单一门面 + 同步 `cockpit/` + 触发北京发布 |
| 北京机工作区 | `cockpit/release-remote.sh` | `deploy` 可执行 | 构建 web、发布静态文件、重建 gateway/panel、做本地验收 |
| 北京机静态根 | `/var/www/oc-cockpit-next/current` | release 脚本原子切换 | nginx 实际服务的 immutable Web revision |

## 为什么不再经过 `oc-cockpit` 投递仓

源码真相现在已经在 `one-creator/cockpit/`。继续先发到 `oc-cockpit` 再让北京机
`git pull` 一次，只会多一跳和多一个漂移点。当前发布链路改成:

1. 核心机 `git pull --ff-only`
2. 核心机运行统一闸、刷新 Hand bundle 与 OC App 单一门面
3. 核心机 `rsync --delete` 同步 `cockpit/` 到北京机工作区
4. 北京机本地 `bash release-remote.sh`

同步时会显式保留这些北京机活文件:

- `.env`
- `.env.backup-*`
- `docker-compose.override.yml`
- `tailscale-state/`
- `tailscale-panel-state/`
- `web-next-dist/`

因此改动只替换源码与部署脚本，不碰运行态密钥与 sidecar 状态。
北京机若保留本地 `docker-compose.override.yml`,正式发布会按它解析后的有效拓扑启动，
不会偷偷把当前运行形态改回另一套。

## 核心机使用

核心机执行:

```bash
cd ~/workspace/one-creator
bash tools/release-cockpit.sh
```

环境覆盖项:

```bash
OC_COCKPIT_SSH_HOST=beijing-idea-factory
OC_COCKPIT_REMOTE_APP_DIR=/home/deploy/oc-cockpit
OC_COCKPIT_REMOTE_RELEASE_SCRIPT=release-remote.sh
```

## 北京机前置条件

北京机只需要这几项:

- `/home/deploy/oc-cockpit` 目录存在，属主 `deploy`
- `deploy` 在 `docker` 组
- `/var/www/oc-cockpit-next/releases` 可写
- canonical Nginx 安装器可更新 `oc.enjoyapier.cloud` 站点

不再要求:

- `oc-cockpit` 公网投递仓保持最新
- 北京机 `git pull --ff-only`
- root-owned `oc-cockpit-release` wrapper

## 现状

截至 2026-08-04，日常上线入口已经切到 `one-creator/cockpit/ -> 北京机工作区`。
`oc-cockpit` 仓若仍保留，只作为历史兼容件，不再是发布必经链路。
