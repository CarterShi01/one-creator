---
doc: runbook
title: "手:Lark / 飞书 —— 独立 MCP 服务(用户身份 + 持久化)"
status: current
summary: "Lark / 飞书 —— 独立 MCP 服务(用户身份 + 持久化)"
last_reconciled: "2026-07-03"
---

# 手:Lark / 飞书 —— 独立 MCP 服务(用户身份 + 持久化)

飞书能力经官方 [larksuite/lark-openapi-mcp](https://github.com/larksuite/lark-openapi-mcp) 接入。
**架构 = 独立服务容器(和 playwright 同构)**,不是 agent 容器里的 stdio 子进程——这样才能在
headless 容器里把**用户身份(user_access_token)**的令牌持久化 + 自动刷新。

## 为什么是服务,不是 stdio(演进)

最初按 tenant/机器人身份用 stdio 子进程跑通了 IM+文档(见 git 历史)。但**个人日历只认
user_access_token**,而用户令牌要持久化就得让 lark-mcp 的 keytar 存储工作——容器没 libsecret
会退回内存存储,且 `login` 与 server 是两个进程、内存存储传不过去。

业界 + 官方的解法收敛到一处:**lark-mcp 官方 Dockerfile 自带 gnome-keyring**(headless 下让 keytar
可用 → 令牌加密落盘 + refresh_token 自动刷新)。所以改成:vendor 官方 Dockerfile → 独立服务容器
→ `--mode streamable` 暴露 HTTP → 大脑连 URL → 令牌存在 named volume,重启免登录。

## 组成

- **镜像**:`substrate/tool_access/providers/lark/Dockerfile`(逐字 vendor 官方,钉 `@0.5.1`;含 libsecret+gnome-keyring+dbus
  + 启动 entrypoint 拉起 keyring 并自动解锁 login collection)。
- **服务**:`ops/compose/stack.yml` 的 `lark-mcp`(`oc-lark-mcp`)，根 `docker-compose.yml` 只是薄入口。
  `mcp -m streamable --host 0.0.0.0 -p 3000 -a $ID -s $SECRET --oauth --token-mode auto -t preset.default,preset.calendar.default`。
  **不发布宿主端口**(3000 被 silverbullet 占;大脑走内网 `lark-mcp:3000` 不需要)。
- **凭证**:`LARK_APP_ID/SECRET` 在**根 `.env`**(compose 注入;服务化后不再放 hermes-home/.env)。gitignored。
- **令牌持久化**:named volume `lark-data` → `/home/node/.local/share`(含 `lark-mcp/storage.json` + `keyrings/`)。**含密钥,刻意不进 hermes-home 备份。**
- **大脑接线**:`hermes-home/config.yaml` 的 `mcp_servers.lark.url: http://lark-mcp:3000/mcp`(streamable endpoint = `/mcp`)。

## 飞书应用前置(用户身份)

- 日历等要的 scope 在权限管理的**「用户身份权限」**列开通(tenant 拿不到"我的"日历)。
- 想要 refresh_token 自动刷新:OAuth 授权时带上 **`offline_access`** scope。
- 加完 scope **创建版本并发布**。重定向 URL 里需有 `http://localhost:3000/callback`。

## 上线步骤

```bash
cd ~/workspace/one-creator
# 0) 确认根 .env 有 LARK_APP_ID / LARK_APP_SECRET(轮换过的)
# 1) build 镜像 + 起服务
./ops/deploy/up.sh --image one-creator/lark-mcp:1
sudo docker compose logs --tail=30 lark-mcp        # 看 keyring 起没起、有没有报错
```

### 首次 OAuth 登录(只此一次;之后 refresh_token 在卷里自动刷新)

lark-mcp 用 **loopback 回调**(非 device flow),headless 要把回调送达容器。用一次性 `run`(同镜像
同卷同 entrypoint → keyring 可用 → 令牌落盘到 lark-data):

```bash
# 临时把容器 3000 映射到宿主(选个不冲突的宿主口,如 3300),跑 login
sudo docker compose run --rm -p 127.0.0.1:3300:3000 lark-mcp \
  login -a "$LARK_APP_ID" -s "$LARK_APP_SECRET" --host 0.0.0.0 -p 3000 --scope offline_access
# 终端会回显一个授权 URL。
```

把回调送达的两种方式(任选一,因为 VPS 无浏览器):
- **A·SSH 隧道**:本地 `ssh -L 3000:localhost:3300 <vps>`,在**本机浏览器**打开授权 URL,授权后浏览器
  跳到 `localhost:3000/callback?...` → 经隧道 → 宿主 3300 → 容器 3000,登录完成。
- **B·手动接力 code**:本机浏览器打开授权 URL、授权,地址栏跳到 `localhost:3000/callback?code=...&state=...`
  (页面打不开没关系),**复制整串**;在 VPS 上 `curl 'http://127.0.0.1:3300/callback?code=...&state=...'`
  把 code 送给正在等待的 login server。

登录成功 → 令牌写入 `lark-data` 卷。然后正常起服务即可(它会读到持久令牌):

```bash
./ops/deploy/up.sh --image one-creator/lark-mcp:1 --skip-build --force-recreate
# 让大脑重连 MCP:
# 在会话里 /reload-mcp
```

## 验证

```bash
# 服务健康(streamable endpoint;裸 GET 多半 400/406=活着)
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8931/mcp   # 对照 playwright
# lark 在内网,无宿主口 → 从 agent 容器内探:
sudo docker compose exec hermes-agent sh -lc 'curl -s -o /dev/null -w "%{http_code}\n" http://lark-mcp:3000/mcp'
```
大脑侧:`/tools` 应见 lark 工具;会话里 `用 lark 看我的主日历`(这次是用户身份,应能读到)。

## 已知边界 / 旗子

- **首次仍要一次浏览器授权**(loopback,非 device flow)。之后自动刷新,重启免登录。
- **令牌在 named volume**:`docker volume rm` 或重置会丢 → 需重登。含密钥,不进备份(刻意)。
- **token-mode auto**:按 API 自动选 user/tenant。IM/文档之前 tenant 已验通;日历走 user。
- **数据出库隐私线**:飞书是 comms 工具,合理;但别把私人 notebook 内容外发飞书。
