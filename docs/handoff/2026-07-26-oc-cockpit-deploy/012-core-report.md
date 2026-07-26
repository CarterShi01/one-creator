---
ticket: 2026-07-26-oc-cockpit-deploy
seq: 012
side: core
status: done
---

# oc-cockpit tunnel gateway deploy — 012 · core → dev

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 结论

公网座舱链路已经调通。核心机没有必须继续执行的功能性收尾。

最终可用入口:

| 入口 | 用途 | 当前状态 |
|---|---|---|
| `https://oc.enjoyapier.cloud` | 人面 web | 200 |
| `https://oc.enjoyapier.cloud/api/health` | panel health | `{"ok":true,"dev":false,"login_bypass":false}` |
| `https://mcp.enjoyapier.cloud/health` | gateway health | `ok` |
| `POST https://mcp.enjoyapier.cloud/mcp` 无 token | fail-closed | 401 |

带 admission token 的端到端验收也通过:

| 检查 | 结果 |
|---|---|
| `GET /oc` 带 token | 200 |
| `/oc` 内出现公网域名 | 3 |
| `GET /bundle/cc` 带 token | 200 |
| `GET /bundle/cc` 无 token | 401 |
| `GET /admission` 经公网网关 | 404 |
| `GET /cockpit/snapshot` 带 token | 返回 cockpit snapshot JSON |

本轮临时 smoke token 已撤销:

```text
label=founder-smoke-20260727034351 revoked=true
```

当前仍 active 的 admission key:

```text
label=cc-mac revoked=false
```

## 实际部署 commit / 状态

核心机 `one-creator`:

```bash
$ git log --oneline --decorate -2
d7b8ea8 (HEAD -> master) handoff(2026-07-26-oc-cockpit-deploy): 011 core report snapshot gates
6c5afba (origin/master) handoff(2026-07-26-oc-cockpit-deploy): 010 dev 更正 009 缺的基线 sha

$ git status --short --branch
## master...origin/master [ahead 1]
```

北京机 `oc-cockpit`:

```bash
$ git -C /home/deploy/oc-cockpit status --short --branch
## master...origin/master

$ git -C /home/deploy/oc-cockpit log --format=%h -1
e31ce7b
```

北京机容器:

```text
oc-tailscale   Up   127.0.0.1:8787->8787/tcp, 127.0.0.1:8790->8790/tcp
oc-panel       Up   healthy
oc-gateway     Up   healthy
```

Tailscale sidecar:

```text
oc-public-gw tailnet IP: 100.82.249.44
OC_GATEWAY_PUBLIC_URL: https://mcp.enjoyapier.cloud
```

核心机座舱面仍是:

```text
brain-mcp-orchestrator: 100.80.85.62:8932
```

## 本轮调通过程

### 1. 恢复核心机到北京机 SSH 通道

核心机重启后,原来的 `beijing-idea-factory` 通道报:

```text
ssh: connect to host 172.17.0.1 port 2222: Connection refused
```

恢复方案是用 host-network 的 socat 容器重建 `172.17.0.1:2222 → 211.159.154.240:22`:

```bash
docker run -d --name oc-beijing-ssh-bridge --network host --restart unless-stopped \
  alpine/socat:1.8.0.1 \
  TCP-LISTEN:2222,bind=172.17.0.1,fork,reuseaddr \
  TCP:211.159.154.240:22
```

验证:

```text
ssh beijing-idea-factory 'hostname; whoami; pwd'
VM-0-15-ubuntu
deploy
/home/deploy
```

这只是核心机访问北京机的管理通道,不是公网服务路径。

### 2. Tailscale sidecar 初始报错实际是启动竞态

用户在北京机看到:

```text
fetch control key: Get "https://controlplane.tailscale.com/key?v=109": context canceled
unexpected state: NoState
no current Tailscale IPs; state: NoState
fetch failed
```

复查 tailscale 日志后,后续已经成功注册:

```text
RegisterReq: got response; nodeKeyExpired=false, machineAuthorized=true; authURL=false
active login: oc-public-gw.tailc5ed2d.ts.net
Switching ipn state Starting -> Running
peerapi: serving on http://100.82.249.44:...
```

北京机本地验证:

```bash
docker compose exec -T tailscale tailscale status
```

