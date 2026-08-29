---
doc: runbook
title: "远程访问:enjoyapier.cloud 子域名的暴露程序(按穿透分级门控)"
status: current
summary: "哪些面允许暴露、按 ADR 0082 穿透分级怎么暴露"
last_reconciled: "2026-07-31"
---

# 远程访问:enjoyapier.cloud 子域名的暴露程序

> ⚠️ **nginx conf 真身在宿主 `/etc/nginx/sites-available/`**(含真实域名,不入 repo);`ops/host/nginx/` 是模板位(现为空)。下文 `cp ops/host/nginx/*.conf` 的前提是你已把宿主 conf 拷回模板位或首次手写。

> 🔒 **先读判据,再执行本文任何一步:** 每个面按 [ADR-0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md)
> 的**穿透分级**判档(公网自治 / 私域可控 / 私域不可控),通道随档位定,现状表见
> [`docs/design/70-operations/operations.md`](design/70-operations/operations.md)。
> **私域不可控面(写入即时无中介地成为 agent 指令)恒不开公网**;私域可控面上公网须满足
> ADR-0082 §5 的五条硬条件。只设一个应用密码就反代出去,在本仓已是**明令禁止**的姿势。

## hermes-webui → ❌ 不再走公网(2026-07-31 更正)

**旧程序已作废:**本文 2026-07-03 版教的是「改 nginx 指向 `127.0.0.1:8787` + 设
`HERMES_WEBUI_PASSWORD` 就把 webui 开到 `enjoyapier.cloud`」。它早于北京暴露机(2026-07-26)
与 [ADR-0072](adr/0072-cross-domain-tunnel-replaces-bus-as-primary-path.md),**照此执行会在核心机开出公网口**。

**当前事实与规矩:**

- 核心机(`infra/core/machines.yaml` 的 `core-host`,`trust_zone: core`)**公网入站收敛到零**;
  公网面统一由北京暴露机(`beijing-public-host`)承担。
- `hermes-webui` 绑 `127.0.0.1:8787`,**只经 tailnet 访问** —— 保持现状。
- 它是**私域不可控面**的宿主:容器内进程内跑完整 agent,chat 对话框的输入**即时、无中介**地成为
  大脑指令;同机持 hermes-home 全量(kanban.db / memories / CC 登录态)并对工作区有写权。
  → 按 ADR-0082 **整机按最高档处置**。
- 看板面(私域可控面)的降摩擦走的是**切能力**而非反代:见 [ADR-0083](adr/0083-board-capability-projection-into-cockpit.md)
  —— Cockpit 原生承接看板读模型与四动作写闭集,**不反代 webui**。
- 其余降摩擦顺序恒为:**①把终端拉进 tailnet → ②Cockpit 代理写入 → ③才考虑身份代理(IAP)上公网**,
  且 ③ 必须逐条满足 ADR-0082 §5 的五条硬条件。
- `HERMES_WEBUI_PASSWORD` **仍然必须设**(根 `./.env`):它是 tailnet 之内的第二道锁,不是暴露许可证。

`hermes-studio` 同档同规矩(且它是对大脑的完全控制台,更不得裸暴露);compose 里以
`profiles: ["studio"]` 门控,默认 `docker compose up -d` 不起。

---

## notebook 编辑器(SilverBullet)→ `notebook.enjoyapier.cloud`

> 🔒 **ADR-0082 判档:私域不可控面**——笔记正文**无中介**地被大脑/手直接读取(= 向 agent 注入指令),
> 且 Space Lua = 代码执行。下文的「应用密码 + IP 白名单/mTLS」是**补偿控制**。要落回可控面需先满足前置
> (关 Lua 执行或只读暴露 + 保持 `approvals.mode: manual`)。复核事项见 [`docs/TODO.md`](TODO.md)。
> **不要把它当作可照抄的暴露范式。**

**子域名,不是路径**。`enjoyapier.cloud/notebook` 走不通——SilverBullet 不支持子路径部署
(静态资源不带前缀 → 404,已知限制)。所以单开子域名 `notebook.enjoyapier.cloud` 反代到 `127.0.0.1:3000`。
站点文件:`ops/host/nginx/notebook.enjoyapier.cloud.conf`。

