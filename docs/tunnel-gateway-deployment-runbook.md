---
doc: runbook
title: "Cockpit Tailnet 网关部署"
status: superseded
summary: "北京 Gateway 与 Panel 使用各自的 Tailscale sidecar 身份，分别最小访问核心机 OC App MCP 与 Human HTTP 单一门面。"
design_ref: runtime-topology
last_reconciled: "2026-08-27"
---

# Cockpit Tailnet 网关部署

> **状态：已退役（2026-11-08）。** 北京 Gateway 与 Panel 及其部署文件（`cockpit/gateway`、`cockpit/panel`、
> `cockpit/docker-compose.yml`、`cockpit/release-remote.sh`、`tools/release-cockpit.sh`）已删除，本文流程不再可执行，
> 仅作历史记录保留。替代：面向人的访问由私有 Instance 的 OC App `/v1` 提供（经 Edge，见
> `deployment/personal/README.md` 与 [Personal 部署 Runbook](runbooks/contextoctopus-private-deployment.md)）；
> 官方身份服务为 `official/identity`（`127.0.0.1:18787`，由 `deployment/official/official-home.compose.yaml` 部署，
> 官网 Nginx 片段在 `official/site/operations/`）。下列 tailnet ACL 若仍存在，应按第 1 节先导出后撤销
> `tag:public-gw` 与 `tag:cockpit-panel`。

北京部署使用两个独立 tailnet 身份：Gateway 只代理 OC App MCP/Distribution，Panel 只调用 Human HTTP。
二者都指向核心机唯一 `:8932` 门面，但 ACL 权限不同；不得恢复 Brain MCP 双实例或 `:8930` 别名。

## 1. 变更前保护

1. 从 Tailscale 管理面导出当前 ACL 和节点列表，保存到仓外受控位置。
2. 确认核心机带有 OC App 所属 tag，北京机将使用 `tag:public-gw` 与 `tag:cockpit-panel`。
3. 保留北京机带外登录/SSH 回滚通道；不要在没有第二条管理路径时同时改 ACL 与防火墙。
4. `.env` 只在北京机维护，不提交 auth key、token、IP 或登录 secret。

ACL 最小关系应表达：

```text
tag:public-gw      → tag:<oc-app-core>:tcp:8932
tag:cockpit-panel  → tag:<oc-app-core>:tcp:8932
其他到核心控制面  → deny
```

实际 tag owner 与目标地址以组织 ACL 为准。Gateway 和 Panel 分开授权，是为了能分别撤销公网 Agent 转发与
浏览器产品，而不是让整台北京宿主获得核心网访问。

## 2. 北京机配置

在受管部署目录准备 `.env`，至少包含 `TS_AUTHKEY`、`TS_PANEL_AUTHKEY`、Gateway 准入 token、Panel
session/login 配置，以及指向核心机 OC App 的 `OC_APP_BASE_URL`。只写逻辑用途；具体变量闭集以
`cockpit/docker-compose.yml` 的 `${VAR:?…}` 为准。

验证 Compose 展开不会把 secret 注入 Gateway/Panel 业务容器：

```bash
cd /home/deploy/oc-cockpit
docker compose config --services
docker compose config > /tmp/oc-cockpit-compose.review.yaml
```

人工只检查 service、network、mount 和变量名，不把渲染后的 secret 文件提交或粘贴到工单。

## 3. 发布

日常从核心机运行：

```bash
cd ~/workspace/one-creator
bash tools/release-cockpit.sh
```

脚本先跑统一离线闸和 Hand release 编译，刷新核心机 OC App/Runner/Hermes，再以 `rsync --delete` 同步
`cockpit/`，同时排除北京机 `.env`、override、tailnet state 与 web-next-dist，最后调用
`cockpit/release-remote.sh` 重建 Gateway/Panel。

需要只在北京机重放已同步版本时：

```bash
cd /home/deploy/oc-cockpit
bash release-remote.sh
```

## 4. 验收

在北京机本地：

```bash
curl -fsS http://127.0.0.1:8790/health
curl -fsS http://127.0.0.1:8787/api/health
curl -sS -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8790/mcp
```

预期 Gateway health 为 `ok`，Panel 报 `dev:false`/`login_bypass:false`，无 token 的 MCP POST 为 401。
再从公网检查 Cockpit 页面、Gateway health，以及未认证 MCP 仍为 401。核心机同时检查
`http://<core-tailnet-address>:8932/health/live`，不要用旧容器是否存在代替应用健康。

## 5. 回滚

- 发布失败：`release-remote.sh` 失败即停，不修改 `.env` 与 tailnet state；恢复上一个同步目录或镜像后重建。
- Gateway 需要紧急掐断：先撤销 `tag:public-gw` grant 或 auth key；Panel 身份可单独保留。
- Panel 需要掐断：撤销 `tag:cockpit-panel` grant；不扩大 Gateway 权限代偿。
- 核心机 OC App 异常：停止公网转发并修复单一门面，不启动旧 Brain MCP 容器作为旁路。

实现锚点：`cockpit/docker-compose.yml`、`cockpit/gateway/src/server.ts`、
`cockpit/release-remote.sh`、`tools/release-cockpit.sh`。系统边界见
[`docs/design/00-system/topology.md`](design/00-system/topology.md)。
