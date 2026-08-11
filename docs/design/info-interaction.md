---
doc: design
title: "外部信息交互 — 总览(A/B双线 · 种类×方向 · L1/L2/L3 · 三角色)"
canon: info-interaction
status: current
adrs: ["0044", "0042", "0043"]
last_reconciled: "2026-08-08"
---

# 外部信息交互 · 总览

> **OC 当前状态设计章节(总览)。** 本章是"OC 怎么和外部世界做信息交互"的**心智模型 + 章节地图**;
> 各子主题的细节在下面四个子章。核心一句:
> **与外界的信息交互控制在大脑层,创始人/大脑拥有对外决策;下级手(L2)不直接拥有对外总线,只经共享工具访问。**

## 0. 一页心智模型

```
        ┌─────────────────────────────────────────────────────────┐
  L1 脑 │ Hermes + 信息交互官 profile(外部交互决策的单一所有者)      │
  L2 手 │ CC / Codex(借来的执行,不碰对外总线)                       │
        └────▲────────────────────────────────┬───────────────────┘
       触发型│ handle_message(原生)       调用型│ 一个 /mcp 端点
   ──────────┼────────────────────────────────┼──────────────────
  L3 边缘    │  社区 OSS(glue-only,deploy 不写码)                  │
        3a 感知连接器(A线)            3b 工具枢纽(B线)   3c 工具叶子
        原生adapter·LangBot·RSSHub    agentgateway      lark-mcp·SaaS-MCP
```

**两个正交轴,别混:**
- **种类(WHAT)**:IM(进出)· Feed(进)· SaaS 工具(出为主)· Agent(A2A,双向)。
- **方向/控制流(HOW)**:**触发型**(外部推事件 → 脑被唤醒)vs **调用型**(脑/手主动调)。
  **方向决定走哪条线,不是 app 决定。同一 app 常两面(收=触发 / 发=调用)。**

## 1. 两条线(A/B)

| | **A 线:触发型 / 入站事件** | **B 线:调用型 / 出站工具** |
|---|---|---|
| 机制 | Hermes 原生 `handle_message` | 一个 Streamable HTTP `/mcp` 端点 |
| 谁管 | **信息交互官 profile**(总线单写者) | 工具枢纽(手+脑共享,RBAC 门) |
| 例 | 飞书来消息 · RSS 新条目 · webhook | 发飞书 · 写 Notion · 查 DB · 搜网页 |
| 详见 | [`info-interaction-inbound.md`](info-interaction-inbound.md) | [`info-interaction-gateway.md`](info-interaction-gateway.md) |

**关键纠偏(2026-06-23):SaaS MCP 工具调用走 B,不走 message line;只有 app 的事件(webhook/订阅/A2A push)走 A。** B 线枢纽(agentgateway)其实**双向**(MCP 订阅 / A2A push 能把入站事件经它推进来),所以"种类×方向"是两根正交轴,不能把"方向=组件"绑死。

## 2. 信息交互官 = 两线交汇的决策者

一个 Hermes Role(`info-interaction-officer`),**Gateway active profile**。所有触发型事件汇到它:
**甄别 → 闲聊直答 / 内容素材走 oc-content-intel / 开放任务提交 Brain
规划面 → 经原生 adapter 回原线程 → 归档。** 它不自建 Card/DAG；对外发布与业务写入
均经 Brain 授权门。详见 [`info-interaction-officer.md`](info-interaction-officer.md)。

## 3. L1/L2/L3 分层 + N×M→N+M

- **L1 Brain 业务控制面** + **L2 Hermes/CC/Codex 平级 Hand** → 调 **L3 社区 gateway/连接器**(哑 infra,glue-only)。
- **维护面 N×M→N+M**:不是"每个 app 接到每只手"(膨胀),而是"平台/工具接一次(在 L3)+ 客户端接一次(接 L3)"。
- 业界印证:MCP Gateway / 集成枢纽模式(Composio/ContextForge/agentgateway · Matrix/Beeper · Courier · ESB/iPaaS);点对点直连被业界批为 brittle/insecure/unmanageable。

## 4. 三角色目录(`external/`)

| 目录 | 角色 | 内容 |
|---|---|---|
| `external/mcp/langbot` · `external/mcp/rsshub` | **3a 感知连接器**(A线) | LangBot(微信)· RSSHub(Feed);原生 adapter 在 vendor 不在此(`external/connectors/` 已清空,只剩 README) |
| `external/gateway/` | **3b 工具枢纽**(B线) | agentgateway(config/compose/冒烟) |
| `external/mcp/` | **3c 工具叶子** | lark-mcp · 自写 MCP · 内容抽取(inbound/extract.py + asr + skills) |

## 5. 章节地图

| 子章 | 讲什么 |
|---|---|
| [`info-interaction-inbound.md`](info-interaction-inbound.md) | **A 线**:原生 adapter · 单写者总线 · 连接器(原生/LangBot/RSSHub)· 白名单 · 回原群 |
| [`info-interaction-gateway.md`](info-interaction-gateway.md) | **B 线**:三客户端共指一个端点 · L1/L2 · agentgateway 选型 · 扁平+前缀 · 全链路测试 |
| [`info-interaction-officer.md`](info-interaction-officer.md) | **信息交互官**:charter · 四步职责 · 门 · 物化 + active profile 绑定 |
| [`content-intel.md`](content-intel.md) | **内容情报流水线**:原始 case · extract · oc-content-intel · 三入口 · 视频分析 |

> 决策档(不可变增量)见 [ADR-0044](../adr/0044-external-info-interaction-two-planes-hub-and-mcp-gateway.md)(取代 0042/0043)。
