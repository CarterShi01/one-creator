# Omnigent × Pi × HY3 实机运维手册

> 截至 2026-08-30 的当前拓扑。命令默认从核心机执行，不输出或复制任何 API key、cookie、账户 token。
> 真实 canary 收据见
> [`../evidence/omnigent-pi-hy3-real-chain-2026-08-30.json`](../evidence/omnigent-pi-hy3-real-chain-2026-08-30.json)。

## 1. 拓扑与控制入口

```text
核心机
  Omnigent Server 127.0.0.1:6767
  HY3 inference gateway 127.0.0.1:8317
  ├─ reverse SSH → beijing-idea-factory: 127.0.0.1:16767 / 18317
  └─ reverse SSH → l3-host:               127.0.0.1:16767 / 18317

北京
  studio.enjoyapier.cloud:443 (TLS/HTTP2/WS + /assets/ cache) → 127.0.0.1:16767
  Omnigent Host → Pi → openai-gateway → brain-model (Tencent HY3)

新加坡 L3
  Omnigent Host → Pi → openai-gateway → brain-model (Tencent HY3)
```

SSH 控制别名来自核心机现有 SSH 配置：

```bash
ssh beijing-idea-factory
ssh l3-host
```

不要把 Server 改成监听 `0.0.0.0`，也不要把 HY3 key 写入 Agent bundle、Git、命令行参数或
Session prompt。

## 2. 一次性总览

```bash
systemctl --user is-active omnigent-beijing-reverse-tunnel.service
systemctl --user is-active omnigent-singapore-reverse-tunnel.service
docker inspect --format '{{.State.Health.Status}} {{.Config.Image}}' oc-omnigent-server

ssh l3-host 'systemctl --user is-active omnigent-host.service'
ssh l3-host '~/.local/bin/omnigent host status --json'

ssh beijing-idea-factory \
  'systemctl --user is-active omnigent-host.service; ~/.local/bin/omnigent host status --json'

curl -fsS https://studio.enjoyapier.cloud/health
curl -fsSI https://studio.enjoyapier.cloud/ | grep -i content-security-policy
```

期望结果依次为：两条 tunnel `active`、Server `healthy`、新加坡和北京 Host 都
`active/online`、公网 health 返回 `ok`。北京的 443 只是 TLS/WS 入口和不可变静态资源缓存；
Account、Session、API、SSE 和 WS 均不缓存，权威 Server 仍在核心机。

## 3. 日常重启与恢复顺序

先恢复核心 Server，再恢复隧道，最后恢复远端 Host 和北京 ingress：

```bash
docker restart oc-omnigent-server
systemctl --user restart omnigent-beijing-reverse-tunnel.service
systemctl --user restart omnigent-singapore-reverse-tunnel.service
ssh l3-host 'systemctl --user restart omnigent-host.service'
ssh beijing-idea-factory 'systemctl --user restart omnigent-host.service'
# 在北京宿主机以 root 执行：nginx -t && systemctl reload nginx
```

每一步执行后都跑上一节总览。不要用 `docker compose down -v`，Omnigent 数据库和 artifact volume 不属于
可随意删除的缓存。

查看最近日志：

```bash
journalctl --user -u omnigent-beijing-reverse-tunnel.service -n 100 --no-pager
journalctl --user -u omnigent-singapore-reverse-tunnel.service -n 100 --no-pager
docker logs --tail 100 oc-omnigent-server
ssh l3-host 'journalctl --user -u omnigent-host.service -n 100 --no-pager'
ssh beijing-idea-factory 'journalctl --user -u omnigent-host.service -n 100 --no-pager'
```

日志若要进入 evidence storage，必须先脱敏；不要把原始日志直接提交 Git。

## 4. Registered Pi Hand 更新

最新架构不再从 WorkItem/ExecutionGrant 动态物化 AgentSpec。稳定 Hand 由 Omnigent registered
Agent 直接表示，源 bundle 位于
`hands/providers/omnigent/operations/agents/pi-hy3/`，只引用 Host 私有配置中的逻辑 provider
`openai-gateway`。

更新时在 Omnigent Workbench 的 Agents 界面导入该目录生成的 bundle，创建新 registered
Agent 版本；先在北京和新加坡各跑一次真实 Session，再把 Kanboard Task 的 `hand_ref` 切到新 Agent
ID。不覆盖旧 Agent，不在 Task 中存 bundle、token 或绝对 workspace。

