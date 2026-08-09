---
doc: design
title: "Agent 中继 — 座舱只做导航与讲解,一切「问 OC / 让 OC 干活」经 MCP 路由到后台 Hermes"
status: draft
summary: "确立总原则:oc-cockpit 只负责页面导航与讲解(可直调确定性后台读写),其余全部 action 与 bot 经 brain-mcp 的 MCP 面路由到 Hermes Gateway /v1。chat 体感对齐 hermes-webui(流式 token、工具卡、审批卡、澄清卡、中断/插话/排队、断线续传),差别只在 local vs remote-over-gateway。三跳:browser ←SSE← panel ←MCP← brain-mcp ←HTTP /v1← Gateway。事件词汇原样透传不发明第二套;Gateway 本身是 cursor 轮询而非 SSE,轮询→SSE 的转换落在 panel。"
canon: agent-relay
adrs: ["0011", "0033", "0034", "0062", "0072", "0079", "0082", "0088"]
last_reconciled: "2026-08-08"
---

# Agent 中继(Agent Relay)

> 🟡 **draft — MCP 层已实测跑通,浏览器那一跳待验。**
>
> ⚠️ 本节原文写「发出至今没有 core 回报」,**那句已作废**(2026-08-03 更正):核心机在
> [`../handoff/2026-08-03-agent-relay-deploy/002-core-report.md`](../handoff/2026-08-03-agent-relay-deploy/002-core-report.md)
> §A4+§B3 已交付真 run 证据 —— `agent_run_start → run_id` → `agent_run_observe →
> message.delta / reasoning.available / run.completed, status=completed`,
> 即 brain-mcp → Gateway → Hermes 全程跑完并流回。它同时纠正了本章两个错误假设:
> **端口是 8643**(8642 被 info-interaction-officer gateway 占用)、
> **起 run 的字段是 `input`** 不是 `message`。
>
> **仍未验的两条**:① 没有任何一次 run 调起过工具(排除「被短路」用);
> ② panel→浏览器那一跳没有登录态证据(e2e 走 mock brain,证不了)。
> 复验用 `tools/verify_agent_relay_live.py`;进度见
> [`../handoff/2026-08-01-hermes-gateway-probe/003-dev-brief.md`](../handoff/2026-08-01-hermes-gateway-probe/003-dev-brief.md)。
>
> 本章的 `/v1` 契约来自 hermes-webui 的**真实客户端**(`api/runner_client.py`)与
> `hermes-run-adapter-contract.md` RFC,不是猜的。
> **实现必须在 Gateway 不可达时明说不可达,不得降级成本地假答。**

## 0. 总原则(创始人 2026-08-03)

> **oc-cockpit 只负责页面导航与讲解各个页面**(允许直调后台确定性读写 API)。
> **其余所有 action 与 bot、用户所有想问 OC 的问题,都经 MCP 路由到后台 Hermes ——
> 因为后台拥有一切数据。**
> **chat 体感与现在的 hermes-webui chat 一样**(文件读写、多轮、工具、审批);
> **差别只在:webui 是本地实现,这里是 remote 经 Gateway API。**

这条原则推翻了 [`action-plane.md`](action-plane.md) 的两处旧结论,见 §7。

### 0.1 为什么这条原则是对的

**后台拥有一切数据,而座舱拥有的是一张投影。** 座舱的 `snapshot` 是 60s 缓存的
metadata-only 读模型 —— 它足够回答「现在有什么、在哪」,但**不足以回答任何需要正文、
需要跨源综合、需要执行的问题**。让 panel 侧自建一个编排器去回答那类问题,等于拿投影
冒充真相,而且永远追不上后台的能力(shell / 文件 / MCP / 子 agent 全在那边)。

**能力面对比不是强弱,是有没有:**

| | 有手(执行) | 有眼(全图) |
|---|---|---|
| Hermes agent | ✅ shell · 文件 · MCP · 子 agent · skill | 经 brain-mcp MCP 也能读 OC 的图 |
| panel 自建编排器 | ❌ 一个都没有 | ✅ 但只有 metadata 投影 |

所以正解不是「在 panel 侧把编排器做厚」,是**把问题送到后台去,把答案流回来**。

---

## 1. 三跳架构

```text
浏览器 ──────SSE──────▶ panel ──────MCP callTool──────▶ brain-mcp ──────HTTP /v1──────▶ Hermes Gateway
        /api/agent/*            /mcp (agent_run_*)                 :8643            (hermes-agent 容器内)
```

**每一跳存在的理由**,少一跳都不成立:

| 跳 | 为什么不能省 |
|---|---|
| 浏览器 → panel | 公网面。principal 鉴权、partner 拒绝、配额、审计回执都在这层 |
| panel → brain-mcp | **`:8643` 不发布端口**,只在 `hermes-net` 内网可达。panel 在公网机上,**物理够不到 Gateway** |
| brain-mcp → Gateway | brain-mcp 与 hermes-agent 同在 `hermes-net`,是唯一够得到的落点。这也正是 [`action-plane.md`](action-plane.md) §5.5「brain-mcp 当中继」的原意 |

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

