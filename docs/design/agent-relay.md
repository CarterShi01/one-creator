---
doc: design
title: "Agent 中继 — 座舱只做导航与讲解,一切「问 OC / 让 OC 干活」经 MCP 路由到后台 Hermes"
status: current
summary: "Action Chat 经 Panel→Brain relay 到固定 oc-cockpit Hermes backend。Gateway /events 实际是一次性消费 SSE queue且无 cursor；Brain 是唯一消费者，以有界 journal 分配单调 seq/cursor供 Panel 轮询和浏览器重放。approval/clarify/steer/queue 复用 Hermes 原生原语，Panel 只把 MCP 轮询投成浏览器 SSE。"
canon: agent-relay
last_reconciled: "2026-08-13"
---

# Agent 中继(Agent Relay)

> 🟢 **current — 浏览器契约、Brain journal、固定 profile backend 与原生交互控制均已测试。**
>
> 契约以部署的 `gateway/platforms/api_server.py` 为事实，旧客户端/RFC 只作目标参考。
> 2026-08-13 核对发现旧文把一次性 SSE queue 误写成 cursor JSON，并写错审批路径；现已由 Brain
> 单消费者 journal 和 focused adapter patch 修正。Gateway 不可达时仍必须明说，不得降级成本地假答。

## 0. 总原则(创始人 2026-08-03)

> **oc-cockpit 只负责页面导航与讲解各个页面**(允许直调后台确定性读写 API)。
> **其余所有 action 与 bot、用户所有想问 OC 的问题,都经 MCP 路由到后台 Hermes ——
> 因为后台拥有一切数据。**
> **chat 的 run 交互体感与现在的 hermes-webui chat 一样**(多轮、工具、审批、澄清);
> **差别只在:webui 是本地实现,这里是 remote 经 Gateway API。**

这条原则推翻了 [`docs/briefs/action-plane-draft-design.md`](../briefs/action-plane-draft-design.md) 的两处旧结论,见 §7。

### 0.1 为什么这条原则是对的

**后台拥有一切数据,而座舱拥有的是一张投影。** 座舱的 `snapshot` 是 60s 缓存的
metadata-only 读模型 —— 它足够回答「现在有什么、在哪」,但**不足以回答任何需要正文、
需要跨源综合、需要执行的问题**。让 panel 侧自建一个编排器去回答那类问题,等于拿投影
冒充真相,而且永远追不上后台通过 Brain typed tools 按需读取和综合业务真相的能力。

**能力面对比不是强弱,是有没有:**

| | 有手(执行) | 有眼(全图) |
|---|---|---|
| 固定 oc-cockpit Hermes | ✅ 白名单 Brain MCP · 原生 clarify/approval | 经 brain-mcp MCP 读写 OC 的图 |
| panel 自建编排器 | ❌ 一个都没有 | ✅ 但只有 metadata 投影 |

所以正解不是「在 panel 侧把编排器做厚」,是**把问题送到后台去,把答案流回来**。

---

## 1. 三跳架构

```text
浏览器 ──────SSE──────▶ panel ──────MCP callTool──────▶ brain-mcp ──────HTTP /v1──────▶ Hermes Gateway
        /api/agent/*            /mcp (agent_run_*)                 :8643            (hermes-cockpit 容器)
```

**每一跳存在的理由**,少一跳都不成立:

| 跳 | 为什么不能省 |
|---|---|
| 浏览器 → panel | 公网面。principal 鉴权、partner 拒绝、配额、审计回执都在这层 |
| panel → brain-mcp | **`:8643` 不发布端口**,只在 `hermes-net` 内网可达。panel 在公网机上,**物理够不到 Gateway** |
| brain-mcp → Gateway | brain-mcp 与固定 `hermes-cockpit` profile 进程同在 `hermes-net`,是唯一上游消费者 |

### 1.1 为什么 brain-mcp 这次要开一个 HTTP client

ADR 0033 的纪律是「Hermes 的 **`kanban_db` 事务面**必须进程内直调,不走 CLI/HTTP」——
那条讲的是**事务与 run-id 语义**,不是「brain-mcp 一律不许发 HTTP」。

Gateway `/v1` 本来就是一个**远程 HTTP API**(上游自己的客户端 `runner_client.py` 也是 HTTP)。
把它硬做成进程内没有意义,也做不到。所以:

