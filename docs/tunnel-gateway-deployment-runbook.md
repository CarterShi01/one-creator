---
doc: runbook
title: "隧道网关部署 runbook — 核心机 tag:brain + 北京机 tag:public-gw(ADR 0072)"
status: current
summary: "把跨域主路从 bus 邮筒切到 tailnet 隧道:核心机打 tag:brain 只开 :8932,北京机以容器内 userspace tailscaled 加入 tailnet 做网关。含 ACL 快照/回滚与一键掐断。"
design_ref: cross-domain-data-plane
last_reconciled: "2026-07-26"
---

# 隧道网关部署 runbook

> 跨域主路从「bus 异步邮筒」换成「tailnet 隧道直连」(ADR-0072)。
> **不引入任何新组件** —— 复用已在跑的 tailnet(brain-mcp 早绑 `${OC_TS_IP}:8930/:8932`、
> `tailscale serve` 已用于 :9445、自建 derper 在册)。
>
> ⚠️ **两侧操作物理分开**(CLAUDE.md 跨机文档铁律):Part A 只在核心机跑,
> Part B 只在北京机跑。**别混着贴。**

## 0. 部署前必读:先存一份现状,能回滚

隧道方案唯一破的是 ADR-0062 内核第四条(「无任何连进私域的连接」)。
**可逆性设计成高**:ACL 一行可掐断,`dumper`/bus 全套保留,随时退回异步邮筒。

⚠️ **打 tag 前先存 ACL 快照** —— 你现在 tailnet 里 brain-mcp 是靠 IP 直连的
(`OC_TS_IP:8930`)。若 ACL 从默认全通改成显式白名单,**可能切断现有的手**。

```bash
# 在 Tailscale 后台 Access Controls 页,整段复制当前 ACL 存成文件备份
# 回滚 = 把这份贴回去
```

---

# Part A — 核心机(私域大脑机,Ubuntu)

> 只在核心机执行。这台是**唯一真相源**。

## A1. 拉取代码 + 起 brain-mcp

```bash
cd ~/one-creator && git pull

# brain-mcp 已在 compose 里;ADR 0072 新增两条只读路由(/cockpit/snapshot·/cockpit/health)
# 与审计中间件,随代码生效,无需改 compose
docker compose up -d brain-mcp

# 自检(离线,不需要网络)
python3 brain-mcp/serve/cockpit_routes.py     # 快照构建器 + 9 个源
python3 brain-mcp/gate/audit.py               # 审计旁路
python3 brain-mcp/intent/control/declare_api.py   # 声明层写工具
```

## A2. 确认端点活着

```bash
curl -s http://127.0.0.1:8932/cockpit/health          # → ok
curl -s http://127.0.0.1:8932/cockpit/snapshot | head -c 200
```

## A3. 打 tailnet tag

```bash
sudo tailscale up --advertise-tags=tag:brain
tailscale status | head -3        # 确认在线,记下 100.x 地址
```

## A4. ACL(在 Tailscale 后台改,不是在机器上)

在 `tagOwners` 里登记两个 tag,并加**这一条**规则:

```jsonc
{
  "tagOwners": {
    "tag:brain":      ["autogroup:admin"],
    "tag:public-gw":  ["autogroup:admin"]
  },
  "acls": [
    // ...你原有的规则原样保留...

    // ADR 0072:公网网关 → 只能碰 brain-mcp 的座舱面这一个端口,其余一律不通
    { "action": "accept", "src": ["tag:public-gw"], "dst": ["tag:brain:8932"] }
  ]
}
```

> **只开 `:8932` 一个端口**。网关进了 tailnet 也看不到 webui / silverbullet / 别的机器。

## A5. 审计落点

```bash
tail -f ~/one-creator/hermes-home/audit/cross-domain.jsonl
# 每行 = {ts, face:"public", hand:"<手名>", client:"<网关IP>", method, path}
# 本地调用默认不记(量大且无跨域风险);OC_AUDIT_ALL=1 可全记
```

## A6. 一键掐断(损失封顶按钮)

```bash
# 方式一:改 ACL 删掉那条 accept —— 立即生效,最干净
# 方式二:整机盾
sudo tailscale set --shields-up
```

---

# Part B — 北京机(公网网关机)

> 只在北京机执行。这台**不持有任何私域数据副本**。

## B1. 拉取代码 + 装依赖

```bash
cd ~/oc-cockpit && git pull
(cd gateway  && npm ci && npm run build)
(cd panel && npm ci && npm run build)
(cd web && npm ci && npm run build)
```

## B2. 加入 tailnet —— **以容器内 userspace 模式跑**

