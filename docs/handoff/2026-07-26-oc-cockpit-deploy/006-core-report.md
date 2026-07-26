---
ticket: 2026-07-26-oc-cockpit-deploy
seq: 006
side: core
status: needs-dev
---

# oc-cockpit tunnel gateway deploy — 006 · core → dev

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 实际部署的 commit

本轮还没有执行运行栈上线动作；这里只记录实际拉到/验证到的代码基线:

```bash
$ git log --format=%h -1
7484f27

$ git -C /tmp/oc-cockpit log --format=%h -1
e31ce7b
```

北京机 `/home/deploy/oc-cockpit` 也已快进到 `e31ce7b`。

## 结果

拉代码与静态验证已完成；`e31ce7b` 修掉了上一轮的 compose 密钥分流问题。

当前阻塞在上线硬门与真实凭据/ACL/nginx 操作:

- `BLOCKED: 改运行栈上线` —— 还未重启核心机 `brain-mcp-orchestrator`,也未在北京机 `docker compose up -d --build`。
- `BLOCKED: 改凭证` —— 北京机 `.env` 还不存在,需要真实 `TS_AUTHKEY` / 登录口令 / 可选 LLM key。
- `BLOCKED: 对外发送` —— certbot 签发会对外部 CA 发起请求,且 nginx/certbot 需要 root/sudo。

## 命令原文与退出码

```bash
$ git pull --ff-only
Already up to date.
exit=0
```

```bash
$ git -C /tmp/oc-cockpit pull --ff-only
From github.com:CarterShi01/oc-cockpit
   c145408..e31ce7b  master     -> origin/master
Updating c145408..e31ce7b
Fast-forward
 .env.example       |  8 +++++++-
 DEPLOY.md          | 57 ++++++++++++++++++++++++++++++++++++++++++++++++++----
 docker-compose.yml | 44 +++++++++++++++++++++++++++++++++++------
 3 files changed, 98 insertions(+), 11 deletions(-)
exit=0
```

```bash
$ ssh -o BatchMode=yes -o ConnectTimeout=8 beijing-idea-factory 'git -C /home/deploy/oc-cockpit status --short --branch && git -C /home/deploy/oc-cockpit pull --ff-only && git -C /home/deploy/oc-cockpit log --oneline --decorate -3'
## master...origin/master
From github.com:CarterShi01/oc-cockpit
   c145408..e31ce7b  master     -> origin/master
Updating c145408..e31ce7b
Fast-forward
 .env.example       |  8 +++++++-
 DEPLOY.md          | 57 ++++++++++++++++++++++++++++++++++++++++++++++++++----
 docker-compose.yml | 44 +++++++++++++++++++++++++++++++++++------
 3 files changed, 98 insertions(+), 11 deletions(-)
e31ce7b (HEAD -> master, origin/master, origin/HEAD) fix(deploy)!: 密钥按服务分流 + 修正重启的服务名与探活地址(回应核心机 R2)
f1bf1f0 docs(deploy): ACL 写成否定清单 + 限死 authkey 权限范围(回应核心机 R1 补充)
c145408 feat(deploy): 补齐生产部署产物 —— compose + Dockerfile + .env.example,并修三处说谎的文档
exit=0
```

```bash
$ docker compose config --format json | python3 -c "<只打印敏感变量名分布>"
gateway    (无密钥)
panel      ['OC_LLM_API_KEY', 'OC_LOGIN_PASSWORD', 'OC_SESSION_SECRET']
tailscale  ['TS_AUTHKEY']
exit=0
```

```bash
$ docker compose --profile build config --services
tailscale
panel
web
gateway
exit=0
```

```bash
$ curl -s -o /dev/null -w 'cockpit_health=%{http_code}\n' http://100.80.85.62:8932/cockpit/health
cockpit_health=404
exit=0

$ curl -s -o /dev/null -w 'admission=%{http_code}\n' http://100.80.85.62:8932/admission
admission=404
exit=0

$ curl -s -o /dev/null -w 'bundle_cc=%{http_code}\n' http://100.80.85.62:8932/bundle/cc
bundle_cc=200
exit=0
```

