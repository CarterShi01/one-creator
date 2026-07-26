# DEPLOY — 部署就两句话

> ADR-0072 落地形态:跨域主路 = **tailnet 隧道直连**(不是 bus 邮筒)。
> 完整步骤 / ACL / 排障 / 回滚见私域仓 `one-creator` 的
> `docs/tunnel-gateway-deployment-runbook.md`(Part A 核心机 · Part B 北京机)。
> **本文是那份 runbook 的"贴了就能跑"版**。

## ⚠️ 动手前先做一件事

**存一份当前 Tailscale ACL 快照。** 现在 brain-mcp 是靠 tailnet IP 直连的,
ACL 从默认全通改成显式白名单**可能切断现有的手**。存下来 = 出问题能一键贴回去。

---

## 第一句 · 核心机(私域大脑机)

```bash
cd ~/one-creator && git pull && docker compose up -d brain-mcp && \
  python3 brain-mcp/serve/cockpit_routes.py && \
  python3 brain-mcp/gate/audit.py && \
  python3 brain-mcp/intent/control/declare_api.py && \
  sudo tailscale up --advertise-tags=tag:brain && tailscale ip -4
```

跑完你会拿到一个 `100.x.x.x` —— **记下它**,第二句要用。

然后去 Tailscale 后台 Access Controls,在 `tagOwners` 登记两个 tag,并加**这一条**:

```jsonc
{ "action": "accept", "src": ["tag:public-gw"], "dst": ["tag:brain:8932"] }
```

> 只开 `:8932` 一个端口。网关进了 tailnet 也看不到 webui / silverbullet / 别的机器。

---

## 第二句 · 北京机(公网网关机)

先把 `.env` 里这一行改成上面记下的地址:

```bash
OC_BRAIN_URL=http://100.x.x.x:8932
```

然后:

```bash
cd ~/oc-cockpit && git pull && \
  (cd gateway && npm ci && npm run build) && \
  (cd panel && npm ci && npm run build) && \
  (cd web && npm ci && npm run build) && \
  docker compose up -d
```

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

---

## `.env` 全清单(北京机)

```bash
OC_BRAIN_URL=http://100.x.x.x:8932        # ★ 核心机 tailnet IP,唯一必改项
OC_GATEWAY_PORT=8790
OC_PANEL_PORT=8787
OC_ACCESS_TOKENS=<私域 admission.py generate 的明文,逗号分隔>
OC_HAND_MAP=<tok1>:cc-mac,<tok2>:codex-win   # 不配也能跑,只是审计里看不到人话名字
OC_FALLBACK_BUS=1                          # 隧道断时落回 bus 兜底,建议开
OC_BUS_DIR=/srv/oc-cockpit-bus
OC_LOGIN_USER=<面板登录名>
OC_LOGIN_PASSWORD=<面板登录密码>
# ⚠️ 公网部署**不要**设 OC_LOGIN_BYPASS
```

> ★ `OC_BRAIN_URL` 是本地与生产的**唯一**差别。本地开发时它指
> `http://127.0.0.1:8932`(mock brain),生产指 tailnet IP —— 隧道对代码完全透明。

---

## 出问题看这里

| 症状 | 多半是 |
|---|---|
| `/health` 200 但 `/cockpit/*` 全 503 | ACL 没放行,或 `OC_BRAIN_URL` 的 IP 不对 |
| 全部 401 | `OC_ACCESS_TOKENS` 没配,或与私域 `admission.py` 清单对不上 |
| 面板有数据但很旧 | 隧道断了在吃 bus 兜底,查网关日志的 `brain unreachable` |
| 手能连但工具只有 12 个 | 连到 `:8930` 打工面了,ACL 与 `OC_BRAIN_URL` 都要指 `:8932` |

## 回滚(隧道方案可逆性设计成高)

```bash
# 1. 删 ACL 里那条 accept(或 sudo tailscale set --shields-up)—— 隧道立即断
# 2. 北京机 .env 去掉 OC_BRAIN_URL → panel 自动落回 bus 兜底
# 3. 核心机恢复 dumper 的 cron → 回到 ADR 0063 的异步邮筒
```

`dumper` 的 `dump.py`/`apply.py`/`dump_bundle.py` **代码都还在、从未删除**,回滚只改配置不改代码。

> ⚠️ **`dumper/cron.sh` 里的 `dump_bundle.py` 无论如何都别停。**
> 它推的 `bundles/admission.json` 是**网关现在正在读的准入清单** —— 停了它,
> 撤销的 token 不会失效、新发的 token 也进不来。它不是"邮筒时代的遗留",是当前链路的一环。

> **team-service 已于 2026-07-26 删除**(ADR-0072)。它曾被写成"服务二"负责 bundle 分发,
> 但大脑自己的 `/bundle/*`、`/oc` 路由经网关直接可达,它从未被任何部署配置引用过,
> 且 bus `bundles` 分支上从来只有 `admission.json`、没有过 bundle 本体 —— 删它不影响回滚。

---

## 本地跑通(不需要 tailnet,也不需要真 brain-mcp)

开发机 Python 3.8 装不了 mcp SDK,故用**只 mock 传输层、业务逻辑全真**的替身:

```bash
# 1. 私域替身(one-creator 仓)
python3 e2e/mock/mock_brain.py --port 8932

# 2. 网关
cd gateway && OC_GATEWAY_PORT=8790 OC_BRAIN_URL=http://127.0.0.1:8932 \
  OC_ACCESS_TOKENS=dev-token OC_HAND_MAP=dev-token:cc-mac node dist/gateway/src/server.js

# 3. 面板服务
cd panel && OC_PANEL_PORT=8787 OC_BRAIN_URL=http://127.0.0.1:8932 \
  OC_LOGIN_BYPASS=1 node dist/panel/src/server.js
```
