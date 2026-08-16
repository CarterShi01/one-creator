# external/gateway/ — B 线工具枢纽(ADR-0044)

> OC 外部交互三角色之一。三角色见 [`docs/briefs/info-interaction-draft-design.md`](../../docs/briefs/info-interaction-draft-design.md):
> **3a 感知连接器**(`external/connectors/`,A 线入站事件)· **3b 工具枢纽**(本目录,B 线出站工具)· **3c 工具叶子**(`external/mcp/`,枢纽背后的 MCP server)。

## 这是什么

**B 线 = 出站工具面**:脑/手主动调工具(发飞书、写 Notion、查 DB、搜网页),也承载 A2A/订阅的入站 push(双向)。
做法 = **一个 Streamable HTTP `/mcp` 端点聚合多个叶子 MCP server**,三客户端(Hermes L1 / CC / Codex L2)各接这一个端点 → N×M 集成爆炸收敛成 **(3+M)**。

选型 = **agentgateway**(`ghcr.io/agentgateway/agentgateway`,Linux 基金会,Rust 单二进制 125MB,Apache-2.0)。
分组 = **扁平 + target name 前缀**(`alpha_echo` / `beta_add`),与 roster v2 的"扁平 profile + 标签分部门"**同构**(一套组织哲学打通 team + tools)。
选型与对打(vs IBM ContextForge)见 ADR-0044 / `docs/briefs/info-interaction-draft-design.md` §8。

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

### ⚠️ 部署纪律:只从 master worktree 起(防漂移)

agentgateway 必须从 **master(`workspace/one-creator`)的 compose** 起,**别从 feature worktree**(如 `one-creator-work`)。否则它挂那个 worktree 的 `config.yaml`,你在 master 改 config-as-code **不生效**(2026-07-01 踩过:agentgateway 挂在 `one-creator-work` 导致新路由 404、排障半天)。
- **查它挂哪个 worktree**:`docker inspect oc-agentgateway --format '{{range .Mounts}}{{.Source}}{{"\n"}}{{end}}' | grep config`
- **修漂移**:`docker rm -f oc-agentgateway` + 从 master compose `up -d agentgateway`(只重建它,不碰别 worktree 的脏改动)。
- 通用:配置改了不生效,先 `docker inspect` 看容器挂的是哪个 worktree,别假设 = master。

## 加一个真叶子(config-as-code,★不手改 config.yaml)

`config.yaml` 是**生成物** —— `gen-gateway-config.py` 从 `team/core/roster.yaml` + `resources.yaml` 生成(ADR-0047:每 profile 一条 `/<profile>/mcp` 路由 = 其 bound leaf MCP 子集,per-consumer 收窄防工具铺平)。**手改 config.yaml 会被下次重生成覆盖**。改真相源 + 重生成:

**A. 本机叶子(hermes-net 容器,如 lark)—— 零基建:**
1. `resources.yaml` 登记:`kind: mcp` / `transport: http` / 非 `substrate` / `endpoint: http://oc-<svc>:<port>/mcp`
2. `roster.yaml` bind 给消费 role:`bind: - {mcp: <name>}`
3. `python3 external/gateway/agentgateway/gen-gateway-config.py --out external/gateway/agentgateway/config.yaml` → 重启 agentgateway

**B. 跨机叶子(另一台机上的 MCP,如 L3 私域 Dify)—— 多一次性一条桥:**
- compose 里加 `l3-bridge`(`network_mode: host` + socat,借宿主 tailscale 直达远程机)——**一台远程机一条、该机全部 MCP 共享**,不是每 MCP 一条;远程机真 IP 走 gitignored `.env` 的 `L3_HOST_IP`(见 `docker-compose.agentgateway.yml` + `.env.example`)。
- 之后 `endpoint` 用经桥的 `http://172.18.0.1:2280/mcp/server/<code>/mcp`,其余同 A。
- **完整实例**(建 Dify app → 发布 MCP `POST /apps/<id>/server` 拿 server_code → 桥 → 登记 → 绑 → regen → 端到端验证)见 [`docs/l3-host-tailnet-onboarding-runbook.md`](../../docs/l3-host-tailnet-onboarding-runbook.md) §7。

**只有 OC 独有逻辑才自写 MCP 叶子**(放 `external/mcp/`);多数 SaaS 社区已有 server,登记启用即可。

## 客户端怎么接(三客户端,L1 不变量)

同一个 `/mcp` 端点,三家原生支持(都是 MCP 客户端,只接一个远程 URL):
- **Hermes**:`config.yaml` `mcp_servers.gw.url: http://oc-agentgateway:3000/mcp`(+ `tools.include` 收窄)
- **Claude Code**:`claude mcp add --transport http gw http://<host>:8955/mcp`
- **Codex**:`codex mcp add --url http://<host>:8955/mcp`

## 安全

- 端口默认绑 `127.0.0.1`(host loopback),不公网。要给 CC/Codex 跨机用 → 经 tailscale serve / tailnet IP 暴露(守 core-exposed-security-zoning:核心机私域)。
- Admin UI 绑 `0.0.0.0:15000`(容器内)→ host 映射 `127.0.0.1:15000`;远程访问同样走 tailnet,别公网。
- B 线治理:RBAC 焊"对外发布类工具只放给脑/信息交互官"——待写 policy(下一步)。