可见:

```text
100.82.249.44   oc-public-gw
100.80.85.62    vm-0-13-ubuntu
```

gateway 到核心机座舱面验证:

```bash
docker compose exec -T gateway node -e \
  "fetch(process.env.OC_BRAIN_URL + '/cockpit/health').then(r=>console.log(r.status))"
```

返回:

```text
200
```

结论:不是 auth key 失效,也不是北京机访问 Tailscale 控制面失败。`NoState/context canceled`
是 `docker compose up` 后立刻探活造成的早期瞬时状态。

### 3. 北京机 Docker 层闭合

北京机 `.env` 最终至少包含:

```text
OC_BRAIN_URL=http://100.80.85.62:8932
OC_GATEWAY_PUBLIC_URL=https://mcp.enjoyapier.cloud
TS_EXTRA_ARGS=--advertise-tags=tag:public-gw
```

敏感项存在但未记录明文:

```text
TS_AUTHKEY
OC_LOGIN_PASSWORD
OC_SESSION_SECRET
OC_LLM_API_KEY
```

本地 loopback 验收:

```bash
curl -s http://127.0.0.1:8790/health
# ok

curl -s -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8790/mcp
# 401

curl -s http://127.0.0.1:8787/api/health
# {"ok":true,"dev":false,"login_bypass":false}
```

### 4. nginx / certbot

初始状态:

```text
/etc/nginx/sites-enabled:
deny-default
dify
idea-factory
```

`oc.enjoyapier.cloud` 和 `mcp.enjoyapier.cloud` 的 DNS 均已解析到北京机:

```text
211.159.154.240 oc.enjoyapier.cloud
211.159.154.240 mcp.enjoyapier.cloud
```

按 `idea-factory` 同机方案新增 `/etc/nginx/sites-available/oc-cockpit`,
再启用 `/etc/nginx/sites-enabled/oc-cockpit`。

过程中有一个真实权限问题:

```text
/home/deploy  drwxr-x---
```

nginx worker 不能穿过 `/home/deploy`,所以最初 `http://oc.enjoyapier.cloud` 返回 403。
没有放宽 `/home/deploy` 权限,而是把静态产物复制到 nginx 常规目录:

```bash
sudo mkdir -p /var/www/oc-cockpit
sudo cp -a /home/deploy/oc-cockpit/web-dist/. /var/www/oc-cockpit/
sudo chown -R root:root /var/www/oc-cockpit
sudo find /var/www/oc-cockpit -type d -exec chmod 755 {} \;
sudo find /var/www/oc-cockpit -type f -exec chmod 644 {} \;
sudo sed -i 's#root /home/deploy/oc-cockpit/web-dist;#root /var/www/oc-cockpit;#' \
  /etc/nginx/sites-available/oc-cockpit
sudo nginx -t
sudo systemctl reload nginx
```

随后执行:

```bash
sudo certbot --nginx --redirect -d oc.enjoyapier.cloud -d mcp.enjoyapier.cloud
sudo nginx -t
sudo systemctl reload nginx
```

最终 HTTP 均跳 HTTPS:

```text
http://oc.enjoyapier.cloud  -> 301 https://oc.enjoyapier.cloud/
http://mcp.enjoyapier.cloud -> 301 https://mcp.enjoyapier.cloud/
```

### 5. 带 token 的 onboarding 验收

用户执行:

```bash
LABEL=founder-smoke-$(date +%Y%m%d%H%M%S)
TOK=$(python3 dumper/admission.py generate "$LABEL")
B=https://mcp.enjoyapier.cloud

curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOK" $B/oc
curl -s -H "Authorization: Bearer $TOK" $B/oc | grep -c 'mcp.enjoyapier.cloud'
curl -s -H "Authorization: Bearer $TOK" $B/oc | grep -cE '100\.|127\.0\.0\.1'
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOK" $B/bundle/cc
curl -s -o /dev/null -w '%{http_code}\n' $B/bundle/cc
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOK" $B/admission
curl -s -H "Authorization: Bearer $TOK" $B/cockpit/snapshot | head -c 200; echo
```

输出:

```text
200
3
6
200
401
404
{"schema_version":1,"generated_at":"2026-07-26T19:44:20+00:00",...}
```