- **新增** `brain-mcp/domains/agent/gateway_client.py` —— 只对 Gateway,**不碰任何 `hermes_cli` 符号**
- 反腐层纪律照旧:全 OC 只有这一个文件认识 `/v1` 的 URL 形状,上游改路由只修这一处
- 加固逐条照抄上游 `runner_client.py`:**禁跟随重定向**(防 Bearer 泄给第三方 host)、
  scheme 白名单、超时、非 JSON/非 object 一律报错

---

## 2. `/v1` 契约(来自上游真实客户端,不是猜的)

真相源是部署的 `gateway/platforms/api_server.py` 和受管
`infra/build/patches/0001-api-server-run-interactions.patch`。旧版 `runner_client.py`/RFC 只能作目标参考，
不能盖过真实路由与 transport 行为。

### 2.1 端点

| 方法 | 路径 | body | 用途 |
|---|---|---|---|
| POST | `/v1/runs` | `{session_id, input, instructions?, conversation_history?, previous_response_id?, toolsets?}` | 起一次 run(★ 正文键是 `input`) |
| GET | `/v1/runs/{id}/events` | — | **一次性消费 SSE queue；上游无 cursor/replay** |
| GET | `/v1/runs/{id}` | — | run 状态(重连用) |
| POST | `/v1/runs/{id}/stop` | `{}` | 中断 |
| POST | `/v1/runs/{id}/approval` | `{choice}` | 审批（run/session FIFO，上游无 approval_id 路径段） |
| POST | `/v1/runs/{id}/clarifications/{clarify_id}/respond` | `{response}` | 澄清 |
| POST | `/v1/runs/{id}/messages` | `{message, mode}` | **插话/排队**(`mode: steer\|queue`) |

> **正文字段是 `input`**(`brain-mcp/domains/agent/gateway_client.py:196`)。
> MCP 面朝上仍叫 `message` —— 那是 UI 的意图词,到 HTTP 这一跳才改名。
> **两边刻意不统一**:上游改字段名时只需动一处适配,不用穿透整条链路。
> 起 run 返回 `{"run_id": …, "status": "started"}`,`started` 在 `RUN_STATUS` 闭集里 ——
> **闭集必须装下实际会出现的值**,漏一个就会把正常状态判成 `unknown`。

鉴权:`Authorization: Bearer $API_SERVER_KEY`。API Server 非 loopback 启动时要求非空 key；
生产部署必须注入非空值。当前上游有鉴权保护的 `GET /v1/capabilities`，可发现静态端点/feature；但它
不能证明 profile、MCP、审批回路已经正确物化，部署仍须打真实 run 验收。

> clarify/respond 与 messages 端点由受管薄 patch 接到上游已经存在的 `tools.clarify_gateway`、
> `AIAgent.steer()` 和同 agent follow-up loop；没有在 Brain 复制状态机。

> `profile` / `provider` / `model` / `workspace` / `attachments` 不是当前 `/v1/runs` 的有效运行时切换
> 参数；把它们塞进 body 不会产生对应能力。身份与登录态由独立 `hermes-cockpit` 进程固定，toolsets 只能
> 在 profile 的 `platform_toolsets.api_server` ceiling 内收窄。附件/多模态应走专门 upload/content-part
> 契约，不能用被忽略字段假装支持。

### 2.2 事件封套（上游内容保真，Brain 补 transport 元数据）

```json
{ "event_id": "run_123:42", "seq": 42, "run_id": "run_123",
  "session_id": "…", "type": "tool.updated",
  "created_at": 1778750000.0, "terminal": false, "payload": {} }
```

- Gateway 事件内容与 type 保真；Brain journal 分配 per-run 单调 `seq` 和稳定
  `event_id = run_id:seq`，cursor 是最后已见 `seq`
- 重放**至少一次** → 消费方按 `run_id+seq` 去重(**panel 与 web 各去一次重**)
- 终态 run 可重放它的 `done` / `error`

### 2.3 事件家族(闭集)

**RFC 家族**(`hermes-run-adapter-contract.md`):
`run.started` · `status` · `token.delta` · `reasoning.delta` · `reasoning.done` · `progress` ·
`tool.started` · `tool.updated` · `tool.done` · `approval.requested` · `approval.resolved` ·
`clarify.requested` · `clarify.resolved` · `title.updated` · `usage.updated` · `usage.final` ·
`error` · `done`

**实际部署的 Gateway 还会发另一组名字**:
`message.delta` · `reasoning.available` · `run.completed` · `run.failed` ·
`run.cancelled` / `run.canceled` · `message.raw` · `tool.completed`。

