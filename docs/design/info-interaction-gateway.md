---
doc: design
title: "B线工具枢纽 — 三客户端共指一端点 · L1/L2 · agentgateway · 扁平+前缀"
canon_ref: info-interaction
status: current
adrs: ["0044"]
last_reconciled: "2026-06-24"
---

# B 线工具枢纽(调用型 / 出站工具)

> 子章,母章见 [`info-interaction.md`](info-interaction.md)。
> **B 线 = 脑/手主动调工具**(发飞书、写 Notion、查 DB、搜网页),也承载 A2A/订阅的入站 push(双向)。
> 做法 = **一个 Streamable HTTP `/mcp` 端点聚合多个叶子 MCP server**,三客户端各接这一个。

## 1. 三客户端调研收敛(决定性铁律)

**Hermes(L1)/ CC / Codex 全是 MCP 客户端,都无原生聚合器,都把 gateway 降维成"一个远程 Streamable HTTP URL",都官方支持指向它。**

| 客户端 | 接法 | 传输 |
|---|---|---|
| Hermes | `mcp_servers.<n>.url` + headers/OAuth/mTLS(`tools/mcp_tool.py` 三传输) | stdio/HTTP/SSE。N×M 留给用户 + "smallest useful surface" 过滤 + 信任 catalog |
| Claude Code | `claude mcp add --transport http` | HTTP 为官方推荐;SSE 已弃用 |
| Codex | `codex mcp add --url` | Streamable HTTP 一等公民;**不支持 SSE**;Issue #25750 实证接 gateway |

## 2. 决策分两层(别混)

| 层 | 内容 | 性质 |
|---|---|---|
| **L1(拍定·不变·权威)** | 一个 Streamable HTTP `/mcp` 端点,三客户端各自 `url` 指向它 | 三家官方文档共同证实,N×M→(3+M) |
| **L2(产品·可逆·像 ORM 换库)** | 端点背后具体跑哪个 gateway 实现 | 换它不动任何客户端 |

**硬指标(三客户端反推):gateway 必须说 Streamable HTTP**(Codex 不支持 SSE、CC 弃用 SSE)→ 淘汰一切 SSE-only。

## 3. gateway vs aggregator

- **aggregator = 核心功能**:一个端点聚合多个后端 MCP server,合成统一工具目录(many→one)。
- **gateway = aggregator + 控制面**(鉴权/RBAC/身份传播/路由/可观测)。业界:"aggregator pattern 是 gateway 最主流的内部架构"。
- OC 要**完全体 gateway**(要 RBAC 焊"对外经脑")。

## 4. L2 选定 = agentgateway

`github.com/agentgateway/agentgateway`(Linux 基金会,Rust 单二进制,Apache-2.0)。

**为何(按 OC 命门对打 IBM ContextForge):**

| OC 命门 | agentgateway | ContextForge |
|---|---|---|
| 不锁死 | **Linux 基金会中立治理**(结构性抗弃坑) | IBM 单厂 |
| 小机器(2核7.4G) | **Rust 单二进制,无 DB**(最轻) | Python/FastAPI(单容器+SQLite,也不重但更吃 RAM) |
| as-code | **config 驱动,入 git** | Admin UI + registry DB |
| 范围/债 | 285 open issue | 1202 open issue |
| 分组+UI | **扁平+前缀**(见 §5)+ Admin UI/Playground | Virtual Server 命名分组 + UI(若要 UI 折叠树更原生) |

**分组 = 扁平 + target name 前缀**(`alpha_echo`/`beta_add`),与 **roster v2 的"扁平 profile + 标签分部门"同构**——一套组织哲学打通 team + tools。agentgateway 刻意做"one endpoint, all tools"扁平合并,无层级 namespace;**创始人确认前缀分组够用且对齐 team**,故不取 ContextForge 的 Virtual Server 层级容器(那是第二套范式)。
- 横评剔除:bifrost(真身 LLM 网关)· klavis(YC 商业)· Lunar(治理锁付费墙)· MetaMCP(要自建 namespace)· Smithery(registry 非网关)· mcgravity(已废)。
- "接一个相当于都有"的策展目录(Docker MCP Catalog / Composio Rube)可作枢纽背后的 server 来源。

## 5. 全链路测试(GREEN,可复现)

工件 `external/gateway/agentgateway/`(config + compose + testsrv + smoketest + fullchain_demo)。
2 路 remote MCP backend 聚合成一个 `/mcp` → 客户端枚举 `['alpha_echo','alpha_add','beta_echo','beta_add']`(**两后端聚合 + target name 前缀**)+ 路由正确。覆盖:容器网/host 口 8955/compose/Admin UI :15000;**live Hermes 接入** `hermes mcp test gw`→ Connected/4 工具。
跑法:
```
docker compose -f external/gateway/agentgateway/docker-compose.agentgateway.yml --profile test up -d
```

## 6. 客户端怎么接(L1 不变量)

同一个 `/mcp` 端点,三家原生:
- **Hermes**:`config.yaml` `mcp_servers.gw.url: http://oc-agentgateway:3000/mcp`(+ `tools.include` 收窄)
- **Claude Code**:`claude mcp add --transport http gw http://<host>:8955/mcp`
- **Codex**:`codex mcp add --url http://<host>:8955/mcp`

## 7. 治理 + 安全

- **RBAC 焊"对外发布类工具只放给脑/信息交互官",读类/工具类放给手** —— B 线治理咽喉,把"对外经脑"从自觉变机器强制。
- 端口默认绑 `127.0.0.1`,跨机经 tailscale serve(守 core-exposed-security-zoning);Admin UI 可写,tailnet-only 暴露要心里有数(同 webui)。