> ⚠️ 暴露的是**纯 md 知识库(大脑/手直接读的文件)+ 能跑 Space Lua 的应用**。篡改 notebook =
> 给大脑/手喂指令(**prompt injection**);Lua = 代码执行。**必须**:① 应用密码 `SB_USER`
> ② 网关闸(IP 白名单 **或** mTLS)二选一 ③ 保持 `hermes-home/config.yaml` 的 `approvals.mode: manual`。
> **只设密码、裸暴露 = 不要。**

**一键(推荐)**:先备好 ①DNS A 记录 ②`.env` 的 `SB_USER`(强口令),然后在 VPS 上:
```bash
sudo ./oc_app/modules/notebook/operations/notebook-public-up.sh                 # 仅密码模式(最简,同 webui 的暴露姿势)
sudo ./oc_app/modules/notebook/operations/notebook-public-up.sh <IP> [更多...]  # 想再叠加 IP 白名单才传 IP
# 封装:certbot 扩证书 + 生成网关 include + 装站点 + nginx reload + 自测。幂等可重跑。
```
基线是 `SB_USER` 应用密码(+ TLS + 限速);IP 白名单是可选叠加。想要 **mTLS**(最强,换网不受影响)
则不用脚本,走下面手动步骤 + 「网关闸二选一」的 B 段。手动分解:

```bash
# 1) DNS:加 A 记录 notebook.enjoyapier.cloud → 本机公网 IP(或 *.enjoyapier.cloud 泛解析)

# 2) 证书:把现有 enjoyapier.cloud 证书扩到子域名(同一 lineage,nginx 路径不变)
sudo certbot --expand -d enjoyapier.cloud -d notebook.enjoyapier.cloud

# 3) 设 SilverBullet 登录密码(强口令!)
#    编辑 ./.env,填 SB_USER=你的用户:强口令
export UID=$(id -u) GID=$(id -g)
docker compose up -d silverbullet      # 让 SB_USER 生效

# 4) 启用站点 —— ⚠️ 启用前先在 conf 里取消 A(IP 白名单)或 B(mTLS)之一并填好
sudo cp ops/host/nginx/notebook.enjoyapier.cloud.conf /etc/nginx/sites-available/oc-notebook
sudo ln -sf /etc/nginx/sites-available/oc-notebook /etc/nginx/sites-enabled/oc-notebook
sudo nginx -t && sudo systemctl reload nginx

# 5) 验证
curl -I https://notebook.enjoyapier.cloud     # 应 401(要求 SB_USER 登录)
```

### 网关闸二选一(在 `notebook.enjoyapier.cloud.conf` 里取消注释)

- **A) IP 白名单**(最简,有固定出口 IP 就用):填 `allow <你的IP>; deny all;`。
- **B) mTLS 客户端证书**(最强,移动办公首选):没你设备证书的连 TLS 握手都进不来。一次性建 CA + 给设备签证书:
  ```bash
  sudo mkdir -p /etc/nginx/certs && cd /etc/nginx/certs
  # 自签 CA(只签你自己的设备)
  openssl req -x509 -newkey rsa:4096 -nodes -days 3650 -subj "/CN=oc-notebook-CA" \
    -keyout oc-notebook-client-ca.key -out oc-notebook-client-ca.crt
  # 给一台设备签客户端证书(p12 导进手机/浏览器)
  openssl req -newkey rsa:4096 -nodes -subj "/CN=my-laptop" -keyout client.key -out client.csr
  openssl x509 -req -in client.csr -CA oc-notebook-client-ca.crt -CAkey oc-notebook-client-ca.key \
    -CAcreateserial -days 825 -out client.crt
  openssl pkcs12 -export -inkey client.key -in client.crt -certfile oc-notebook-client-ca.crt -out my-laptop.p12
  ```
  把 `my-laptop.p12` 导进你的设备,在 conf 里启用 B 段(`ssl_client_certificate …client-ca.crt; ssl_verify_client on;`)。

停用本站点:`sudo rm -f /etc/nginx/sites-enabled/oc-notebook && sudo nginx -t && sudo systemctl reload nginx`。

---

## Hermes Studio(可视化看板 / crew 工作流编排)→ `studio.enjoyapier.cloud`

> 🔒 **ADR-0082 判档:私域不可控面,且是三者中最高危的**(它是对大脑的完全控制台)。
> 默认结论 = **tailnet-only,不暴露**。只设 `HERMES_STUDIO_PASSWORD` 不构成许可。