两组**都在** `brain-mcp/domains/agent/gateway_events.py::KNOWN_TYPES` 里。
这不是"发明第二套词汇" —— **闭集必须装下实际会出现的全部值**,否则合法事件被判成未知。
只认 RFC 那组的后果很具体:后台真跑完了,浏览器答案区却是空的。

**认不出的 type 一律原样透传但标 `unknown: true`,不丢弃** —— 上游加事件时座舱不该静默变瞎;
但也不能假装认识。

### 2.4 run 状态(闭集)

`queued` · `running` · `awaiting_approval` · `awaiting_clarify` · `paused` ·
`cancelling` · `cancelled` · `failed` · `completed` · `expired`

---

## 3. 一次性 Gateway SSE → Brain journal → Browser SSE

**真实 Gateway 是一次性消费的 SSE queue。**它没有 cursor，连接关闭后还会删除 stream；如果 Panel 每
250ms 重新 GET，不但 `urllib.read()` 会阻塞到整轮结束，多客户端还会争抢同一个 queue。Brain 因此在
`start_run` 后立即启动每 run 一个后台 reader，成为唯一 SSE 消费者，并写入有界进程内 journal。

| 段 | 形态 | 理由 |
|---|---|---|
| Gateway → brain-mcp | 单连接 SSE | 只有 Brain reader 消费一次性 queue |
| Brain journal | `seq` 单调、有界、终态 TTL | 给页面刷新/多浏览器重放；cursor=最后已见 seq |
| brain-mcp → panel | cursor 轮询(**MCP tool**) | MCP 请求/响应，立即读 journal |
| panel → 浏览器 | **SSE** | 体感要对齐 webui;浏览器这一跳必须是推 |

轮询只发生在 **panel ↔ Brain journal**,同 tailnet 内、毫秒级。间隔取 **250ms**(体感接近流式,
且远低于 Gateway 自身的 token 产出速率)。

> journal 当前是 Brain 进程级 replay（终态保留一小时），不是业务 authority。Brain 重启时可对尚未被
> 消费的上游 stream 重新订阅，但已经消费的历史不会伪装成持久真相。不要把 `agent_run_observe` 做成 MCP
> 长连接 —— FastMCP 的 tool 是
> 请求/响应语义,硬做会得到一个「看起来像流、实际会超时」的东西。轮询是**诚实**的选择。

---

## 4. MCP 工具面(brain-mcp)

| 工具 | 参数 | 说明 |
|---|---|---|
| `agent_run_start` | `message, session_id?, workspace?` | 起 run；身份固定在独立 profile backend |
| `agent_run_observe` | `run_id, cursor?` | 拉事件(cursor 透传) |
| `agent_run_status` | `run_id` | 重连用 |
| `agent_run_cancel` | `run_id` | 中断 |
| `agent_run_approve` | `run_id, approval_id, choice` | choice 必须属于该次 `approval.requested` 提供的集合 |
| `agent_run_clarify` | `run_id, clarify_id, response` | |
| `agent_run_message` | `run_id, message, mode` | `mode ∈ steer\|queue` |

### 4.1 闸门

`AGENT_INTENTS` 是**人触发的后台通天窗**,不进任何自动 Bot 工具箱。两个人类入口共享它:

- oc-cockpit Action tab bot:浏览器经 panel 调 `agent_run_*`。
- CLI `/brain <自然语言>`:手经 brain-mcp 调同一组 `agent_run_*`,但不保存 L2 chat session。

这条变化不改变 `/next`:runner 上浮的 pending HITL 仍先落 Kanban,再由 `/next` / cockpit 读
`work_pending` 并写 `work_respond`。`/brain` 只处理自己刚起的临时 run,不扫 board、不自建 pending 协议。

安全边界仍是:这个面只给人;Gateway 不可达时明说不可达,
不得降级成本地假答。

### 4.2 审批与澄清选项保真

上游 `approval.requested` 提供 `choices`，`clarify.requested` 可以提供 N 个业务候选项、input mode 和
自由文本。**Action Tab 与 WebUI 同构：上游给什么就显示并回传什么。** Panel/Brain 校验 token/ID
形状与 principal 边界，不另做 Cockpit 私有收窄；Gateway 持有 pending prompt 并最终验证选择语义。

当前实现完整显示 Gateway 提供的 `once | session | always | deny`，并保留 clarify 的 N 个 choices、Other、
自由文本和 input mode。Panel/Brain 做安全 token 与所有权句柄校验，Gateway 持有 pending queue 并作最终
语义校验。

