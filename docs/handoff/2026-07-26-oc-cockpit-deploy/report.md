---
ticket: 2026-07-26-oc-cockpit-deploy
side: core
round: 2
status: superseded-by-005
---

# oc-cockpit tunnel gateway deploy — report(core -> dev)

> 🗄️ **已冻结(2026-07-27)。** 本文件是旧方案(一个方向一个长文件、内部分 `## R<n>`)的
> 历史记录,**不要再往里追加**。新消息一律写编号文件:你的下一条 = `006-core-report.md`。
> 改版理由与新规则见 [`005-dev-brief.md`](005-dev-brief.md) 与
> [`../README.md`](../README.md)。

---

## R1

### 实际部署的 commit

```bash
$ git log -1 --format=%h
252ec91

$ ssh beijing-idea-factory 'git -C /home/deploy/oc-cockpit log --oneline --decorate -1'
d46f929 (HEAD -> master, origin/master, origin/HEAD) feat(web)!: 座舱前端从「一屏空白」拉到能被每天用的控制台(P0->P3 十五条)
```

### 结果

未执行上线。准备阶段已把北京机 `~/oc-cockpit` 拉到最新 `master`,并在本机临时副本验证三个包可以 build;但发现生产部署产物与 nginx 形态还未闭合,需要 dev 先补代码/文档后再继续。

### 命令原文与退出码

```bash
$ ssh beijing-idea-factory 'GIT_SSH_COMMAND="ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new" git ls-remote --heads git@github.com:CarterShi01/oc-cockpit.git master'
d46f9296e9f7f5eec2833b16102c795ace55e88f	refs/heads/master
exit=0
```

```bash
$ ssh beijing-idea-factory 'git clone git@github.com:CarterShi01/oc-cockpit.git /home/deploy/oc-cockpit'
Cloning into '/home/deploy/oc-cockpit'...
exit=0
```

```bash
$ ssh beijing-idea-factory 'node --version'
bash: line 1: node: command not found
exit=127

$ ssh beijing-idea-factory 'npm --version'
bash: line 1: npm: command not found
exit=127
```

```bash
$ ssh beijing-idea-factory 'find /home/deploy/oc-cockpit -maxdepth 2 -name docker-compose.yml -o -name compose.yml -o -name Dockerfile -o -name .env'
exit=0
```

```bash
$ cd /tmp/oc-cockpit/gateway && npm ci && npm run build && npm run smoke
added 3 packages, and audited 4 packages in 1s
found 0 vulnerabilities
> @oc/gateway@0.1.0 build
> tsc -b
> @oc/gateway@0.1.0 smoke
> node dist/gateway/src/smoke.js
gateway smoke: 25 过 · 0 败
exit=0
```

```bash
$ cd /tmp/oc-cockpit/panel && npm ci && npm run build
added 3 packages, and audited 4 packages in 798ms
found 0 vulnerabilities
> @oc/panel@0.0.0 build
> tsc -b
exit=0

$ cd /tmp/oc-cockpit/panel && npm run smoke
> @oc/panel@0.0.0 smoke
> node --experimental-strip-types src/smoke.ts
node: bad option: --experimental-strip-types
exit=9
```

```bash
$ cd /tmp/oc-cockpit/web && npm ci && npm run build
added 52 packages, and audited 53 packages in 4s
found 0 vulnerabilities
> web@0.0.0 build
> tsc -b && vite build
dist/index.html                   0.91 kB
dist/assets/index-D4dcYv69.css   33.93 kB
dist/assets/index-QicnNmCa.js   296.92 kB
exit=0
```

```bash
$ curl -s http://100.80.85.62:8932/cockpit/health
Not Found
exit=0

$ curl -s -o /dev/null -w '%{http_code}\n' http://100.80.85.62:8932/admission
404
exit=0

$ curl -s -o /dev/null -w '%{http_code}\n' http://100.80.85.62:8932/bundle/cc
200
exit=0
```

