# DEPLOY — 部署就两句话

> ADR-0072 落地形态:跨域主路 = **tailnet 隧道直连**(不是 bus 邮筒)。
> 完整步骤 / ACL / 排障 / 回滚见私域仓 `one-creator` 的
> `docs/tunnel-gateway-deployment-runbook.md`(Part A 核心机 · Part B 北京机)。
> **本文是那份 runbook 的"贴了就能跑"版**。

> **本文档从"## 第一句"往下讲的是首次部署(一次性:ACL / authkey / `.env` / certbot / nginx)。**
> 已经上线之后的每次发版走下面这一节,不要重走首次部署。

## 🔁 日常发版(上线后每次都走这个)

**正式入口已经改了**:从核心机执行

```bash
cd ~/workspace/one-creator && bash tools/release-cockpit.sh
```

这条会先刷新核心机,再把 `one-creator/cockpit/` 同步到北京机
`/home/deploy/oc-cockpit`,最后在北京机本地构建和验收。**北京机不再 `git pull oc-cockpit`。**

手工排障时再问一句:**这次改了什么?** 改哪层就跑哪层,不用全跑。

| 改了什么 | 在哪台机 | 跑什么 |
|---|---|---|
| `web/`(前端) | 北京机 | `bash deploy-web.sh` |
| `panel/` `gateway/` `shared/` `contract/`(后端) | 北京机 | `docker compose up -d --build` |
| `panel/resources/semantic/`(系统说明书运输副本/页面语义) | 北京机 | `docker compose up -d --build panel`(Panel 启动重验 core hash) |
| 前后端都改了 | 北京机 | `bash release-remote.sh` |
| `docker-compose.yml` / `.env.example` | 北京机 | `bash release-remote.sh`,**并对照新 `.env.example` 补 `.env`** |
| one-creator 的 `brain-mcp/` 路由、`dumper/` | 核心机 | `git pull && docker compose up -d brain-mcp brain-mcp-orchestrator brain-mcp-cockpit-bot` |
| one-creator 的 `brain-mcp/projection/semantic/cards/` | 开发机→北京机 | 开发机先构建 core export，同步为 `panel/resources/semantic/core.v1.json`，两仓分别提交；运行时不从核心机拉静态语义 |
| one-creator 的 `team/`(手的装备) | 核心机 | 上面那条 + `python3 team/materialize/serve/build_bundle.py && ls -la team/.gen/bundles/` |
| one-creator 的 compose 挂载 | 核心机 | `python3 brain-mcp/tests/selftest_mounts.py` 必须 `0 败`,再 `docker compose up -d ...` |

> ⚠️ **两台机都要动时,先核心机、后北京机。** 网关每次请求都向大脑要 `GET /admission` 拿准入清单;
> 大脑那边没起来,网关首次拉不到清单又无缓存 → fail-closed → **拿着正确 token 也一律 401**。
> 401 字面意思是"你 token 不对",排查会走向重发 token —— 方向全错。顺序是硬的。

**发完必验**(30 秒,别省):

```bash
# 北京机本地
curl -s http://127.0.0.1:8790/health                                      # → ok
curl -s http://127.0.0.1:8787/api/health                                  # → {"ok":true,"dev":false,...}
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8790/mcp  # → 401

# 公网(前端真的换新了吗)
curl -s https://oc.enjoyapier.cloud/ | grep -o 'assets/[^"]*\.js' | head -3
```

> **`dev:false` 每次都要看。** 它若变成 `true`,表示准入退回了开发模式 = 任何人都能读写你的大脑。
> 同时必须看到 **`semantic.ok:true`**；否则只读页面仍可用，但 BotRun 会拒绝在缺失语义目录时假装完整回答。
> `deploy-web.sh` 末尾会比对 `index.html` 的 sha 自证发布生效 —— 那行没打出 `✓ 已发布` 就是没发出去。

**只改文档 / handoff / ADR → 什么都不用跑。**

---

## ⚠️ 首次部署 · 动手前先做一件事

**存一份当前 Tailscale ACL 快照。** 现在 brain-mcp 是靠 tailnet IP 直连的,
ACL 从默认全通改成显式白名单**可能切断现有的手**。存下来 = 出问题能一键贴回去。

---

## 第一句 · 核心机(私域大脑机)