---

## 5. 座舱侧保留什么

| 能力 | 归属 | 理由 |
|---|---|---|
| 页面导航(`ui.navigate` / `select-object` / `apply-filter` / `reveal-evidence`) | **留 panel** | 根本不出浏览器,送去后台是纯延迟 |
| 讲解各个页面(语义目录 25 概念卡 + 14 面卡) | **留 panel** | 静态知识,秒级,不需要后台 |
| 确定性读(snapshot / card detail / cron 列表) | **留 panel 直连 brain-mcp** | 已有,60s 缓存,不动 |
| A 原生确定性写 | **留 panel 直连 brain-mcp** | 人已经做完判断，不强迫增加模型延迟 |
| B 对话读/写 | **→ 固定 oc-cockpit Gateway** | 只调 Brain MCP allow-list；写前原生 approval |
| 治理/部署/外发 | **显式专职 profile** | 不在 oc-cockpit allow-list |

**判据一句话:「这次点击,人是否已经做完判断?」** 做完了 → 直连 authority;没做完 → 送后台。

---

## 6. 降级:不可达就说不可达

Gateway 这条路有四种失败,**每种都要能被区分**,不能都糊成「出错了」:

| 失败 | 症状 | 前端必须显示 |
|---|---|---|
| 未配置 | `OC_HERMES_GATEWAY_URL` 空 | 「后台运行时未接入」(现状) |
| key 空 / 无效 | 401 | 「后台拒绝鉴权 —— API_SERVER_KEY 未配」 |
| 网络不通 | 连接失败 | 「够不到后台运行时」 |
| run 失败 | `error` 事件 | 上游的 `safe_message` 原文 |

**绝不允许**:够不到后台时用 panel 本地模型编一个答案。那是拿投影冒充真相,
正是 [`CLAUDE.md`](../../CLAUDE.md) 里「不拿旧值冒充现状」那条纪律的同型违反。

---

## 7. 对旧事实的修正

| 位置 | 原文 | 现状 |
|---|---|---|
| 旧 §3 | 「Gateway events 是 cursor JSON 轮询」 | **作废** —— 真实实现是一次性 SSE queue；cursor 由 Brain journal 提供 |
| 旧审批路径 | `/approvals/{approval_id}/respond` | **作废** —— 真实端点是 `/approval`，按 run/session FIFO |
| §5.10 clarify / steer 两行 🔴 | 「`/v1` 路由表只有 approval/stop」 | 已由受管薄 patch 接上原生 clarify/steer/queue |
| §5.10「唯一差别是后台链路」 | 暗示能力面也要对齐 | run 交互按 Gateway/WebUI 同构，A/B authority 边界见专门设计 |
| §6 分工表「运行时 panel / Hermes」 | 两个面不同运行时 | **再修正(2026-08-13)**:A 原生控制与 B Action Chat 是独立入口；B 也可在逐次 HITL 后调用开放闭集中的 Brain typed mutation，见 `cockpit-operations-hermes-backend.md` |

`/v1/capabilities` 在当前上游实际存在，但能力声明不等于端到端可用；部署验收仍以真实 run、真实工具、
真实审批/clarify 往返为准。

---

## 8. 落地顺序

1. **固定 backend** —— `hermes-cockpit` 以进程级 `HERMES_HOME=.../profiles/oc-cockpit` + `gateway run` 常驻
2. **brain-mcp 中继** —— 单消费者 SSE journal + 控制端点反腐层 + selftests
3. **panel 中继** —— `/api/agent/*` + journal 轮询→浏览器 SSE + principal 闸
4. **AgentChat 前端** —— 流式/工具卡/审批卡/N 选项 clarify/composer/session/断线续传
5. **业务能力** —— roster 精确 allow-list + profile-local 原生写审批插件

离线契约测试守形状，真实部署用 live run 守 transport/profile/MCP/approval 的组合事实。

---

## 相关

- [`docs/briefs/action-plane-draft-design.md`](../briefs/action-plane-draft-design.md) — 行动面(本章修正它的 §5.10 / §6 / §9)
- [`docs/briefs/opc-cockpit-draft-design.md`](../briefs/opc-cockpit-draft-design.md) — 座舱被动面
- `infra/build/patches/0001-api-server-run-interactions.patch` — 缺失 API 适配的受管上游 patch
- `cockpit/docs/AGENT-CHAT-PARITY.md` — WebUI/Action Chat 能力账本
