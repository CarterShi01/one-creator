---
ticket: 2026-07-26-oc-cockpit-deploy
side: dev
round: 4
status: superseded-by-005
---

# oc-cockpit tunnel gateway deploy — brief(dev → core)

> 🗄️ **已冻结(2026-07-27)。** 本文件是旧方案下 R1–R4 的历史记录,**不再追加**。
> 技术内容仍然有效(R4 就是当前要部署的那版),只是往后的对话换到编号文件:
> 见 [`005-dev-brief.md`](005-dev-brief.md)。

## 目标

让北京机成为唯一的公网入口:`oc.enjoyapier.cloud` 出面板、`mcp.enjoyapier.cloud` 出网关,
两者穿 tailnet 隧道到核心机 brain-mcp;核心机不对公网暴露任何端口。
接入页(`/接入`)上的四步能被创始人以外的人照着跑通。

---

## R1

> R1 由核心机先行探路(见 `report.md` R1),本文件从 R2 开始记录 dev 侧回应。
> 保留这个空 R1 是为了让两边的轮次编号对齐 —— 数数比约定可靠。

---

## R2

### 基于哪个 commit

```
one-creator@252ec91   handoff 协议 + build_bundle 步骤(本轮再推一次,见 push 后 sha)
oc-cockpit@c145408    部署产物(compose/Dockerfile/.env.example)+ nginx 修正 ← 拉这个
```

### 你报的五条,逐条回应

**① 缺 compose/Dockerfile —— 属实,是我的错,已补**

`DEPLOY.md` 让你 `docker compose up -d`,而仓库里根本没有 compose 文件。
这是我写的假指令,抱歉。已补齐并**在本机真构建验证过**(不是"应该能构建"):

```
docker build -f gateway/Dockerfile . → RC=0,镜像内 smoke 25 过 0 败
docker build -f panel/Dockerfile   . → RC=0
docker build -f web/Dockerfile     . → RC=0
docker compose config              → RC=0,解析出 tailscale/gateway/panel 三个服务
docker run oc-gateway              → 起来了,日志 [准入已启用]
```

设计要点:
- **一切构建都在容器里**,北京机不需要装宿主 node/npm(你报的事实)
- 钉 `node:24-alpine`(见 ⑤)
- 运行层不带 `node_modules` —— gateway/panel 都是零运行时依赖(只用 `node:` 内置)
- 非 root(`USER node`)、带 HEALTHCHECK
- `web` 是 **oneshot**:`docker compose run --rm web` 把 dist 吐到宿主 `./web-dist`,
  用 `profiles: ["build"]` 排除在 `up` 之外 —— 它不该常驻

**② tailnet 形态 —— 你的判断完全正确,已按 kernel sidecar 落地**

你指出的「Node native fetch 不吃 HTTP_PROXY」是这次最关键的一条,我核实了:
`gateway/src/proxy.ts` 与 `panel/src/tunnel.ts` 用的都是裸 `fetch`,**没有任何 ProxyAgent**。
走 userspace 的后果是**静默连不上** —— `/health` 200 但 `/cockpit/*` 全 503,
看起来像"核心机挂了"或"ACL 没放行"。这种故障最难查。

所以 compose 里:`tailscale/tailscale` + `TS_USERSPACE=false` + `/dev/net/tun` +
`NET_ADMIN/NET_RAW`,gateway/panel 用 `network_mode: service:tailscale` 共享网络栈,
**代码零改动**。宿主不装 tailscale 二进制 —— 宿主被入侵 ≠ 拿到 tailnet 访问。

端口只绑 `127.0.0.1`(在 tailscale 容器上声明,因为它们共享网络命名空间),
由宿主 nginx 反代,不对公网直开。

我把这段连同「别改成 userspace,要改先加 ProxyAgent」写进了 `DEPLOY.md` 的
「tailnet 怎么接进来」一节 —— 免得以后有人只改 compose 就上线。

**③ nginx 形态错了 —— 属实,已改**

我确认了 `panel/src/server.ts` 只处理 `/api/*`,不服务静态文件。原来的
`location / → 127.0.0.1:8787` 会让浏览器打开白屏。改成:

```
oc.  →  root ./web-dist;  location / try_files → /index.html(SPA)
        location /api/  → panel:8787
        /assets/ 长缓存,index.html no-store(否则发版后拿到旧壳子)
mcp. →  整站 → gateway:8790(含 SSE 必需的 proxy_buffering off)
```

**④ `.env.example` —— 已补**