```bash
cd ~/one-creator && git pull && \
  docker compose up -d brain-mcp brain-mcp-orchestrator brain-mcp-cockpit-bot && \
  python3 team/materialize/serve/build_bundle.py && \
  ls -la team/.gen/bundles/ && \
  python3 brain-mcp/serve/cockpit_routes.py && \
  python3 brain-mcp/serve/admission_routes.py && \
  python3 brain-mcp/gate/audit.py && \
  python3 brain-mcp/intent/control/declare_api.py && \
  sudo tailscale up --advertise-tags=tag:brain && tailscale ip -4
```

跑完你会拿到一个 `100.x.x.x` —— **记下它**,第二句要用。

> ⚠️ **Gateway 连 `:8932` Founder 座舱面；Panel 只连 `:8933` cockpit-bot 面。**
> 三个服务同代码同镜像、只换 role/端口:`:8930` 打工面、`:8932` Founder 全面、`:8933` Bot 高层面。
> 漏起 `brain-mcp-cockpit-bot` 会让页面可读但 BotRun 全部失败；不能把 Panel 临时改回 `:8932` 绕过。
> 实测过的现象(2026-07-27 核心机 R2):代码已拉到最新,但 `:8932/cockpit/health`
> 还是 `Not Found`、`/admission` 还是 404,因为跑的是旧进程。

> ⚠️ **`build_bundle.py` 这一步不能省,而且要亲眼看 `ls` 的输出。**
> `team/.gen/bundles/` 在 `.gitignore` 里(第 50 行)—— **产物不入库,`git pull` 拉不来**。
> 不生成的话 `/bundle/<hand>` 一直是 404,接入页第 2 步的 `oc join` 直接死在拉装备。
>
> 更坑的是 `install-team.sh` 里这一步是 `|| echo "⚠️ …(非致命)"` —— **失败只打一行警告**,
> 于是"看起来一切正常",直到第一个人 `oc join` 才炋。所以这里显式跑一次并 `ls` 确认。
> 应该看到 `cc.tar.gz` / `codex.tar.gz` 以及各自的 `.manifest.json`。

### 核心机探活—— 用**实际绑定地址**,不是 127.0.0.1

```bash
TS=$(tailscale ip -4)
curl -s http://$TS:8932/cockpit/health          # → ok
curl -s http://$TS:8932/admission               # → {"keys":[...]}
curl -s -o /dev/null -w '%{http_code}\n' http://$TS:8932/bundle/cc   # → 200
curl -s http://$TS:8933/cockpit/health          # → ok
curl -s -X POST http://$TS:8933/mcp -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'   # → 9 个 cockpit-bot 依赖工具
```

> compose 里 `:8932/:8933` 都只绑定 `${OC_TS_IP}`，不监听 127.0.0.1；用 tailnet IP 探活。

### Tailscale ACL —— 公网到私域的**唯一**通道,按最小权限写死

去 Tailscale 后台 Access Controls，登记 `tag:brain`、`tag:public-gw`、`tag:cockpit-panel`，只加两条:

```jsonc
{ "action": "accept", "src": ["tag:public-gw"],     "dst": ["tag:brain:8932"] },
{ "action": "accept", "src": ["tag:cockpit-panel"], "dst": ["tag:brain:8933"] }
```

**同样重要的是"不要开什么"** —— 出事从来不是因为少开,是因为顺手多开一点:

| ❌ 不要 | 为什么 |
|---|---|
| `dst: ["tag:brain:*"]` | 一个 `*` 就把 webui / silverbullet / kanban 全带出去了 |
| 给 `public-gw` 开 `:8933` 或给 `cockpit-panel` 开 `:8932` | 混回共享身份，Bot Surface 的爆炸半径失效 |
| `dst: [..., "tag:brain:8930"]` | `:8930` 是打工面，两类公网进程都不需要 |
| `src: ["autogroup:member"]` 或 `["*"]` | 那等于 tailnet 里**任何**设备都能打大脑,`tag:public-gw` 的收窄失效 |
| 给网关 `subnet router` 能力 | 它会把整个内网段暴露给 tailnet |
| 给网关 `exit node` 能力 | 别人的流量会从你的公网机出去,责任与审计全糊 |
| 在 `tagOwners` 里让 `tag:public-gw` 能 own `tag:brain` | 网关就能给自己贴大脑的 tag,ACL 形同虚设 |

