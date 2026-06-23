# external/gateway/ — B 线工具枢纽(ADR-0044)

> OC 外部交互三角色之一。三角色见 [`docs/design/info-interaction.md`](../../docs/design/info-interaction.md):
> **3a 感知连接器**(`external/connectors/`,A 线入站事件)· **3b 工具枢纽**(本目录,B 线出站工具)· **3c 工具叶子**(`external/mcp/`,枢纽背后的 MCP server)。

## 这是什么

**B 线 = 出站工具面**:脑/手主动调工具(发飞书、写 Notion、查 DB、搜网页),也承载 A2A/订阅的入站 push(双向)。
做法 = **一个 Streamable HTTP `/mcp` 端点聚合多个叶子 MCP server**,三客户端(Hermes L1 / CC / Codex L2)各接这一个端点 → N×M 集成爆炸收敛成 **(3+M)**。

选型 = **agentgateway**(`ghcr.io/agentgateway/agentgateway`,Linux 基金会,Rust 单二进制 125MB,Apache-2.0)。
分组 = **扁平 + target name 前缀**(`alpha_echo` / `beta_add`),与 roster v2 的"扁平 profile + 标签分部门"**同构**(一套组织哲学打通 team + tools)。
选型与对打(vs IBM ContextForge)见 ADR-0044 / `docs/design/info-interaction.md` §8。

## 已验证(2026-06-23 全链路冒烟 GREEN)

2 路测试后端(testsrv.py,各含 echo/add)→ agentgateway 聚合 → 客户端枚举/调用:

```
✅ 连上 /mcp
聚合工具: ['alpha_echo','alpha_add','beta_echo','beta_add']   ← 两后端聚合 + 前缀分组
调用 alpha_echo → '[alpha] echo: ...'   ← 正确路由到 alpha 后端
调用 beta_add   → 7                      ← 正确路由到 beta 后端
```

验证覆盖:① 容器网内客户端(`oc-agentgateway:3000`)② host 映射口(`127.0.0.1:8955`,模拟 CC/Codex 从宿主连)③ compose 路径 ④ Admin UI `:15000/ui` = 200。
gateway 请求日志含 `mcp.target=alpha gen_ai.tool.name=echo` —— 路由 + 可观测都在。

## 怎么跑

```bash
# 仅枢纽(生产:config.yaml 的 targets 换成真叶子)
docker compose -f external/gateway/agentgateway/docker-compose.agentgateway.yml up -d

# 带 2 路测试后端(冒烟)
docker compose -f external/gateway/agentgateway/docker-compose.agentgateway.yml --profile test up -d

# 全链路冒烟
docker run --rm --network one-creator_hermes-net --entrypoint /opt/hermes/.venv/bin/python \
  -v "$PWD/external/gateway/agentgateway/smoketest_client.py:/c.py:ro" one-creator/hermes-agent:cc /c.py
```

- **MCP 数据面**:`127.0.0.1:8955` → `/mcp`(三客户端共指)
- **Admin UI / Playground**:`127.0.0.1:15000/ui`(可视化看聚合的 server/工具、交互测 MCP)

## 加一个真叶子(= 加集成的常态:配置,不写码)

编辑 `agentgateway/config.yaml` 的 `targets`,加一行指向叶子 MCP server(社区/官方的从目录拉、自托管;OC 自写的如 recall 用 FastMCP):

```yaml
          - name: lark              # → 工具变成 lark_*(飞书文档/日历;消息走原生 adapter 不在这)
            mcp: { host: http://oc-lark-mcp:3000/mcp }
```

**只有 OC 独有逻辑才自写 MCP 叶子**(放 `external/mcp/`);多数 SaaS 社区已有 server,配置启用即可。

## 客户端怎么接(三客户端,L1 不变量)

同一个 `/mcp` 端点,三家原生支持(都是 MCP 客户端,只接一个远程 URL):
- **Hermes**:`config.yaml` `mcp_servers.gw.url: http://oc-agentgateway:3000/mcp`(+ `tools.include` 收窄)
- **Claude Code**:`claude mcp add --transport http gw http://<host>:8955/mcp`
- **Codex**:`codex mcp add --url http://<host>:8955/mcp`

## 安全

- 端口默认绑 `127.0.0.1`(host loopback),不公网。要给 CC/Codex 跨机用 → 经 tailscale serve / tailnet IP 暴露(守 core-exposed-security-zoning:核心机私域)。
- Admin UI 绑 `0.0.0.0:15000`(容器内)→ host 映射 `127.0.0.1:15000`;远程访问同样走 tailnet,别公网。
- B 线治理:RBAC 焊"对外发布类工具只放给脑/信息交互官"——待写 policy(下一步)。