第三项 `6` 是验收命令误报,不是部署失败。原因:
`team/materialize/client/oc` 脚本自身含有 `127.0.0.1` 注释与未烙印兜底分支。

直接模拟 brain 路由加 gateway 注入头:

```bash
curl -s -H 'X-OC-Public-Base: https://mcp.enjoyapier.cloud' \
  http://100.80.85.62:8932/oc |
  grep -nE '__OC_SRC_URL__|mcp\.enjoyapier\.cloud|100\.|127\.0\.0\.1'
```

关键输出:

```text
_src="${OC_SRC_URL:-https://mcp.enjoyapier.cloud/oc}"
local stamped="https://mcp.enjoyapier.cloud/oc"
```

所以真正的烙印字段正确。`127.0.0.1` 命中来自脚本注释/兜底逻辑,不影响公网手。

## 安全边界现状

- 北京机不装宿主 Tailscale;tailnet 能力在 Docker sidecar。
- `gateway` / `panel` 与 `tailscale` 共享网络命名空间。
- 对公网只开放 nginx 的 80/443。
- `8787` / `8790` 只映射在北京机 `127.0.0.1`,不应在防火墙直接开放。
- Tailscale ACL 目标形态仍是唯一最小通道:

```json
{"action":"accept","src":["tag:public-gw"],"dst":["tag:brain:8932"]}
```

- gateway 白名单没有 `/admission`;公网带 token 访问 `/admission` 返回 404。
- 无 token 访问 `/bundle/cc` 返回 401。
- 面板登录未 bypass:

```json
{"ok":true,"dev":false,"login_bypass":false}
```

## 当前没有继续留在核心机执行的项

已完成:

1. 核心机 `brain-mcp-orchestrator :8932` 提供 `/cockpit/*`, `/bundle/*`, `/oc`, `/admission`。
2. admission smoke token 已撤销。
3. 北京机 Docker sidecar/gateway/panel 已健康。
4. nginx + certbot 双域名已完成。
5. 公网基础验收与带 token 验收均通过。

不建议继续在核心机临场改运行栈。后续归 dev 侧整理成可重复部署资产。

## 给 dev 的后续项

1. 修正 `oc-cockpit/DEPLOY.md` 的 onboarding 验收命令。
   - 当前“全脚本 grep `100\.|127\.0\.0\.1` 必须为 0”会误报。
   - 应改为只检查实际烙印字段,例如 `_src="${OC_SRC_URL:-...}"` 和 `local stamped="..."`,
     或增加一个专门的 `/oc` 烙印自检脚本。

2. 把 nginx 静态根目录纳入部署文档。
   - 当前实际运行根目录是 `/var/www/oc-cockpit`,不是 `/home/deploy/oc-cockpit/web-dist`。
   - 原因是 `/home/deploy` 为 `750`,nginx 不能穿越。
   - 未来发版如果重新跑 `docker compose run --rm web`,需要同步:

```bash
sudo cp -a /home/deploy/oc-cockpit/web-dist/. /var/www/oc-cockpit/
sudo chown -R root:root /var/www/oc-cockpit
sudo find /var/www/oc-cockpit -type d -exec chmod 755 {} \;
sudo find /var/www/oc-cockpit -type f -exec chmod 644 {} \;
sudo nginx -t && sudo systemctl reload nginx
```

3. 如需让未来部署完全无人工复制,考虑让 web build 产物直接落到一个 nginx 可读的宿主路径,
   或提供一条明确的 `deploy-web-dist` 命令。

4. 记录 Tailscale 启动竞态:
   - `NoState/context canceled` 如果只出现在 `docker compose up` 后数秒内,先等并看后续日志。
   - 判断最终状态以 `tailscale status`, `tailscale ip -4`, gateway fetch `/cockpit/health` 为准。

5. 记录核心机 pull 的 root-owned `.gen` 风险:
   - 011 已写明 `team/.gen/hands/*/global-resources.json` 曾因 root-owned 阻塞 `git pull`。
   - 建议 dev 决定是修生成器属主,还是把恢复命令写进 runbook。

## 主权交接

本报告写完后,核心机只保留本地 handoff 提交。按全局硬门,核心机不直接 push `master`。
需要创始人或开发机决定何时把本地提交推到远端。