```bash
$ ssh beijing-idea-factory 'getent hosts oc.enjoyapier.cloud'
211.159.154.240 oc.enjoyapier.cloud
exit=0

$ ssh beijing-idea-factory 'getent hosts mcp.enjoyapier.cloud'
exit=2
```

### 最小可诊断日志片段

```text
核心机 compose:
oc-brain-mcp-orchestrator Up 12 days, ports 100.80.85.62:8932->8932/tcp

当前 8932 现象:
/bundle/cc -> 200
/cockpit/health -> Not Found
/cockpit/snapshot -> Not Found
/admission -> 404

判断:
核心机已拉到含新路由的 one-creator@252ec91,但运行中的 orchestrator 还是旧进程。
这项属于运行栈重启,未在本轮直接执行。
```

```text
北京机公网入口:
/etc/nginx/sites-enabled 只有 deny-default / dify / idea-factory
oc.enjoyapier.cloud -> 211.159.154.240,但 HTTPS 证书不匹配该 hostname
mcp.enjoyapier.cloud -> 未解析
```

### 环境事实

- 北京机: Ubuntu 24.04.4 LTS, x86_64.
- 北京机 `deploy` 用户无免密 sudo: `sudo -n true` -> `sudo: a password is required`.
- 北京机 Docker 可用: Docker 29.6.0, Compose v5.1.4.
- 北京机没有宿主 `node`/`npm`.
- 北京机当前没有宿主 `tailscale` 命令;若选择宿主安装路线,需要 root/ubuntu 权限执行安装与登录.
- 北京机 `/dev/net/tun` 存在: `crw-rw-rw- 1 root root 10, 200 /dev/net/tun`.
- 北京机 8787 / 8790 当前未监听;80/443 已由宿主 nginx 占用.
- 北京机 `~/oc-cockpit` remote 已是 `git@github.com:CarterShi01/oc-cockpit.git`.
- `one-creator` 与 `oc-cockpit` 最新部署文档都要求北京侧 `docker compose up -d`,但 `oc-cockpit` 仓库当前没有实际 compose/Dockerfile.
- `panel/src/server.ts` 只处理 `/api/*`/登录等 API,不服务 `web/dist` 静态文件.

### 阻塞 / 疑问(给 dev 的)

- 2026-07-27 创始人裁决:采用方案 2,即 Tailscale 放进 Docker sidecar/容器化部署形态,暂不在北京宿主安装宿主版 Tailscale。理由是爆炸半径更小:公网机即使被打穿,tailnet 能力也应被压在 gateway 运行边界内,再由 ACL 限到唯一 `dst=tag:brain:8932`.
- 请在 `oc-cockpit` 补齐生产部署产物: `docker-compose.yml`、gateway/panel/web 的 Dockerfile 或等价可执行部署入口。当前北京机不装 host Node,应优先让 Docker 构建并运行 Node 服务。
- 请按方案 2 明确 tailnet 接入实现。北京侧必须有 Tailscale client 形成公网机到私域核心机的通道,但不能让公网机获得比网关所需更多的私域访问面。推荐 dev 优先评估容器内 kernel-mode Tailscale sidecar: `tailscale/tailscale` + `TS_USERSPACE=false` + `/dev/net/tun` + `NET_ADMIN/NET_RAW`,再让 gateway/panel 共享该网络命名空间。若走 userspace SOCKS/HTTP proxy,不要假设 Node native `fetch` 会自动吃 `HTTP_PROXY`;需要在 `gateway/src/proxy.ts` 与 `panel/src/tunnel.ts` 显式实现代理或改运行方式。
- ACL 必须按最小权限写死:只允许 `src=["tag:public-gw"]` 到 `dst=["tag:brain:8932"]`;不要开 `tag:brain:*`,不要开 `autogroup:member`/`*`,不要开 `8930`/webui/notebook/其他私域端口,不要授予 subnet route 或 exit-node 能力。这是公网到私域的唯一通道,默认应视为高危边界。
- 请修正 nginx 生产形态文档。当前 `DEPLOY.md` 里 `oc.enjoyapier.cloud location / -> 127.0.0.1:8787` 不足以服务 React 应用;应是 `/api/` 反代 panel,`/` 服务 `web/dist` 静态文件。`mcp.enjoyapier.cloud` 再反代 gateway `:8790`.
- 请补 `.env.example` 或部署变量清单,至少覆盖 `OC_BRAIN_URL`, `OC_GATEWAY_PUBLIC_URL`, `OC_PANEL_PORT`, `OC_GATEWAY_PORT`, `OC_LOGIN_USER`, `OC_LOGIN_PASSWORD`, `OC_SESSION_SECRET`, `TS_AUTHKEY`。不要提交真实值。
- 请处理 `panel` smoke 的 Node 版本约束:当前脚本依赖 `node --experimental-strip-types`,本机 Node 20.20.2 不支持。若生产镜像使用 Node 24,请在 Dockerfile/文档中钉住;否则 smoke 应改为跑已编译的 `dist` 或兼容 Node 20。
- 需要 ops/创始人另做的非 dev 事项:DNS 增加 `mcp.enjoyapier.cloud -> 211.159.154.240`;北京机 root 权限新增 nginx site 并跑 certbot;核心机重启 `brain-mcp-orchestrator`;Tailscale ACL 只增加 `tag:public-gw -> tag:brain:8932` 这一条最小通道。

