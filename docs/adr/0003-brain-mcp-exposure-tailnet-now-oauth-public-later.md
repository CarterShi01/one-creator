---
id: "0003"
title: "brain-mcp 暴露与鉴权:现 tailnet-only,OAuth-public 为未来并存的第二模式"
status: accepted
date: 2026-06-10
deciders: [founder, architect]
consulted: [security]
informed: [dev]
tags: [architecture, security, mcp, auth, oauth, tailscale, brain-mcp]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-10 重构会话(brain-mcp 暴露模型 + MCP 鉴权核实)"
trigger: "创始人质疑'MCP 不能强鉴权所以不能上公网'的说法,要求真核实"
supersedes: null
superseded_by: null
depends_on: ["0002"]
related_to: []
kanban: ""
---

# 0003. brain-mcp 暴露与鉴权:现 tailnet-only,OAuth-public 为未来并存的第二模式

> **Y-statement**:在 brain-mcp 已服务化、供漫游 CC 消费的背景下,面对"用网络层鉴权(tailnet)
> 还是应用层鉴权(公网 + OAuth)"的选择——并在**核实纠正了"MCP 没有强鉴权"这一错误前提**之后
> ——我们决定**现在仅 tailnet(网络层鉴权、零公网面)**,**同时把公网 + OAuth 列为未来并存的第二
> 模式**,待出现非 tailnet 客户端(claude.ai connector / 合作方 / 付费)时增量加上。放弃"现在就上
> 公网"(暴露不需要的面)与"tailnet 永久 / MCP 不能鉴权"(错误前提);以达成**当下攻击面最小、维护
> 最省、且不锁死未来**,接受**在 OAuth 模式建好前,claude.ai 网页/桌面 connector 够不到 brain-mcp**。

## Context and Problem Statement

ADR 0002 把 brain-mcp 服务化(streamable-HTTP),供漫游 CC 经网络消费。随之要定**暴露与鉴权模型**。
过程中架构师一度断言"MCP 没有强校验机制,所以不能上公网"——创始人质疑并要求核实。**核实结论是该断言
错误**,本 ADR 把纠正后的事实钉死,并在正确前提上重做决策。

### 已核实的事实(纠正错误前提)

- **MCP-over-HTTP 有一等公民的标准强鉴权 = OAuth 2.1**(规范强制,见 Links):MCP server = OAuth 2.1
  Resource Server;**MUST** 实现 Protected Resource Metadata(RFC 9728)、PKCE、Resource Indicators
  (RFC 8707,把 token 绑死本服务防跨服务盗用);Authorization Server Metadata(RFC 8414)、动态注册
  (RFC 7591);Bearer token 走 Authorization 头、短时 + refresh 轮换、AS 端点强制 HTTPS。
- **传输分流**:规范明确 **stdio "SHOULD NOT" 用 OAuth(从 env 取凭证),HTTP "SHOULD" 遵循**。
- **Claude Code 支持远程鉴权**:`--header "Authorization: Bearer <token>"` 静态 bearer,或完整 OAuth 流
  (server 回 401/403 → `/mcp` 标记 → 浏览器授权)。
- **付费/私有 MCP 正是这么做**:Cloudflare OAuth Provider Library(OAuth 2.1 provider 侧)、Stripe+
  Cloudflare 的 paid-MCP SDK(按工具校验付款)。
- → **tailnet-only 是一种取舍(把鉴权放网络层),不是"MCP 做不到"的限制。**

## Decision Drivers

- **不暴露不需要暴露的面**:大脑(记忆/看板/治理)只需被**你自己的设备**够到,而它们都在 tailnet 上。
- **单人低维护**:公网 + OAuth = 自建/接 OAuth Resource Server + IdP + TLS + token 生命周期,持续加固。
- **不锁死未来**:已知未来可能需要非 tailnet 客户端(尤其 claude.ai connector),方案要能增量演化。

## Considered Options

| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A·仅 tailnet** | 零鉴权代码、零公网面、Tailscale 扛身份 | 非 tailnet 客户端够不到 | 需要外部接入时撞墙 |
| **B·现在就公网 + OAuth** | 任何客户端可达(含 claude.ai) | 现在不需要却背上公网面 + OAuth/IdP/TLS 维护 | 攻击面/维护提前到来 |
| **C·tailnet 现在 + OAuth-public 未来并存(选中)** | 当下面最小、省;未来增量加 OAuth,6 工具不改;两模式可共存 | 需要时才有外部接入(有滞后) | 触发点到来前 claude.ai 用不了 |
| D·公网无鉴权 | 最省事 | **无登录门的 M2M API 裸奔** | 直接否决 |

## Decision Outcome

**选 C**:现在 brain-mcp **仅 tailnet**(`OC_TS_IP` 绑定、零公网面、tailnet 成员 + ACL = 鉴权、无 token);
**公网 + OAuth 作为已规划的第二模式**,在触发点出现时增量加上(两模式并存:服务可继续 tailnet 暴露,
另起一个 OAuth 保护的公网端点)。理由:正确前提下,tailnet 对"只你设备要用的私有大脑"是**面最小、最省**的解。

## Consequences

- **好**:当下零公网面、零鉴权代码、最小攻击面;未来路清晰、非死胡同(加 OAuth Resource Server 即可,工具不变)。
- **坏 / 代价(= 触发点)**:**在 OAuth 模式建好前,claude.ai 网页/桌面 connector 够不到 brain-mcp**
  (它们的服务器不在你 tailnet);要卖工具 / 给合作方 / 托管 agent 用,也都要等 OAuth 模式。
- **后续动作**:
  - 维持 ADR 0002 的 `OC_MCP_TRANSPORT=http` + `OC_TS_IP` tailnet 绑定。
  - **触发条件**(任一出现即启动公网 + OAuth 模式):想从 claude.ai connector 用 brain-mcp;需非 tailnet
    客户端;要对外/付费暴露工具。
  - 届时实现:brain-mcp 变 OAuth 2.1 Resource Server(PRM 端点 + 受众校验 + PKCE),授权服务器用
    Cloudflare Access / Keycloak / Auth0 之一前置;公网端点上 TLS。tailnet 模式保留并存。

## Links

- **MCP 授权规范(已核实)**:[MCP Authorization 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization) · RFC [9728](https://datatracker.ietf.org/doc/html/rfc9728) / [8414](https://datatracker.ietf.org/doc/html/rfc8414) / [7591](https://datatracker.ietf.org/doc/html/rfc7591) / [8707](https://www.rfc-editor.org/rfc/rfc8707.html)
- **Claude Code 远程 MCP 鉴权**:[CC MCP 文档](https://code.claude.com/docs/en/mcp)
- **付费/私有远程 MCP 先例**:[Cloudflare MCP Authorization](https://developers.cloudflare.com/agents/model-context-protocol/authorization/) · Stripe+Cloudflare paid-MCP SDK
- 依赖 ADR:0002(中心移到 CC + Hermes 当 MCP 大脑);实现见 `brain-mcp/`、`docker-compose.yml`(brain-mcp 服务)
- Kanban:（本决策在重构会话直接拍板,无对应卡）