> **两把 authkey 都要限死。** `TS_AUTHKEY` 只勾 `tag:public-gw`；`TS_PANEL_AUTHKEY` 只勾
> `tag:cockpit-panel`。不能复用，也不能允许任意 tag。建议都开 Ephemeral。
> 如果 authkey 本身能 advertise 任意 tag,容器里改一行 `TS_EXTRA_ARGS` 就能换个身份 ——
> compose 里那句 `--advertise-tags=tag:public-gw` 是**声明**,不是**约束**,真正的约束在 authkey 的权限范围。

> 这条边界的定位:**公网到私域只有这一扇门**,默认按高危对待。
> 网关被攻陷时,攻击者能碰到的上限就是这条 ACL 允许的范围 —— 它写多宽,爆炸半径就多大。

---

## 第二句 · 北京机(公网网关机)

先把 `.env` 里这一行改成上面记下的地址:

```bash
OC_BRAIN_URL=http://100.x.x.x:8932
OC_PANEL_BRAIN_URL=http://100.x.x.x:8933
OC_GATEWAY_PUBLIC_URL=https://mcp.enjoyapier.cloud
```

> `OC_GATEWAY_PUBLIC_URL` 不是装饰:大脑的 `GET /oc` 会把"自身地址"烙进装机脚本,
> 而网关转发时按 HTTP 规范剥掉 Host —— 不告诉它对外叫什么,烙出来的就是 tailnet 地址,
> **公网的手装完拿到一个自己连不上的地址**,而报错会指向网络层,让人查错方向。
>
> 为什么不直接转发客户端的 Host:那等于让请求方决定烙什么。一个 `Host: evil.example`
> 就能让大脑产出指向别处的安装脚本。**配置驱动 = 不可伪造。**

然后:

```bash
cd /home/deploy/oc-cockpit

cp .env.example .env && ${EDITOR:-vi} .env    # 首次:填两个 Brain URL、两把 TS authkey、登录口令

bash deploy-web.sh                            # ① 构建前端 + 发布到 nginx 静态根 + reload
docker compose up -d --build
docker compose ps                             # ③ 两个 sidecar + gateway + panel 都应 running
```

> **① 为什么不是直接 `docker compose run --rm web`。**
> 那一步只把产物落到 `./web-dist`,而 **nginx 读不到它** —— `/home/deploy` 是 750,
> www-data 穿不过去(2026-07-27 首次上线就是 403)。不放宽 home 权限,改成发到 `/var/www/oc-cockpit`。
>
> 复制这件事**必须是脚本而不是手工**:重新构建后忘了复制,nginx 会继续发旧文件、
> 不报任何错 —— 页面看着正常,只是不是新版。`deploy-web.sh` 末尾会比对 index.html 的哈希自证发布生效。
> 它优先用 sudo；`deploy` 没有免密 sudo 时会退回到 Docker bind mount 发布，日常发版照常可用。

> **一切构建都在容器里** —— 北京机**不需要装宿主 `node`/`npm`**。
> 少一层宿主依赖,也不用管宿主 Node 版本对不对(实测过:Node 20 跑不了
> `--experimental-strip-types`,而镜像钉死 Node 24,这类问题在容器里根本不会发生)。
>
> Panel 启动会校验 `core.v1.json` 自带的 revision/hash，再与 `surfaces.json` 和 Tool Registry 组装一份
> 内存 Catalog；校验失败时 `/api/health.semantic.ok=false`。**不要在部署机手改资源文件**。

> **`deploy` 用户没有免密 sudo 也没关系**:上面三条都不需要 root。
> 需要 root 的只有 nginx 与证书那一步(见下节),那是一次性的。
>
> ⚠️ 北京机若保留了 `docker-compose.override.yml`,正式发布会**跟随它解析后的拓扑**。
> 当前官方脚本不会强行覆盖这层本地差异；要改拓扑,先改 override 或删除它,再发版。

---

## 验通(30 秒)

```bash
curl -s http://127.0.0.1:8790/health                                   # → ok
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8790/mcp   # → 401
curl -s -H "Authorization: Bearer $TOK" http://127.0.0.1:8790/cockpit/snapshot | head -c 120
curl -s http://127.0.0.1:8787/api/cockpit | head -c 120
```

**成功的标志不在这边,在核心机**:

```bash
tail -f ~/one-creator/hermes-home/audit/cross-domain.jsonl
# 出现 {"face":"public","hand":"<手名>","client":"<网关IP>",...} 就是通了
```

