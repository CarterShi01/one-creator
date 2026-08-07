# gateway — 公网手面网关(隧道另一端)

ADR-0072 的落地件。它是**唯一**一个被允许经隧道触碰私域核心机的进程。

## 它是什么 / 不是什么

- **是**:纯转发。验准入 → 透传身份 → 把请求原样送到隧道另一端的私域 `brain-mcp`。
- **不是**:业务逻辑的家。**不解析 payload、不做投影、不落盘、不缓存正文** ——
  公网机上不该出现私域数据的持久副本。这正是隧道方案比 bus 方案更安全的地方:
  攻陷只能拿到当时穿过去的那些,且每一次都在私域留审计。

零运行时依赖(只用 `node:` 内置),同 `panel/` 的纪律:公网机少一个包就少一片供应链攻击面。

## 路由

| | | |
|---|---|---|
| `POST /mcp` | → `<brain>/mcp` | 手面 MCP,**含 SSE 流式转发** |
| `GET /cockpit/*` | → `<brain>/cockpit/*` | 人面数据(`panel/` 用) |
| `GET /bundle/*` · `/oc` | → `<brain>/bundle/*` · `/oc` | 装备分发(ADR 0055);**`team-service` 由此退役并已删除** |
| `GET /health` | 本机探活 | 免准入,供 doctor / nginx |

上游路径走**白名单**(`/mcp`·`/cockpit/`·`/bundle/`·`/oc`),拒路径穿越与绝对 URL ——
否则网关就成了任意 SSRF 跳板。

## 两件它额外加的事

```
X-OC-Face: public     标记这条来自公网面(私域审计据此区分,本地调用不记)
X-OC-Hand: <name>     透传【手的身份】,而非以网关身份调用
```

第二条是关键:私域按既有 `kernel/boundary/persona.py` 决策 —— **功能对等不打折,且审计能追到
具体哪只手**。客户端的 `authorization` / `cookie` **绝不转给上游**(私域不认它,
带过去只是徒增泄漏面)。

## 配置(全经环境变量,不读文件)

| 变量 | 说明 |
|---|---|
| `OC_BRAIN_URL` | 私域 brain-mcp 根。**本地 `http://127.0.0.1:8932`,生产 `http://<tailnet-ip>:8932`** |
| `OC_GATEWAY_PORT` / `OC_GATEWAY_HOST` | 默认 8790 / 0.0.0.0 |
| `OC_ACCESS_TOKENS` | 明文 token,逗号分隔。**留空 = 开发模式不设防,公网必须设** |
| `OC_HAND_MAP` | `tok:hand-name` 映射,逗号分隔。未映射的 token → `hand-<hash8>`(不回明文) |
| `OC_BRAIN_URL` | 私域 brain-mcp 根。既是转发目标,也是准入清单的来源(`GET /admission`) |
| `OC_GATEWAY_TIMEOUT_MS` | 上游超时,默认 120s |

> ★ **隧道对代码是透明的** —— 本地与生产的唯一差别就是 `OC_BRAIN_URL` 指向哪。
> 所以本地跑通 = 业务逻辑跑通,部署时剩下的只有网络可达性。

## 本地跑通(不需要 tailnet,也不需要真 brain-mcp)

```bash
# 1. 起私域替身(one-creator 仓;只 mock 传输层,业务逻辑全真)
python3 e2e/mock/mock_brain.py --port 8932

# 2. 起网关
cd gateway && npm run build
OC_GATEWAY_PORT=8790 OC_BRAIN_URL=http://127.0.0.1:8932 \
OC_ACCESS_TOKENS=dev-token OC_HAND_MAP=dev-token:cc-mac \
node dist/gateway/src/server.js

# 3. 冒烟(纯函数层)
npm run smoke
```

## 部署形态(ADR 0072 §三 2)

`tailscaled` 以 **userspace-networking 跑在本进程的容器内** —— tailnet 接口只在这个
网络命名空间里,**宿主被入侵 ≠ 拿到 tailnet 访问**。配合 Tailscale ACL
(`tag:public-gw` → 只 `tag:brain:8932`),把"机器级"压到"进程级"。

## 私域不可达时

明确返回 **503 `{"error":"brain unreachable"}`**,不 500、不泄上游地址与栈。
网关自身 `/health` 仍 200(网关活着,只是上游没了)。

这是 ADR-0072 明写接受的代价:**私域不可达 = 公网完全不可用**。
换来的是零冲突、零副本、零契约漂移。