真相源:`oc-ref-hermes-webui/api/runner_client.py`(157 行,它**就是**契约)
+ `docs/rfcs/hermes-run-adapter-contract.md`(事件封套与家族表)。

### 2.1 端点

| 方法 | 路径 | body | 用途 |
|---|---|---|---|
| POST | `/v1/runs` | `{session_id, input, attachments[], workspace, profile, provider, model, toolsets[], source, metadata}` | 起一次 run(★ 正文键是 `input`) |
| GET | `/v1/runs/{id}/events?cursor=` | — | **拉事件(轮询,不是 SSE)** |
| GET | `/v1/runs/{id}` | — | run 状态(重连用) |
| POST | `/v1/runs/{id}/cancel` | `{}` | 中断 |
| POST | `/v1/runs/{id}/approvals/{approval_id}/respond` | `{choice}` | 审批 |
| POST | `/v1/runs/{id}/clarifications/{clarify_id}/respond` | `{response}` | 澄清 |
| POST | `/v1/runs/{id}/messages` | `{message, mode}` | **插话/排队**(`mode: steer\|queue`) |

> **正文字段是 `input`**(`brain-mcp/domains/agent/gateway_client.py:196`)。
> MCP 面朝上仍叫 `message` —— 那是 UI 的意图词,到 HTTP 这一跳才改名。
> **两边刻意不统一**:上游改字段名时只需动一处适配,不用穿透整条链路。
> 起 run 返回 `{"run_id": …, "status": "started"}`,`started` 在 `RUN_STATUS` 闭集里 ——
> **闭集必须装下实际会出现的值**,漏一个就会把正常状态判成 `unknown`。

鉴权:`Authorization: Bearer $API_SERVER_KEY`。**key 为空 → `/v1/*` 全 401**
(compose 默认 `${API_SERVER_KEY:-}` 就是空)。**没有 `/v1/capabilities`** —— 能力探测这条路不存在,
只能按上游客户端的实际用法对齐。

> ★ **两个「真缺口」其实不存在。** [`action-plane.md`](action-plane.md) §5.10 把 clarify 与 steer
> 标成 🔴「`/v1` 路由表只有 approval/stop」—— 那是当时没看到 `runner_client.py`。
> 实际上 `/clarifications/{id}/respond` 与 `/messages{mode}` **都在契约里**。§5.10 那两行作废。

> ★ **`/v1/capabilities` 不存在。** 全仓(含 CHANGELOG/static/tests/docs)搜 `v1/capabilities`
> 与 `run_submission` / `session_fork` 等 flag 名,**零命中**。§9 待确认清单第 2、4 条据此作废:
> 能力探测**不是**上游设计进去的,别再等它。能力只能靠**打一次真实 run 观察事件**来确认。

### 2.2 事件封套(原样透传,不发明第二套)

```json
{ "event_id": "run_123:42", "seq": 42, "run_id": "run_123",
  "session_id": "…", "type": "tool.updated",
  "created_at": 1778750000.0, "terminal": false, "payload": {} }
```

- `seq` per-run 单调;`event_id` 可直接当 SSE `id:` 或 cursor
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

## 3. 轮询 → SSE 的转换落在 panel

**Gateway 侧是 `GET …/events?cursor=` 的 JSON 轮询,不是 SSE。** 上游 webui 自己也是这么做的:
`api/routes.py:9696` 轮询 `adapter.observe_run(run_id, cursor=…)`,再把结果重发成它自己的
`/api/chat/stream` SSE。**我们照抄这个分层。**

| 段 | 形态 | 理由 |
|---|---|---|
| Gateway → brain-mcp | cursor 轮询(HTTP) | 上游就这形状,没得选 |
| brain-mcp → panel | cursor 轮询(**MCP tool**) | 符合「一切经 MCP 路由」;MCP 是请求/响应,天然适配轮询 |
| panel → 浏览器 | **SSE** | 体感要对齐 webui;浏览器这一跳必须是推 |

轮询只发生在 **panel ↔ brain-mcp**,同 tailnet 内、毫秒级。间隔取 **250ms**(体感接近流式,
且远低于 Gateway 自身的 token 产出速率)。

> ⚠️ **不要**把 `agent_run_observe` 做成 MCP 的长连接或流式返回 —— FastMCP 的 tool 是
> 请求/响应语义,硬做会得到一个「看起来像流、实际会超时」的东西。轮询是**诚实**的选择。

---

## 4. MCP 工具面(brain-mcp)