### onboarding 四条验收(接入页照着走能不能跑通)

这四条**必须全绿**,否则接入页上的步骤会在别人手里失败。用真域名验,不要用 127.0.0.1:

```bash
TOK=<私域 admission.py generate 出来的明文>
B=https://mcp.enjoyapier.cloud

# ① 装机脚本可取
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOK" $B/oc          # → 200

# ② 烙印必须是公网域名(这条最容易悄悄错)
curl -s -H "Authorization: Bearer $TOK" $B/oc | grep -c '__OC_SRC_URL__'                # → 0
curl -s -H "Authorization: Bearer $TOK" $B/oc |
  grep -E '_src=|local stamped=' | grep -cE '100\.[0-9]+\.|127\.0\.0\.1'                # → 0
curl -s -H "Authorization: Bearer $TOK" $B/oc |
  grep -cE '(_src=|local stamped=).*mcp\.enjoyapier\.cloud'                             # → 2

# ③ 装备可拉(404 = build_bundle 没跑,不是鉴权问题!)
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOK" $B/bundle/cc   # → 200

# ④ 无凭据一律挡住,且准入清单不外泄
curl -s -o /dev/null -w '%{http_code}\n' $B/bundle/cc                                   # → 401
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOK" $B/admission   # → 404
```

> ②防的是一个静默故障:`OC_GATEWAY_PUBLIC_URL` 没配时,脚本能下载、`sh` 也能跑完、
> 看起来全对,但烙进去的是 tailnet 地址,**手装完才发现连不上**,而那时报错指向网络层。
>
> ⚠️ **只 grep 那两行烙印字段,不要 grep 整个脚本。**
> 脚本正文里本来就有 `${OC_TS_IP:-127.0.0.1}` 兜底、`[ "$host" != "127.0.0.1" ]` 判断
> 和几处注释 —— 拿全文 grep 内网地址,**永远数不到 0**。
> 2026-07-27 首次上线验收就被这条假判据绊了一下:实际烙印完全正确,判据却在喊失败。
> 判据说谎比没有判据更糟:它要么让人白查,要么被当成"已知误报"忽略,
> 于是真出问题时也一起被忽略了。
>
> 真正的烙印点只有两处(`team/materialize/client/oc` 的 `_src=` 与 `local stamped=`),
> 脑侧 `bundle_routes.py` 把 `__OC_SRC_URL__` 全量替换成公网基址。所以判据是:
> 占位符已消失(=0)、那两行不含内网地址(=0)、且那两行都带公网域名(=2)。

---

## `.env`(北京机)

**权威清单在仓库根的 [`.env.example`](.env.example)** —— `cp .env.example .env` 后照注释填。
这里只强调三个最容易出事的:

| 变量 | 不配 / 配错的后果 |
|---|---|
| `OC_BRAIN_URL` | Gateway 上游；必须是 `http://<tailnet-ip>:8932` |
| `OC_PANEL_BRAIN_URL` | Panel 上游；必须是 `http://<tailnet-ip>:8933`，不能复用 Founder 端口 |
| `OC_GATEWAY_PUBLIC_URL` | **onboarding 断**:装机脚本烙成 tailnet 地址,手装完连不上,报错还指向网络层 |
| `TS_AUTHKEY` / `TS_PANEL_AUTHKEY` | 对应 sidecar 起不来；两把 key 必须绑定各自唯一 tag |

> **没有 `OC_BUS_DIR`,也没有 `OC_FALLBACK_BUS`** —— bus 已完全退出公网侧。
> 日常发给手的 token 也不必写进 `.env` —— 网关会穿隧道向大脑要 `GET /admission`
> 拿 hash 清单现算比对,`admission.py revoke` 之后最坏 60 秒即失效。

> ⚠️ 公网部署**不要**设 `OC_LOGIN_BYPASS`,也**不要**设 `OC_GATEWAY_DEV_OPEN`。
> 后者会让任何人都能读写你的私域大脑 —— 见下面的防护一节。

---

## 🌐 两个域名 = 两类受众(都落在北京机)

**精髓:人和手连的永远是北京公网机,核心机藏在后面。** Gateway 身份只能到 `:8932`，Panel 身份
只能到 `:8933`；公网没有直达大脑的路。