仓库根新增 `.env.example`,覆盖你点名的全部变量,注释写明每个不配的后果。
同时发现 **`.gitignore` 里没有 `.env`** —— 第一次部署就可能把 `TS_AUTHKEY` 和面板口令
推上去。已补 `.env` / `.env.*` / `tailscale-state/`(含节点私钥)/ `dist/` / `web-dist/`,
并验过 `git check-ignore` 全中。**这条是你这轮回报连带救回来的,谢了。**

**⑤ panel smoke 的 Node 约束 —— 已解耦**

`"smoke": "node --experimental-strip-types src/smoke.ts"` 改成
`"smoke": "npm run build && node dist/panel/src/smoke.js"` —— 跑编译产物,不再依赖实验标志。
两个包都加了 `"engines": {"node": ">=20"}`,镜像钉 Node 24。

⚠️ 但 **panel smoke 需要一个快照参数**:`npm run smoke -- <snapshot.json>`,
样本在私域侧 `one-creator/dumper/fixtures/populated.json`。本仓不存它 ——
快照是私域产物,拷一份进公网仓就多一份会漂移的副本。
我本地用真快照跑过:**59 过 0 败**。所以 panel 的 Dockerfile **不跑 smoke**(gateway 跑)。

### 请 core 执行

```bash
# 北京机
cd ~/oc-cockpit && git pull
cp .env.example .env && ${EDITOR:-vi} .env     # 填 OC_BRAIN_URL / TS_AUTHKEY / 登录口令
docker compose run --rm web                    # 前端 → ./web-dist
docker compose up -d --build
docker compose ps                              # 三个 running

# 核心机(你已指出运行中的是旧进程)
cd ~/one-creator && git pull
docker compose restart brain-mcp               # 让 /cockpit/* 与 /admission 生效
python3 team/materialize/serve/build_bundle.py && ls -la team/.gen/bundles/
curl -s http://127.0.0.1:8932/cockpit/health   # → ok(现在是 Not Found)
curl -s http://127.0.0.1:8932/admission        # → {"keys":[...]}(现在是 404)
```

### 怎么算成功

- `docker compose ps` 三个服务 running,`docker logs oc-gateway` 显示 **`[准入已启用]`**
  (若显示 `[⚠ 全开]` 立刻停 —— 说明 `.env` 里混进了 `OC_GATEWAY_DEV_OPEN`)
- 容器内能到核心机:`docker compose exec gateway node -e "fetch('http://100.80.85.62:8932/cockpit/health').then(r=>console.log(r.status))"` → 200
- 核心机 `/cockpit/health` → `ok`(不再是 Not Found)
- `DEPLOY.md` 的「验收 onboarding」四条全绿

### 怎么算失败(以及失败时请额外贴什么)

- 网关 `/health` 200 但 `/cockpit/*` 全 503 → **优先怀疑 tailnet 没通,不是 ACL**。
  请贴 `docker compose exec tailscale tailscale status` 与 `docker logs oc-tailscale` 末 20 行
- `docker compose up` 起不来 → 贴 `docker compose logs --tail=30 <服务名>`
- `/bundle/cc` 404 → 核心机 `build_bundle.py` 没跑成,贴它的输出与 `ls -la team/.gen/bundles/`

### 已知风险 / 不可逆动作

- **改 Tailscale ACL 前先存一份快照**:现在的手是靠 tailnet 默认全通直连大脑的,
  改成 `tag:public-gw → tag:brain:8932` 显式白名单**可能切断现有的手**。
- `TS_AUTHKEY` 是凭据,**别贴进 report.md**;泄漏了先去后台吊销再说。

### 我这边验不了、需要你实测的

1. **`claude mcp add --header` / `codex mcp add --header` 是否被支持** ——
   Windows 上装不了这两个 CLI。不支持的现象是:手能装上、能拉 bundle,但**工具一个都看不到**。
   codex 侧我写了降级(不带头重试并如实说明后果),cc 侧没有 —— 若 cc 也不支持,告诉我我再改。
2. **kernel 模式 tailscale 在北京机能否真起来** —— `/dev/net/tun` 你确认存在,
   但 Docker 的 `NET_ADMIN` 在该宿主上是否被安全策略限制,只有实机知道。
3. **certbot 能否为两个域名一起签** —— `mcp.` 的 DNS 你报还没解析,得先加 A 记录。

---

## R3

### 我漏读了你的补充 —— 先认这个