| 工具 | 参数 | 说明 |
|---|---|---|
| `agent_run_start` | `message, session_id?, workspace?, profile?, model?, provider?, toolsets[]?, metadata?` | 起 run |
| `agent_run_observe` | `run_id, cursor?` | 拉事件(cursor 透传) |
| `agent_run_status` | `run_id` | 重连用 |
| `agent_run_cancel` | `run_id` | 中断 |
| `agent_run_approve` | `run_id, approval_id, choice` | `choice ∈ once\|session\|deny` |
| `agent_run_clarify` | `run_id, clarify_id, response` | |
| `agent_run_message` | `run_id, message, mode` | `mode ∈ steer\|queue` |

### 4.1 闸门

`AGENT_INTENTS` 是**人触发的后台通天窗**,不进任何自动 Bot 工具箱。两个人类入口共享它:

- oc-cockpit Action tab bot:浏览器经 panel 调 `agent_run_*`。
- CLI `/brain <自然语言>`:手经 brain-mcp 调同一组 `agent_run_*`,但不保存 L2 chat session。

这条变化不改变 `/next`:runner 上浮的 pending HITL 仍先落 Kanban,再由 `/next` / cockpit 读
`work_pending` 并写 `work_respond`。`/brain` 只处理自己刚起的临时 run,不扫 board、不自建 pending 协议。

安全边界仍是:这个面只给人;审批只允许 `once|session|deny`;Gateway 不可达时明说不可达,
不得降级成本地假答。

### 4.2 审批选项收窄

上游支持 `once | session | always | deny`。**座舱只放行 `once | session | deny`。**

`always` 写的是跨会话持久 allowlist —— 一次点击永久放宽一台有 shell 的 agent,
在公网面上不可接受([`action-plane.md`](action-plane.md) §5.10 三条安全约束之二)。
**同理不做 YOLO / skip-all。** 收窄在 **panel 与 brain-mcp 各做一次**(纵深)。

---

## 5. 座舱侧保留什么

| 能力 | 归属 | 理由 |
|---|---|---|
| 页面导航(`ui.navigate` / `select-object` / `apply-filter` / `reveal-evidence`) | **留 panel** | 根本不出浏览器,送去后台是纯延迟 |
| 讲解各个页面(语义目录 25 概念卡 + 14 面卡) | **留 panel** | 静态知识,秒级,不需要后台 |
| 确定性读(snapshot / card detail / cron 列表) | **留 panel 直连 brain-mcp** | 已有,60s 缓存,不动 |
| 确定性写(board 四动作 / intent upsert / workitem.create / cron 七动作) | **留 panel 直连 brain-mcp** | 人已经做完判断,不该再过一遍概率模型;且 partner scope 只有 panel 知道 |
| **其余一切**(问 OC、要正文、要综合、要干活) | **→ Gateway** | 后台拥有一切数据与全部工具 |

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

## 7. 修正 `action-plane.md` 的三处

| 位置 | 原文 | 现状 |
|---|---|---|
| §5.10 clarify / steer 两行 🔴 | 「`/v1` 路由表只有 approval/stop」 | **作废** —— 两个端点都在契约里(§2.1) |
| §5.10「唯一差别是后台链路」 | 暗示能力面也要对齐 | **保留但要限定**:对齐的是**交互体感**;工具能力天然对齐(就是同一个 agent),而 YOLO/always 刻意不对齐 |
| §9 待确认第 2、4 条 | 「curl `/v1/capabilities`」 | **作废** —— 该端点不存在(§2.1) |
| §6 分工表「运行时 panel / Hermes」 | 两个面不同运行时 | **改**:两个面同一个运行时(Gateway);差别只剩**空间**与**写权限** |

§9 剩下的第 1、3、5、6 条仍然有效,**且第 1、3 条是本设计能否上线的硬前置**:
key 空不空、brain-mcp 够不够得到 Gateway。**第 3 条已答**(2026-08-03 核心机实测:
`oc-brain-mcp-cockpit-bot` 够得到 `hermes-agent:8643`,真 run 全程跑完并流回)。

---

## 8. 落地顺序

1. **brain-mcp 中继** —— `brain-mcp/domains/agent/`(`gateway_client` + `gateway_errors` + `gateway_events` + `agent_api`) + 闸门 + selftests(**可用假 gateway 全测**)
2. **panel 中继** —— `/api/agent/*` + 轮询→SSE + principal 闸
3. **AgentChat 前端** —— 流式/工具卡/审批卡/澄清卡/composer 状态机/断线续传
4. **收口** —— 浮窗保持零写只做导航讲解;需要「问 OC」的走 agent

1–3 全部**不依赖 Gateway 真的通**:契约是确定的,可用假 gateway 端到端测。
Gateway 一通,前端不用改一行。

---

## 相关

- [`action-plane.md`](action-plane.md) — 行动面(本章修正它的 §5.10 / §6 / §9)
- [`opc-cockpit.md`](opc-cockpit.md) — 座舱被动面
- `oc-ref-hermes-webui/api/runner_client.py` — `/v1` 契约的真相源
- `oc-ref-hermes-webui/docs/rfcs/hermes-run-adapter-contract.md` — 事件封套与家族表