```
浏览器 ─► oc.enjoyapier.cloud  ─► nginx ─► panel :8787 ─► tag:cockpit-panel ─► :8933
手     ─► mcp.enjoyapier.cloud ─► nginx ─► gateway:8790 ─► tag:public-gw     ─► :8932
                                    ▲
                              TLS 终止在这里(你自己的机器、你自己的证书)
```

| 域名 | 后面是 | 受众 | 认证 |
|---|---|---|---|
| `oc.enjoyapier.cloud` | `panel :8787` + web 静态 | 创始人的浏览器 | 用户名+密码 → HttpOnly 会话 |
| `mcp.enjoyapier.cloud` | `gateway :8790` | 任意机器上的手 | `Authorization: Bearer <准入 token>` |

**为什么必须拆两个而不是一个域名分路径**:两类受众的凭据形态不同(cookie vs Bearer),
拆成两个 host 后 **cookie 天然不会跨过去** —— `session.ts` 没设 `Domain`,cookie 是 host-only,
`oc.` 的会话到不了 `mcp.`。同域分路径就得靠 nginx 规则去保证同一件事,规则会写错,host 边界不会。

### nginx(北京机宿主)

> ⚠️ **`oc.` 不能把所有路径都反代给 panel。** `panel/src/server.ts` **只处理 `/api/*`**,
> 它不服务 `web/dist` 里的静态文件 —— 全反代过去的话浏览器打开是白屏。
> 正确形态:`/api/` → panel,`/` → 静态文件(nginx 直接发,别让 Node 做这件事)。

```nginx
# ── 给人:面板(静态 + API 两段)────────────────────────────────
server {
  server_name oc.enjoyapier.cloud;
  listen 443 ssl http2;
  # certbot 会填 ssl_certificate / ssl_certificate_key

  # 前端静态资源 —— **不能指 /home/deploy/...**:nginx worker 穿不过 /home/deploy(750)。
  # 用 `bash deploy-web.sh` 把产物发到这里,别手工 cp(见"第二句"那节的说明)。
  root /var/www/oc-cockpit;
  index index.html;

  # SPA:任何未命中的路径都回 index.html,交给前端路由
  location / {
    try_files $uri $uri/ /index.html;
  }

  # 带 hash 的产物可以长缓存;index.html 绝不能缓存(否则发版后拿到旧壳子)
  location /assets/ {
    expires 1y;
    add_header Cache-Control "public, immutable";
  }

  location = /index.html {
    add_header Cache-Control "no-store";
  }

  # 只有 /api/ 才走 panel
  location /api/ {
    proxy_pass http://127.0.0.1:8787;
    proxy_set_header Host              $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
  }
}

# ── 给手:网关(整站反代)────────────────────────────────────────
server {
  server_name mcp.enjoyapier.cloud;
  listen 443 ssl http2;

  location / {
    proxy_pass http://127.0.0.1:8790;
    proxy_set_header Host              $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;

    # MCP streamable-HTTP 会以 SSE 长连推流 —— 这四行不加,长任务会被缓冲住或超时断
    proxy_http_version 1.1;
    proxy_buffering    off;
    proxy_read_timeout 600s;
    proxy_set_header   Connection "";
  }
}
```

```bash
sudo certbot --nginx -d oc.enjoyapier.cloud -d mcp.enjoyapier.cloud
sudo nginx -t && sudo systemctl reload nginx
```

> ⚠️ **8787 / 8790 不要在防火墙上对公网开**。它们只该被本机 nginx 访问(`127.0.0.1`)。
> 直接暴露 = 绕过 TLS,密码与 token 明文过网。

> ⚠️ **DNS 两条 A 记录都指北京机**。`mcp.` **不要**指核心机 —— 那会绕过网关的
> token 校验与路径白名单,`/admission`(准入清单)会变成公网可达,等于把大脑裸奔出去。

---

## 🧑‍💻 验收 onboarding(部署完必跑一遍)

面板「接入」页写的每一条都必须真能跑通。**在一台干净机器上**(不在 tailnet 里)按顺序:

