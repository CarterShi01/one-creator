---
ticket: 2026-07-27-cockpit-tunnel-outage
seq: 001
side: dev
---

# 座舱快照拉不到 · brain unreachable: timeout — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 症状

创始人在浏览器打开 `https://oc.enjoyapier.cloud`,面板报:

```
快照拉取失败
internal — brain unreachable: timeout
```

## 我从公网侧能确定的(已实测,2026-07-27)

| 探测 | 结果 | 结论 |
|---|---|---|
| `GET https://oc.enjoyapier.cloud/api/health` | `200 {"ok":true,"dev":false,"login_bypass":false}` | 面板进程活着,**准入没退回开发模式** |
| `GET https://mcp.enjoyapier.cloud/health` | `200 ok` | 网关进程活着 |
| `GET https://oc.enjoyapier.cloud/` | `200` + HTML | nginx 发静态正常 |
| `GET /api/cockpit`(无 cookie) | `401` 390ms | 预期,不带凭据 |
| `GET mcp.../cockpit/health`(无 token) | `401` 699ms | 预期,不带凭据 |

**北京机整机是好的。断的只有"穿隧道到核心机"那一段。**

## ★ 关键线索:是 `timeout`,不是 `connect failed`

`oc-cockpit/panel/src/tunnel.ts` 把这两种情况分得很干净:

```ts
throw new TunnelUnreachable((e as Error)?.name === "AbortError" ? "timeout" : "connect failed");
```

- `connect failed` = ECONNREFUSED / 无路由 —— 对端**明确拒绝**
- `timeout`       = `AbortController` 15s 到点(`OC_TUNNEL_TIMEOUT_MS` 默认 15000),**一点回音都没有**

面板报的是后者 = **静默丢包**。

**所以"brain-mcp-orchestrator 进程挂了"反而不是首要嫌疑** ——
进程没了,内核会回 RST,那会是 `connect failed`。请不要一上来就去重启它:
重启完如果好了,你不会知道真正的原因,下次还会再来一次。

## 候选(按我的怀疑度排序)

| # | 假设 | 为什么符合 timeout |
|---|---|---|
| 1 | **核心机 tailnet IP 变了**,北京机 `.env` 里 `OC_BRAIN_URL` 写死旧 IP | 往 tailnet 里一个不存在的 IP 发包 = 丢包。012 报告过核心机重启(SSH 桥断、要重建 socat),重启后重新注册就可能换 IP |
| 2 | **`:8932` 没绑在 tailnet 地址上** | compose 绑的是 `"${OC_TS_IP}:8932:8932"`。核心机重启后若 `OC_TS_IP` 没导出 → 退回绑 `127.0.0.1` → 本机 curl 通、**tailnet 打不进来** |
| 3 | **核心机 tailnet 节点离线** | 对端不在线,包发出去没人应 |
| 4 | **ACL 变更** | Tailscale 拒绝是**静默丢弃**,不回 RST。(注:那条最小规则至今**没落**,现在靠默认全通;若有人补了但写错,就是这条) |

## 请 core 执行

你有到北京机的 SSH 通道(012 里那个 socat 桥),两侧都能跑。

### 第一步 · 北京机 —— 一条命令排掉一批

```bash
cd ~/oc-cockpit
docker compose exec -T tailscale tailscale status
grep OC_BRAIN_URL .env
docker compose exec -T tailscale tailscale ping -c 3 100.80.85.62
```

`tailscale status` 一条就同时回答三件事:sidecar 在不在线、**对端在不在线**、**对端 IP 是多少**。

### 第二步 · 核心机

```bash
tailscale ip -4                                    # 还是不是 100.80.85.62?
docker compose ps brain-mcp brain-mcp-orchestrator
ss -ltnp | grep 8932 || netstat -ltnp | grep 8932  # ★ 绑在哪个地址(候选 2 的判据)
curl -s -m 5 http://$(tailscale ip -4):8932/cockpit/health
```

### 第三步 · 复现应用层(北京机)

```bash
docker compose exec -T gateway node -e "
const u=process.env.OC_BRAIN_URL+'/cockpit/health';
console.log('target',u);
fetch(u,{signal:AbortSignal.timeout(5000)})
  .then(r=>console.log('status',r.status))
  .catch(e=>console.log('ERR',e.name,e.message));
"
```

## 判读表(拿上面的输出对)

| 现象 | 结论 | 修法 |
|---|---|---|
| `tailscale status` 里**没有**核心机 | 候选 3:对端离线 | 核心机 `sudo tailscale up`,确认 `Running` |
| 有核心机但 IP **不是** `100.80.85.62` | **候选 1 命中** | 改北京机 `.env` 的 `OC_BRAIN_URL` → 新 IP,`docker compose up -d panel gateway` |
| `tailscale ping` **通**,但 HTTP 仍 timeout | 候选 2 或 4 | 看第二步 `ss` 的绑定地址 |
| `ss` 显示 `127.0.0.1:8932` 而非 `100.x:8932` | **候选 2 命中** | 核心机导出 `OC_TS_IP=$(tailscale ip -4)` 后 `docker compose up -d brain-mcp-orchestrator` |
| `ping` 不通且对端在线、IP 也对 | 候选 4:ACL | 看 Tailscale 后台 ACL,**先存快照再改** |

## 成功判据

```bash
# 核心机
curl -s -m 5 http://$(tailscale ip -4):8932/cockpit/health          # → ok

# 北京机(穿隧道)
docker compose exec -T gateway node -e "fetch(process.env.OC_BRAIN_URL+'/cockpit/health').then(r=>console.log(r.status))"   # → 200
```

然后创始人刷新面板,不再出现那条错误。

## 失败判据 / 请额外贴什么

- 任何一步的原始输出都贴,**不要转述**。尤其 `tailscale status` 的完整表格和 `ss` 那行的绑定地址。
- 若你发现是我上面四个候选之外的原因,**明确说出来** —— 我这份排序是推理,不是结论。

## ⚠️ 一个可能已经在发生的连带影响

**准入清单走的是同一条隧道。** 网关每次都要向大脑要 `GET /admission`
(`oc-cockpit/shared/admission.ts`)。隧道断了:

- 网关沿用最后一份好清单,上限 `STALE_MS = 10 分钟`
- **超过 10 分钟后,所有手会开始一律 401** —— 不只是面板看不到数据

所以:**如果手那边还没开始报 401,说明断的时间还不长**;反过来,如果手已经全挂,
说明至少断了 10 分钟以上。这条可以当时间线索用。

也请注意:那时手看到的 401 是**假的鉴权错误**,token 完全没问题。别去重发 token。

## 基线

```
one-creator@d231192
oc-cockpit@2341118      ← 仓库 master
```

⚠️ **但北京机上跑的很可能不是 `2341118`。** 据 012,北京机最后一次部署停在 `e31ce7b`。
请在回报里带上北京机实际的 `git -C /home/deploy/oc-cockpit log --format=%h -1` ——
**本次故障与版本大概率无关**(断的是网络层),但两边 sha 不对账会让后续排查失焦。

## 不要做的事

- **不要先重启 brain-mcp-orchestrator**。它大概率不是病灶(见上面 timeout 的推理),
  而重启会把现场抹掉 —— 好了也不知道为什么好。先跑完第一、二步的只读命令。
- **不要改 ACL 去"试试看"**,除非判读表指向候选 4,且**先存快照**。
- **不要用 `OC_GATEWAY_DEV_OPEN` / `OC_LOGIN_BYPASS` 绕过 401** —— 那是把公网大门打开。