这是把"机器级"压到"进程级"的关键(ADR 0072 §三 2):
`tailscaled` 只在 `gateway` 容器的网络命名空间里,**宿主被入侵 ≠ 拿到 tailnet 访问**。

```bash
# 在核心机的 Tailscale 后台生成一个带 tag 的 auth key(可复用/一次性都行)
#   Tags: tag:public-gw     Ephemeral: 建议开
export TS_AUTHKEY='<粘贴 auth key>'

# gateway 容器内(docker-compose 片段见 B5)
tailscaled --tun=userspace-networking --socks5-server=localhost:1055 &
tailscale up --authkey="$TS_AUTHKEY" --hostname=oc-public-gw
tailscale status | head -3
```

## B3. 配置(全经环境变量)

```bash
# .env(北京机)
OC_BRAIN_URL=http://100.x.x.x:8932        # ← 核心机 A3 记下的 tailnet IP
OC_GATEWAY_PORT=8790
OC_ACCESS_TOKENS=<私域 admission.py generate 产出的明文,逗号分隔>
OC_HAND_MAP=<tok1>:cc-mac,<tok2>:codex-win
OC_PANEL_PORT=8787
OC_FALLBACK_BUS=1                          # 隧道断时落回 bus 兜底(建议开)
OC_BUS_DIR=/srv/oc-cockpit-bus
```

> ★ **`OC_BRAIN_URL` 是本地与生产的唯一差别** —— 本地 mock 时它是
> `http://127.0.0.1:8932`,生产是 tailnet IP。隧道对代码完全透明。

## B4. 起服务 + 验通

```bash
docker compose up -d          # gateway + panel + web

curl -s http://127.0.0.1:8790/health                       # → ok(免准入)
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8790/mcp -X POST   # → 401(无 token)
curl -s -H "Authorization: Bearer $TOK" http://127.0.0.1:8790/cockpit/snapshot | head -c 200
curl -s http://127.0.0.1:8787/api/cockpit | head -c 200     # 面板穿隧道取数
```

**验成功的标志**:核心机 A5 的审计里出现 `face:"public"` + 对应 `hand` 的记录。

## B5. compose 片段(gateway 容器内跑 tailscaled)

```yaml
  gateway:
    build: ./gateway
    env_file: .env
    ports: ["8790:8790"]
    cap_add: [NET_ADMIN]          # userspace 模式其实不需要 TUN,保留以便切模式
    volumes:
      - ./gateway-state:/var/lib/tailscale
    # 入口脚本:先起 tailscaled(userspace)+ tailscale up,再起 node server
```

---

## 排障

| 症状 | 多半是 |
|---|---|
| 网关 `/health` 200,但 `/cockpit/*` 全 503 | ACL 没放行,或 `OC_BRAIN_URL` 的 IP 不对。核心机 `tailscale status` 看网关在不在线 |
| 全部 401 | `OC_ACCESS_TOKENS` 没配,或 token 与私域 `admission.py` 清单对不上 |
| 面板有数据但很旧 | 隧道断了、正在吃 bus 兜底。查网关日志的 `brain unreachable` |
| 审计里 `hand` 全是 `hand-<hash8>` | `OC_HAND_MAP` 没配。不影响功能,只是审计里看不到人话名字 |
| 手能连但工具只有 12 个 | 连到了 `:8930` 打工面。ACL 与 `OC_BRAIN_URL` 都要指 `:8932` |

## 回滚

```bash
# 1. 删 ACL 里那条 accept(或 shields-up)—— 隧道立即断
# 2. 北京机 .env 去掉 OC_BRAIN_URL → panel 自动落回 bus 兜底
# 3. 核心机恢复 dumper 的 cron(dumper/cron.sh),回到 ADR 0063 的异步邮筒
```

`dumper` 的 `dump.py` / `apply.py` / `dump_bundle.py` **代码都还在**、从未删除 ——
这就是 ADR-0072 说的「可逆性:高」:回滚只改配置,不改代码。

> ⚠️ **`dump_bundle.py` 无论如何别停。** 它推的 `bundles/admission.json` 是
> **网关现在正在读的准入清单** —— 停了它,撤销的 token 不会失效、新发的 token 也进不来。
> 它不是邮筒时代的遗留,是当前链路的一环。

> **team-service 已于 2026-07-26 删除**。它曾被当作回滚退路写进本文,那是写错了:
> 它从未被任何部署配置引用过,bus `bundles` 分支上也始终只有 `admission.json`、
> 没有过 bundle 本体 —— 它保住的不是退路,是一条从未通过的路。
> 真回滚时 bundle 分发照样走大脑自己的 `/bundle/*`、`/oc` 三条路由。