```bash
# 0. 创始人在核心机签一个 token(明文只出现这一次)
python3 dumper/admission.py generate <协作者名>

# 1. 协作者机器上
export OC_BRAIN=https://mcp.enjoyapier.cloud
export OC_TOKEN=<上一步的明文>

curl -fsSL -H "Authorization: Bearer $OC_TOKEN" $OC_BRAIN/oc | sh

# 2. 验烙印:必须是公网域名,不能是 tailnet 地址
grep -o 'https\?://[^"]*' ~/.local/bin/oc | sort -u | head -3
#    期望看到 https://mcp.enjoyapier.cloud/oc
#    ❌ 看到 100.x.x.x 或 127.0.0.1 → OC_GATEWAY_PUBLIC_URL 没配

# 3. 接入一个项目
cd <任意项目目录> && oc join && oc doctor
```

**必须全绿的四条**:

| 检查 | 期望 | 不对说明 |
|---|---|---|
| `curl $OC_BRAIN/oc`(不带头) | **401** | 网关在尽职 |
| 带头 | **200** | token 有效且清单已同步 |
| `~/.local/bin/oc` 里的地址 | 公网域名 | 烙印正确 |
| `oc doctor` 的 brain-mcp 探活 | 通 | 注册的端点带准入头且可达 |

> **`oc doctor` 探活失败是硬信号,不要跳过。** 它专门为了防"注册了个连不上的端点还报 ✅"
> 而存在 —— 这个 bug 在历史上出现过两次(127.0.0.1 死端点、IP:PORT 拼错)。

---

## 🔌 tailnet 怎么接进来(别改成 userspace)

北京机宿主不装 Tailscale。Gateway 与 Panel 各共享自己的 kernel-mode sidecar 网络命名空间；两个
sidecar 是权限边界，不是可合并的副本。

**宿主被入侵 ≠ 拿到 tailnet 访问** —— 这本身就是一层收窄。

### ⚠️ 为什么必须是 kernel 模式,不能用 userspace SOCKS

```
TS_USERSPACE: "false"   ← compose 里这一行不要改
devices: /dev/net/tun
cap_add: [NET_ADMIN, NET_RAW]
```

userspace 模式给的是一个 SOCKS5/HTTP 代理,要求应用**主动走代理**。
而 **Node 原生 `fetch`(undici)不读 `HTTP_PROXY` / `ALL_PROXY` 环境变量** ——
必须在代码里显式 `setGlobalDispatcher(new ProxyAgent(...))`。

`gateway/src/proxy.ts` 与 `panel/src/tunnel.ts` 用的都是裸 `fetch`,**一行代理代码都没有**。
所以走 userspace 的后果是**静默连不上**:

> 网关 `/health` 返回 200(它不碰上游),但 `/cockpit/*` 全 503。
> 看起来像"核心机挂了"或"ACL 没放行",实际是代理没生效 —— 这种故障最难查。

kernel 模式下容器里就是一张带 tailnet 路由的网卡,`fetch` 直接可达,**代码零改动**。
北京机 `/dev/net/tun` 存在、Docker 可用,条件是满足的。

> 真要改 userspace,得先在两处 fetch 上加 `ProxyAgent`,并在这里删掉这段警告 ——
> 别只改 compose。

---


北京机是**公网机**,两个端口默认都绑 `0.0.0.0`(生产时用 nginx 挡在前面,见上一节)。
防护分两道,**受众不同、锁也不同**:

| | 网关 `:8790` | 面板 `:8787` |
|---|---|---|
| 给谁用 | 任意机器上的手(CC / Codex …) | 创始人的浏览器 |
| 认证方式 | `Authorization: Bearer <token>`,对 sha256 比对 | 用户名+密码 → HttpOnly 会话 cookie |
| token/密码从哪来 | 私域 `admission.py generate`(明文只出现一次) | `.env` 的 `OC_LOGIN_USER/PASSWORD` |
| 清单在哪 | 大脑 `GET /admission`,只有 hash | 无清单,密码派生会话密钥 |
| 撤销 | `admission.py revoke` → 最坏 60 秒失效 | 改密码 = 全部会话作废 |
| 防爆破 | 定长比较,不回"为什么不过"(不做探测 oracle) | 同一来源 5 分钟 8 次失败节流 |
| 免认证的口子 | 只有 `GET /health`(不碰数据源) | 只有 `/api/me`(否则引不出登录页,不吐凭据) |

**网关还额外挡两层**(即便 token 有效):

- **路径白名单** `["/mcp", "/cockpit/", "/bundle/", "/oc"]` —— 其余一律 404,
  防止网关变成任意 SSRF 跳板。`/admission` 故意不在里面:手拿不到准入清单。