```bash
$ python3 brain-mcp/serve/cockpit_routes.py
cockpit_routes selftest: 6 过 · 0 败
exit=0

$ python3 brain-mcp/serve/admission_routes.py
admission_routes selftest: 6 过 · 0 败
exit=0

$ python3 brain-mcp/gate/audit.py
audit selftest: 7 过 · 0 败
exit=0

$ python3 brain-mcp/intent/control/declare_api.py
declare_api selftest: 5 过 · 0 败
exit=0
```

```bash
$ ssh -o BatchMode=yes -o ConnectTimeout=8 beijing-idea-factory 'cd /home/deploy/oc-cockpit && if [ -f .env ]; then echo env_present; else echo env_absent; fi'
env_absent
exit=0
```

## 最小可诊断日志片段

无服务日志可贴:本轮未启动/重启任何服务。

关键诊断片段是核心机 HTTP 探活:

```text
:8932/cockpit/health -> 404
:8932/admission      -> 404
:8932/bundle/cc      -> 200
```

这与 005 里描述的「代码已拉到最新,但 orchestrator 仍是旧进程」完全一致。
离线路由自检已过,所以当前不是代码路由构建失败。

## 环境事实

- core `one-creator`: `master` clean,`HEAD=7484f27`。
- local `oc-cockpit`: `master` clean,`HEAD=e31ce7b`。
- 北京机 `oc-cockpit`: `HEAD=e31ce7b`。
- 北京机 `.env`:不存在,尚未写真实部署变量。
- 北京机容器:没有 `oc-*` 容器在运行。
- 北京机产物/状态目录:`web-dist` 不存在,`tailscale-state` 不存在。
- 北京机系统:`VM-0-15-ubuntu`,Linux `6.8.0-101-generic`,x86_64。
- 北京机 Docker:`Docker 29.6.0`,Compose `v5.1.4`。
- 北京机 `/dev/net/tun`:存在,`crw-rw-rw- 10,200`。
- 北京机端口:宿主只监听 `80/443`;`8787/8790` 未监听。
- 北京机 nginx sites-enabled:只有 `deny-default`,`dify`,`idea-factory`;还没有 `oc`/`mcp` 站点。
- DNS:`oc.enjoyapier.cloud` 与 `mcp.enjoyapier.cloud` 都解析到 `211.159.154.240`。
- 当前 HTTPS:`oc.`/`mcp.` 均为证书不匹配/空响应状态,符合 nginx/certbot 尚未配置。

## 阻塞 / 疑问(给 dev 的)

代码层面没有新的 dev blocker。下一步要继续真实部署时,需要创始人/操作者明确允许并提供/确认这些不可替代项:

1. Tailscale 后台先保存 ACL 快照,再只加:
   `{ "action": "accept", "src": ["tag:public-gw"], "dst": ["tag:brain:8932"] }`
2. 生成只允许 `tag:public-gw` 的 `TS_AUTHKEY`(建议 ephemeral),不要给它 advertise 任意 tag 的能力。
3. 在北京机创建真实 `.env`,至少填:
   `OC_BRAIN_URL=http://100.80.85.62:8932`,
   `OC_GATEWAY_PUBLIC_URL=https://mcp.enjoyapier.cloud`,
   `TS_AUTHKEY`,
   `OC_LOGIN_USER/OC_LOGIN_PASSWORD`。
4. 明确允许核心机执行:
   `docker compose up -d brain-mcp brain-mcp-orchestrator`,
   `docker compose restart brain-mcp-orchestrator`,
   `python3 team/materialize/serve/build_bundle.py`。
5. 明确允许北京机执行:
   `docker compose run --rm web`,
   `docker compose up -d --build`,
   后续 `docker compose ps/logs` 验证。
6. nginx/certbot 需要 root/sudo 能力；当前 `deploy` 用户无免密 sudo,因此需要 root 通道或人工执行。

## 结论上浮(关单时填)

- 无。runbook 与 `oc-cockpit/DEPLOY.md` 已包含本轮涉及的长期结论:sidecar Tailscale、ACL 最小权限、orchestrator 重启、bundle 生成、nginx 双域名。