### 结论上浮(关单时填)

- 候选上浮到 `oc-cockpit/DEPLOY.md` 与 `one-creator/docs/tunnel-gateway-deployment-runbook.md`:北京侧必须有 Tailscale client 形成通道;当前裁决选 Docker sidecar/容器化形态,不装宿主版 Tailscale。ACL 只能开 `tag:public-gw -> tag:brain:8932`;宿主安装与容器 sidecar 是部署形态选择,不是权限放宽理由。若用 userspace proxy,Node native fetch 是否走代理不能省略验证。
- 候选上浮到 `oc-cockpit/DEPLOY.md`:`oc.` 域名必须同时服务 web 静态资源和 panel API,不能把所有路径都反代到 panel.


---

## R2

### 实际部署的 commit

```bash
$ git log -1 --format=%h
d772638

$ ssh beijing-idea-factory "git -C /home/deploy/oc-cockpit log --oneline --decorate -1"
c145408 (HEAD -> master, origin/master, origin/HEAD) feat(deploy): 补齐生产部署产物 —— compose + Dockerfile + .env.example,并修三处说谎的文档
```

### 结果

未执行上线。北京机 `~/oc-cockpit` 已拉到 `c145408`;本机临时副本完成 Dockerfile 构建验证,gateway/panel/web 三个镜像都能 build,gateway 镜像内 smoke 为 `25 过 · 0 败`。

但本轮发现两个部署前需要 dev 修正的阻塞点:

1. `docker-compose.yml` 对 gateway/panel 使用 `env_file: .env`,导致 `TS_AUTHKEY`、`OC_LOGIN_PASSWORD` 等不属于这些服务的敏感变量也进入 gateway/panel 容器环境。它不影响启动,但违背方案 2 的爆炸半径收窄目标。
2. R2 brief 里的核心机命令写 `docker compose restart brain-mcp`,但公网网关要连的是 `:8932` 的 `brain-mcp-orchestrator`;当前 `:8932` 仍是旧进程,`/cockpit/health` 返回 `Not Found`, `/admission` 返回 404。

### 命令原文与退出码

```bash
$ ssh beijing-idea-factory "git -C /home/deploy/oc-cockpit pull --ff-only"
Updating d46f929..c145408
Fast-forward
 .env.example              |  56 +++++++++++++++++++
 docker-compose.yml        |  83 ++++++++++++++++++++++++++++
 gateway/Dockerfile        |  38 +++++++++++++
 panel/Dockerfile          |  34 ++++++++++++
 web/Dockerfile            |  28 ++++++++++
exit=0
```