- **拒 `..` 与绝对 URL** —— 目录穿越与 `http://evil` 这类输入直接 404。

**再往上还有 tailnet ACL**:`tag:public-gw` 只到 `:8932`，`tag:cockpit-panel` 只到 `:8933`。
Panel 容器被攻陷也不能绕到 Founder 面；Gateway 仍碰不到其它服务。
**这是最后一道、也是最硬的一道** —— 前面几层都在应用里,它在网络层;
应用有 bug 时它还在,所以它的宽窄直接等于爆炸半径。否定清单见上面「Tailscale ACL」一节。

> **2026-07-27 创始人裁决**:tailscale 走 Docker sidecar,**不装宿主版**。
> 理由是爆炸半径:装在宿主意味着宿主上任何进程都能用隧道；独立 sidecar 让两个应用容器各只继承自己的 tag。
>
> ⚠️ 但要分清:**部署形态是形态,权限是权限。** 换成宿主安装也不构成放宽 ACL 的理由,
> 两条互斥 ACL 在任何部署形态下都不能合并。

### ⚠️ 唯一会让防护整个失效的配置

```bash
OC_GATEWAY_DEV_OPEN=1     # 网关:准入全关
OC_LOGIN_BYPASS=1         # 面板:登录全关
```

两个都**只认恰好等于 `1`**,且开启时启动日志会打醒目横幅。**公网部署一个都不要设。**

> **2026-07-26 修复的一个真实漏洞**:此前网关没有显式开关,判据是"没配 `OC_ACCESS_TOKENS`
> 就算开发模式",于是**少配一个环境变量 = 公网匿名可读写私域大脑**。
> 实测过后果:无 token 读到全量快照、列出 26 个工具、并成功写入真相源。
> 而本文档当时恰好在建议"token 不必写进 .env" —— 两者一撞就是洞。
> 现在网关默认 fail-closed,全开必须显式声明。回归断言钉在 `gateway/src/smoke.ts` 末尾。

### 还没有的防护(部署前请知情)

- **没有 TLS**。两个端口都是明文 HTTP。密码与 token 会明文过网 ——
  **必须在前面放 nginx + 证书**,或只经 tailnet 访问,别把 8787/8790 直接暴露到公网。
- **没有通用速率限制**(只有面板登录节流与 BotRun 模型调用配额)。
- **没有 IP 白名单**。谁能连到端口谁就能试 token。

---

## 出问题看这里

| 症状 | 多半是 |
|---|---|
| Gateway `/health` 200 但 `/cockpit/*` 全 503 | `public-gw → :8932` ACL 或 `OC_BRAIN_URL` 错 |
| Panel 可读但 BotRun 502 | `cockpit-panel → :8933` ACL、`OC_PANEL_BRAIN_URL` 或 cockpit-bot 服务错 |
| 全部 401 | 大脑 `GET /admission` 取不到(看网关日志),或 token 已被 `admission.py revoke`。这是正确的 fail-closed,不要用 DEV_OPEN "绕过去" |
| `/bundle/<hand>` 返回 **404** | **不是鉴权问题**。核心机没跑 `build_bundle.py` —— `team/.gen/bundles/` 不入库,`git pull` 拉不来。回核心机跑一次并 `ls` 确认 |
| `/cockpit/*` 与 `/admission` 404,但 `/bundle/*` 却 200 | **跑的是旧进程**。`:8932` 是 `brain-mcp-orchestrator`,只 `restart brain-mcp`(那是 `:8930`)没用。这种"一半好一半坏"最容易误判成路由配错 |
| 核心机本机 `curl 127.0.0.1:8932` 连不上 | compose 绑的是 `${OC_TS_IP}:8932`,**不监听 127.0.0.1**。用 `tailscale ip -4` 拿到的地址探活 |
| `oc` 装上了但连不到脑 | 烙印错了。核心机没配 `OC_GATEWAY_PUBLIC_URL` → 烙的是 tailnet 地址。改完**要重新 `curl .../oc | sh` 装一次**,旧脚本里的地址不会自己更新 |
| 手能连但工具一个都没有 | MCP 端点注册成了 401 的地址:`claude mcp get brain-mcp` 看它带没带 `Authorization` 头 |
| 面板直接报 503 而不是显旧数据 | **这是故意的**。公网不再存快照副本,宁可报错也不默默展示陈数据 |
| 手能连但工具只有 12 个 | 连到 `:8930` 打工面了,ACL 与 `OC_BRAIN_URL` 都要指 `:8932` |
| Panel `tools/list` 不是 9 个 | 连错 surface 或 Brain 注册集漂移；不要改回静态假成功 |
| `oc.` 返回 **403**,`mcp.` 却正常 | nginx 静态根指到了 `/home/deploy/...`,而 www-data 穿不过 `/home/deploy`(750)。根应指 `/var/www/oc-cockpit`,用 `bash deploy-web.sh` 发布 |
| 发了新版但页面还是旧的、**且没有任何报错** | 只跑了 `docker compose run --rm web`,没把产物发到 nginx 静态根。跑 `bash deploy-web.sh`(它末尾会比对 index.html 哈希自证) |
| tailscale 刚起来报 `NoState` / `context canceled` / `no current Tailscale IPs` | **启动竞态,不是失败**。`docker compose up` 后立刻探活就会看到。等几秒看后续日志出现 `Switching ipn state Starting -> Running`。判据以 `tailscale status` / `tailscale ip -4` / gateway `fetch /cockpit/health` 为准,别拿启动瞬间的日志下结论 |
| 验收②说烙印含内网地址,但实际访问正常 | 判据用错了:别 grep 整个脚本(正文本就有 `127.0.0.1` 兜底与注释)。只看 `_src=` 与 `local stamped=` 两行 |