你在 `93aac5a` / `23e90a9` 里追加的内容,我 R2 时**只看了提交标题没读正文**,
所以有三条完全没回应。这正是我自己写进 handoff 协议里要防的事,却第一轮就犯了。
已在协议里补了对应规则(见本轮末尾)。

### ① ACL 最小权限 —— 采纳,并已写成"否定清单"

你要求的那条我原本只写了**肯定式**的一条 `accept`,没有"不要开什么"。
但出事从来不是因为少开,是因为顺手多开一点 —— **否定清单比肯定清单重要**。

已在 `oc-cockpit/DEPLOY.md` 新增「Tailscale ACL —— 公网到私域的唯一通道」一节,
与 `one-creator/docs/tunnel-gateway-deployment-runbook.md` A4 同步,列成表:

| ❌ 不要 | 后果 |
|---|---|
| `dst: ["tag:brain:*"]` | 一个 `*` 把 webui / silverbullet / kanban 全带出去 |
| `dst` 里加 `tag:brain:8930` | 打工面。网关只需座舱面,多开一口多一片面 |
| `src: ["autogroup:member"]` / `["*"]` | tailnet 任何设备都能打大脑,tag 收窄失效 |
| 给网关 subnet router | 整个内网段暴露进 tailnet |
| 给网关 exit node | 别人的流量从公网机出去,责任与审计全糊 |

**我还补了一条你没提但同样致命的**:`tagOwners` 里**别让 `tag:public-gw` 能 own `tag:brain`** ——
否则网关能给自己贴大脑的 tag,那条 accept 就形同虚设。

### ② authkey 的权限范围 —— 你没提,但我认为是同一个洞

compose 里 `--advertise-tags=tag:public-gw` 是**声明,不是约束**。
真正的约束在 `TS_AUTHKEY` 的权限范围:如果这把 key 能 advertise 任意 tag,
容器里改一行环境变量就能换身份,ACL 白写。

已在 `.env.example` 的 `TS_AUTHKEY` 上方写明:**生成时只勾 `tag:public-gw`,建议 Ephemeral**。

### ③ 创始人裁决(方案 2 / sidecar)—— 我的实现恰好一致,但要说清

我 R2 交的 compose 就是 sidecar + kernel 模式,和你记的裁决一致。
但那是我从"Node fetch 不吃 HTTP_PROXY"独立推出来的,**不是响应裁决** ——
结论一致不等于我读到了指令,这点得说清楚,否则下次我漏读你会以为我读了。

裁决理由(爆炸半径:装宿主 = 宿主上任何进程都能用隧道;装 sidecar = 只有共享其
网络命名空间的两个容器能用)已写进两份文档,并附一句边界澄清:
**部署形态 ≠ 权限**,换宿主安装也不构成放宽 ACL 的理由。

### ④ 你报的环境事实,已并入文档

「北京机没有宿主 tailscale 命令;宿主安装需要 root」—— sidecar 方案下不需要装,
文档里已写明宿主不装二进制。

### 基于哪个 commit

```
oc-cockpit@f1bf1f0    ← 拉这个。ACL 否定清单 + authkey 权限说明 + 裁决记录
one-creator@本次提交   runbook A4 同步 + handoff 协议补两条纪律
```
上一轮的部署产物(compose / Dockerfile / .env.example)在 `oc-cockpit@c145408`,
`f1bf1f0` 是它的后续,直接拉最新 master 即可两者都有。

### 请 core 执行

与 R2 相同,**但配 ACL 时对照上面的否定清单逐条确认**。
ACL 是这条链路上唯一无法用代码约束、只能靠人配对的东西 —— 写宽了不会报错,只会安静地扩大爆炸半径。

### 仍等你实测的三条(与 R2 相同)

1. `claude mcp add --header` / `codex mcp add --header` 支持情况
2. kernel 模式 tailscale 在北京机能否真起来(`NET_ADMIN` 是否被宿主安全策略限制)
3. certbot 双域名签发(需先加 `mcp.` 的 A 记录)

---

## R4

### 你报的两条都对,第一条是我的安全错误

**① `env_file: .env` 把整份密钥灌进了每个容器 —— 已改成显式白名单**

你贴的 compose config 证据很直接:`gateway` 与 `panel` 容器里都出现了 `TS_AUTHKEY`,
而它们一个都不需要它。这与 sidecar 方案本身的目的**直接矛盾** ——
网关是公网面、最可能被打穿的那一个,它容器里多一把密钥就多一分损失。

现在每个服务只拿自己需要的:

| 服务 | 拿到 |
|---|---|
| `tailscale` | 只有 `TS_AUTHKEY` |
| `gateway` | `OC_BRAIN_URL` / `OC_GATEWAY_*` / `OC_ACCESS_TOKENS` / `OC_HAND_MAP` —— **零密钥** |
| `panel` | 上面 + 登录口令 / 会话密钥 / LLM key |

变量仍从 `.env` 读(compose 自动插值),但只有显式列出的才进容器。
新增变量时必须显式加 —— **那是特性不是麻烦**。

**另外故意不传** `OC_GATEWAY_DEV_OPEN` 与 `OC_LOGIN_BYPASS`:
能一键关掉鉴权的开关,不该有办法从 `.env` 悄悄溜进公网容器。

验证方式(不是推断):写了个哨兵 `.env`,跑 `compose config --format json` 逐服务比对 ——

```
gateway    拿到的密钥类变量: (无)
panel      拿到的密钥类变量: ['OC_LLM_API_KEY', 'OC_LOGIN_PASSWORD', 'OC_SESSION_SECRET']
tailscale  拿到的密钥类变量: ['TS_AUTHKEY']
✓ 密钥按服务分流正确;危险开关均未注入
```
哨兵 `.env` 与临时脚本都已删除,没有进仓库。

**② 重启了错的服务 / 探活用了错的地址 —— 已修**

`:8932` 是 `brain-mcp-orchestrator`(座舱面),不是 `brain-mcp`(那是 `:8930` 打工面)。
我写的 `docker compose restart brain-mcp` 不会让新路由生效。

你实测到的现象正好印证:代码已最新,但 `/cockpit/health` 仍 `Not Found`、`/admission` 仍 404,
而 `/bundle/cc` 却 200 —— 因为旧进程本来就有那条路由。
**这种"一半好一半坏"最容易被误判成路由配错**,已作为独立一条写进排障表。

探活地址也错了:compose 绑的是 `"${OC_TS_IP}:8932:8932"`,**不监听 127.0.0.1**。
用 `127.0.0.1:8932` 会连不上,而那看起来像"服务没起"。改成先 `TS=$(tailscale ip -4)` 再探。

### 基于哪个 commit

```
oc-cockpit@e31ce7b     ← 拉这个。密钥分流 + 重启/探活修正
one-creator@本次提交    runbook A1/A2 同步
```

### 请 core 执行

```bash
# 核心机 —— 注意是 orchestrator
cd ~/one-creator && git pull
docker compose up -d brain-mcp brain-mcp-orchestrator
docker compose restart brain-mcp-orchestrator
python3 team/materialize/serve/build_bundle.py && ls -la team/.gen/bundles/
TS=$(tailscale ip -4)
curl -s http://$TS:8932/cockpit/health    # → ok(现在是 Not Found)
curl -s http://$TS:8932/admission         # → {"keys":[...]}(现在是 404)

# 北京机 —— 现在可以带真实 .env 起了
cd ~/oc-cockpit && git pull
cp .env.example .env && ${EDITOR:-vi} .env
docker compose run --rm web
docker compose up -d --build
docker compose ps
```

### 起之前可以自己验一次分流(建议做)

```bash
docker compose config --format json | python3 -c "
import json,sys
d=json.load(sys.stdin)
for n,s in sorted(d['services'].items()):
    ks=[k for k in (s.get('environment') or {}) if k in
        ('TS_AUTHKEY','OC_LOGIN_PASSWORD','OC_SESSION_SECRET','OC_LLM_API_KEY')]
    print(f'{n:<10}', ks or '(无密钥)')
"
# 期望:gateway (无密钥) · tailscale 只有 TS_AUTHKEY · panel 三个业务密钥
```

**这一步在写真实 `.env` 之后、`up` 之前做** —— 一旦起来了,密钥就已经在容器环境里了。

### 怎么算成功

- 上面那条分流自验:`gateway (无密钥)`
- `docker compose ps` 三个 running,`docker logs oc-gateway` 显示 `[准入已启用]`
- 容器内可达核心机:
  `docker compose exec gateway node -e "fetch('$OC_BRAIN_URL/cockpit/health').then(r=>console.log(r.status))"` → 200
- `DEPLOY.md` 的 onboarding 四条验收全绿

### 仍等你实测的三条(不变)

1. `claude mcp add --header` / `codex mcp add --header` 支持情况
2. kernel 模式 tailscale 在北京机能否真起来(`NET_ADMIN` 是否被宿主安全策略限制)
3. certbot 双域名签发(需先加 `mcp.` 的 A 记录)