**和 webui 并存**:Studio 与现 webui **都只是 Hermes Agent 网关(`hermes-agent:8642`)的 HTTP API 客户端**,
各跑各的端口、各走各的子域名,互不冲突。Studio 当成 hermes-net 里的一个容器,**内网直连 `hermes-agent:8642`,
不新增 agent 对外暴露**(和现 webui 完全同模式);它给的是**记忆力导向图 + crew 任务流 DAG 编排器**
(注意:它那张图是**记忆 wiki-link**,不是 profile↔skill↔tool 能力图)。

> ⚠️⚠️⚠️ **爆炸半径比 notebook 更大**:Studio 是**对大脑的完全控制台**(聊天/跑工具/改 config/skills/cron)。
> 攻破 Studio = 完全控制大脑+手。**绝不能只靠密码**:① 应用密码 `HERMES_PASSWORD`(强口令)
> ② 网关闸**强烈建议直接上 mTLS**(见 notebook 段 B),至少 IP 白名单 ③ 保持 `approvals.mode: manual` 兜底。

### 落地事实(已读 Studio 源码 `vendor/hermes-studio` @ `c4382cf` 核实)
- **无现成镜像**:从源码 build。⚠️ Studio 自带 Dockerfile 用 `npm i -g pnpm`(最新 v10)不再读
  `package.json#pnpm.onlyBuiltDependencies` → `better-sqlite3` 等原生模块构建被跳过 → 失败。**compose 用
  `dockerfile_inline` 覆盖**:钉 `pnpm@9`(配 lockfileVersion 9.0)+ node:22-slim(glibc 有预编译)+
  生产多阶段(`node server-entry.js`,内部 **3000**)。vendor 按 commit 钉在 README。
- **不用 Redis**:`REDIS_URL` 不设 = 文件存储,显式优雅(`gateway-capabilities` 注释:不设则完全不连)。会话用卷 `studio-sessions:/app/.runtime` 持久化。
- **agent 鉴权变量 = `HERMES_API_TOKEN`**(`gateway-capabilities.ts:72` → `Authorization: Bearer`):设成你的 `API_SERVER_KEY`,Studio 即可调你 key 保护的 `/v1`。设置里也有 "API Server Key for non-loopback Hermes instances" 一项印证。
- **UI 登录密码 = `HERMES_PASSWORD`**(`auth-middleware.ts`;SECURITY.md:v3.0.0 起所有 API 路由强制鉴权,CORS 限 localhost)。

### compose 服务(已并入 `docker-compose.yml`,`profiles: ["studio"]` 门控)
服务块已写进 `docker-compose.yml`(含 `studio-sessions` 卷),用 **profile 隔离**:
**默认 `docker compose up -d` 不起 Studio**,只有显式 `--profile studio` 才 build+起。
前提:已按 README 钉子 `git clone` Studio 到 `vendor/hermes-studio`。

### 暴露步骤(在 VPS 上,手动分解;站点文件:`ops/host/nginx/studio.enjoyapier.cloud.conf`)
```bash
# 1) DNS:加 A 记录 studio.enjoyapier.cloud → 本机公网 IP(或 *.enjoyapier.cloud 泛解析)

# 2) 证书:扩到子域名(同一 lineage)
sudo certbot --expand -d enjoyapier.cloud -d notebook.enjoyapier.cloud -d studio.enjoyapier.cloud

# 3) 设 Studio 密码 + 起容器
#    编辑 ./.env,填 HERMES_STUDIO_PASSWORD=强口令
docker compose --profile studio up -d   # build+起 Studio;先确认 127.0.0.1:3001 本机能打开

# 4) 启用站点 —— ⚠️ 启用前先在 conf 里启用 A(IP 白名单)或 B(mTLS,Studio 推荐)之一
sudo cp ops/host/nginx/studio.enjoyapier.cloud.conf /etc/nginx/sites-available/oc-studio
sudo ln -sf /etc/nginx/sites-available/oc-studio /etc/nginx/sites-enabled/oc-studio
sudo nginx -t && sudo systemctl reload nginx

# 5) 验证:从白名单 IP / 带客户端证书的设备
curl -I https://studio.enjoyapier.cloud     # 应被 HERMES_PASSWORD 拦或重定向到登录
```

网关闸(IP 白名单 / mTLS)做法同 notebook 段「网关闸二选一」,把 `oc-notebook` 换成 `oc-studio`、
CA 名换成 `oc-studio-*` 即可。停用:`sudo rm -f /etc/nginx/sites-enabled/oc-studio && sudo nginx -t && sudo systemctl reload nginx`。