bundle 中 `allow_network: true` 是本拓扑的必要能力，因为 Pi 必须从 bwrap 沙箱访问 Host
loopback inference gateway；它不放宽沙箱的文件读写边界。

## 5. 北京 Host 的宿主机授权与恢复

北京 Host 已于 2026-08-30 完成授权并通过真实 Pi/HY3 Session。重建时由宿主机管理员执行：

```bash
sudo apt-get update
sudo apt-get install -y bubblewrap apparmor-utils
sudo install -m 0644 /path/to/oc-omnigent-bwrap /etc/apparmor.d/oc-omnigent-bwrap
sudo apparmor_parser -r /etc/apparmor.d/oc-omnigent-bwrap
/usr/bin/bwrap --ro-bind / / --proc /proc --dev /dev /bin/true
```

配置文件来源是 `hands/providers/omnigent/operations/apparmor.d/oc-omnigent-bwrap`。测试通过后，才允许在北京执行：

```bash
~/.local/bin/omnigent host enable --server http://127.0.0.1:16767 --non-interactive
~/.local/bin/omnigent host status --json
```

Host 的 PATH 必须实际解析到受策略附着的 `/usr/bin/bwrap`，不能被 `~/.local/bin/bwrap` 覆盖：

```bash
command -v bwrap
readlink -f "$(command -v bwrap)"
/usr/bin/bwrap --unshare-user --uid 0 --gid 0 --ro-bind / / --proc /proc --dev /dev /bin/true
```

任何 root-equivalent 宿主机变更都必须有本次任务级明确授权并保留回滚路径；普通应用部署不得自行扩大该授权。

## 6. Cockpit Runtime 发布条件

北京 edge 配置源为：

- `hands/providers/omnigent/operations/omnigent-edge.compose.yml`
- `hands/providers/omnigent/operations/omnigent-edge.nginx.conf`
- `hands/providers/omnigent/operations/omnigent-studio-acme.bootstrap.conf`
- `hands/providers/omnigent/operations/omnigent-studio.nginx.conf`

当前已于 2026-08-30 启用 `studio.enjoyapier.cloud:443`：DNS 指向北京公网机，Let's Encrypt
证书有效期至 2026-11-28，certbot timer 已启用。每次发布或续期后从公网逐项验证：

1. HTTPS 页面返回 200，证书 hostname/chain 正确；
2. WebSocket upgrade 和长连接不被缓冲或提前关闭；
3. 响应的 `frame-ancestors` 只允许 `https://oc.enjoyapier.cloud`；
4. Omnigent 登录 cookie 为 Secure，顶层登录后 iframe 不循环；
5. owner/non-owner 的 Session ACL 负测通过。

上述项目已在本次 canary 通过：HTTPS/HTTP2、WebSocket snapshot、Secure `__Host-`
cookie、双向 CSP、owner/non-owner Session ACL 和 390px 真实 Chromium 均有运行收据。北京
Cockpit 已按下列值发布：

```dotenv
OC_OMNIGENT_WORKBENCH_URL=https://studio.enjoyapier.cloud
```

入口不可达时应回滚为空；不要改成 Cockpit `/api` 代理 Runtime 数据面。`/assets/`
的边缘缓存可清空重建，但不得扩大到 `/auth`、`/api`、`/v1`、Session、SSE 或 WS。

certbot 使用 webroot authenticator，已安装
`omnigent-certbot-deploy-hook.sh` 到
`/etc/letsencrypt/renewal-hooks/deploy/oc-omnigent-reload-nginx`，以便续期后校验配置并 reload nginx。

## 7. 当前已知运维债务

- 双 Host：真实 Pi/HY3 Session、服务重启和 Server restart 后自动重连已通过；`HOST-01` 的断网、
  repair 和撤销全矩阵仍待执行。
- 公网 Runtime：功能链已通过；首次匿名 390px Chromium 加载约 23 秒，110/113 个资源
  命中边缘缓存，仍需作为 Omnigent 前端冷启动性能债务跟踪。
- Server secrets：数据库口令和 cookie secret 已进入核心机 mode 600 `.env`，初始管理员口令不再
  注入重建后容器；后续可迁入外部 secret manager。
- 全量生产 Gate：真实 automatic Kanboard Task 链、双 Host 生命周期、双浏览器账户、备份恢复和
  性能预算仍未通过。

这些债务不否定 `PI-HY3-01` 的真实 Session 成功，但在完成前必须保持 automatic Task
production cutover fail-closed。