## 回滚(隧道方案可逆性设计成高)

```bash
# 1. 删两条 ACL accept(或停两个 sidecar)—— 两类隧道立即断
# 2. 北京机停服务 —— 面板没了隧道就没数据,这是设计而非故障
# 3. 若真要回到邮筒模式:恢复 dumper 的 cron,并 revert oc-cockpit 侧的 bus 摘除提交
```

> **2026-07-26 终态:bus 已完全退出 oc-cockpit。**
> `panel/src/bus.ts` 已删,`OC_BUS_DIR` / `OC_FALLBACK_BUS` 已移除,
> 准入清单改走 `GET <brain>/admission`。公网侧**不再持有任何私域数据副本**,
> 连一份陈快照都不留。
>
> 私域侧 `dumper/` 的 `dump.py`/`apply.py`/`dump_bundle.py` **代码保留、从未删除**,
> 但 **cron 已退役** —— 它们不再有任何消费方。真要回滚是一次 revert,不是改一个开关。
>
> 为什么摆脱 bus:隧道打通后,为了传一个 sha256 列表而挂着一个独立仓库 + 一把 deploy key
> + 一个 10 分钟 cron,是隧道之前那个设计的纯残留。而且它让**撤销一个 token 最坏要等 10 分钟**。

> **team-service 已于 2026-07-26 删除**(ADR-0072)。它曾被写成"服务二"负责 bundle 分发,
> 但大脑自己的 `/bundle/*`、`/oc` 路由经网关直接可达,它从未被任何部署配置引用过。

---

## 本地跑通(不需要 tailnet,也不需要真 brain-mcp)

开发机 Python 3.8 装不了 mcp SDK,故用**只 mock 传输层、业务逻辑全真**的替身:

```bash
# 1. 两个私域 surface 替身(one-creator 仓，开两个终端)
python3 e2e/mock/mock_brain.py --port 8932 --surface cockpit
python3 e2e/mock/mock_brain.py --port 8933 --surface cockpit-bot

# 2. 网关(不需要 bus 目录 —— 准入清单穿隧道取)
cd gateway && OC_GATEWAY_PORT=8790 OC_BRAIN_URL=http://127.0.0.1:8932 \
  OC_ACCESS_TOKENS=dev-token OC_HAND_MAP=dev-token:cc-mac node dist/gateway/src/server.js

# 3. 面板服务
cd panel && OC_PANEL_PORT=8787 OC_BRAIN_URL=http://127.0.0.1:8933 \
  OC_LOGIN_BYPASS=1 node dist/panel/src/server.js

# 4. 想验真的准入链路(而不是 OC_ACCESS_TOKENS 那条旁路):
#    在 one-creator 签一个临时 token,用它请求网关,用完撤销
python3 -c "import sys;sys.path.insert(0,'dumper');import admission;print(admission.generate('tmp'))"
python3 -c "import sys;sys.path.insert(0,'dumper');import admission;admission.revoke('tmp')"
```