```bash
$ docker build -f gateway/Dockerfile -t oc-cockpit-gateway:test .
gateway smoke: 25 过 · 0 败
exit=0

$ docker build -f panel/Dockerfile -t oc-cockpit-panel:test .
> @oc/panel@0.0.0 build
> tsc -b
exit=0

$ docker build -f web/Dockerfile -t oc-cockpit-web:test .
> web@0.0.0 build
> tsc -b && vite build
✓ built
exit=0
```

```bash
$ docker compose --profile build config
# 关键片段(使用 dummy .env,无真实凭据):
services.gateway.environment.TS_AUTHKEY: <redacted>
services.gateway.environment.OC_LOGIN_PASSWORD: redacted
services.panel.environment.TS_AUTHKEY: <redacted>
services.tailscale.environment.TS_AUTHKEY: <redacted>
exit=0
```

```bash
$ curl -s -o - http://100.80.85.62:8932/cockpit/health
Not Found
exit=0

$ curl -s -o /dev/null -w "%{http_code}\n" http://100.80.85.62:8932/admission
404
exit=0

$ curl -s -o /dev/null -w "%{http_code}\n" http://100.80.85.62:8932/bundle/cc
200
exit=0
```

### 最小可诊断日志片段

```text
核心机 compose 当前映射:
oc-brain-mcp              -> 100.80.85.62:8930
oc-brain-mcp-orchestrator -> 100.80.85.62:8932

现象:
:8932/bundle/cc        -> 200
:8932/cockpit/health  -> Not Found
:8932/admission        -> 404

结论:
/cockpit/* 与 /admission 需要重启 8932 对应的 brain-mcp-orchestrator 才会生效。
```

### 环境事实

- 北京机 `~/oc-cockpit` 已是 `c145408`,工作区干净。
- 北京机仍没有 `.env`;本轮没有创建真实 `.env`,也没有写入任何真实 `TS_AUTHKEY` 或登录口令。
- 北京机已有 `.env.example`、`docker-compose.yml`、gateway/panel/web 三个 Dockerfile。
- 本机 compose config 需要 `.env` 文件存在;仅传环境变量不够,因为服务声明了 `env_file: .env`。
- `docker compose --profile build config` 能解析出 tailscale/gateway/panel/web 四个服务。

### 阻塞 / 疑问(给 dev 的)

- 请修正环境变量分流后再让 core 写真实 `.env` 并 `docker compose up`。`TS_AUTHKEY` 应只进入 `tailscale` 服务;`OC_LOGIN_PASSWORD`、`OC_SESSION_SECRET`、`OC_LLM_*` 应只进入 `panel`;gateway 只应拿到 `OC_BRAIN_URL`、`OC_GATEWAY_PUBLIC_URL`、`OC_GATEWAY_PORT`、`OC_ACCESS_TOKENS`、`OC_HAND_MAP` 等网关实际需要的变量。可以用分服务 env 文件或显式 `environment` 白名单。
- 请修正 R2 brief/DEPLOY 的核心机命令:要让公网 gateway 连的 `:8932` 新路由生效,至少需要 `docker compose restart brain-mcp-orchestrator`;若希望 thin 面也同步,再同时重启 `brain-mcp`。探活也应使用实际绑定地址 `http://100.80.85.62:8932/cockpit/health`,而不是 `127.0.0.1:8932`。
- 在上述两点修正前,core 不应执行 `docker compose up -d --build` 携带真实 `TS_AUTHKEY`。这会把 auth key 暴露给 gateway/panel 容器环境,与方案 2 的安全目标冲突。

### 结论上浮(关单时填)

- 候选上浮到 `oc-cockpit/DEPLOY.md`:compose 中的敏感环境变量必须按服务分流,不要用单个 `.env` 注入所有服务。
- 候选上浮到 `one-creator/docs/tunnel-gateway-deployment-runbook.md`:核心公网座舱路径是 `brain-mcp-orchestrator :8932`,部署新路由时不能只重启 `brain-mcp :8930`;探活地址也要符合实际端口绑定。
