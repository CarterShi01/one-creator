---
id: "0044"
title: "外部信息交互:A/B 双线 + 信息交互官枢纽 + 单 MCP gateway(三客户端共指,L1/L2/L3)"
status: accepted
date: 2026-06-23
decision: "把 OC 与外界的全部信息交互重整成两条方向相反的线 + 一个大脑枢纽 + 一个工具网关:① A 线=入站事件(走 Hermes 原生 handle_message,归一个『信息交互官』profile 独占=总线单写者,飞书/企业微信/QQ 用原生 adapter、个人微信用 LangBot 哑管、信息流用 RSSHub,全汇 handle_message → 决策 → 原生回原群原线程);② B 线=出站工具(收敛成一个 Streamable HTTP /mcp 端点,Hermes/CC/Codex 三客户端各接一次 → N×M 集成爆炸收敛成 3+M,端点背后=agentgateway 可替换件,RBAC 焊『对外发布只放给脑』);③ 下级手不碰 A 线 adapter(总线单写者),共享飞书经 lark-mcp(发)+recall_inbound(读)、线程回复交回脑。分层 L1(Hermes moat)/L2(CC·Codex 手)/L3(社区 gateway 哑 infra)。取代 ADR-0042(LangBot 从飞书前门降级为个人微信连接器)与 ADR-0043(薄路由器降级为信息交互官 charter 内的安全地板)。落位 docs/briefs/info-interaction-draft-design.md。"
why: "ADR-0042/0043 把 IM 入站接通了,但建在一个错误前提上:以为飞书没有原生支持、需自缝 LangBot+inbox+consumer 当前门。2026-06-23 核实推翻它——Hermes 原生就有完整飞书 adapter(gateway/platforms/feishu.py,5144 行,WS 长连接+收发+卡片+per-profile 绑定+回原群 reply_to),还有企业微信/QQ;整条『进站→脑→回原群』的环是原生的,只是没启(env 是 LARK_* 非 FEISHU_*、config 无 feishu: 段)。我们重造了原生已有的环。三条新认知促成重整:(1)信息交互是两条方向相反的线——A 线入站事件走 message line(handle_message),B 线出站工具走 MCP tool-call;**SaaS MCP 工具调用不走 message line**,只有 app 的 webhook/trigger 才走 A,之前把两者混在『L3』一层是概念错误。(2)三生态调研(Hermes/CC/Codex)收敛:三家全是 MCP 客户端、都无原生聚合器、都把 gateway 降维成一个远程 Streamable HTTP URL、都官方支持指向它 → 决策分 L1(不变:一端点三客户端共指,权威)/ L2(可逆:具体 gateway 像 ORM 后换库);硬指标=必须 Streamable HTTP(Codex 不支持 SSE)。(3)这正是业界解 N×M 集成爆炸的 MCP Gateway/集成枢纽模式,维护面 N×M→N+M。治理上创始人钦定『信息交互控制到大脑层、对外决策归脑』,落地=信息交互官 profile 独占 A 线总线(单写者,同 kanban)+ B 线 RBAC 把对外发布锁给脑。glue-only:A 线复用原生 adapter,B 线复用社区 gateway(agentgateway),OC 只写信息交互官 charter + RBAC policy。"
supersedes: ["0042", "0043"]
deciders: [founder, architect]
tags: [inbound, outbound, im, info-stream, mcp-gateway, aggregator, capability-mesh, single-writer, hub, agentgateway, glue-only, hermes-native]
depends_on: ["0042", "0043", "0009", "0016", "0020", "0021", "0024", "0031", "0033"]
related_to: ["0011", "0018", "0034", "0039"]
agent: architect
model: claude-opus-4-8
session: "2026-06-23 外部信息交互拓扑(原生飞书发现 + A/B 双线 + N×M MCP gateway 三生态调研 + agentgateway 选型)"
---

# 0044. 外部信息交互:A/B 双线 + 信息交互官枢纽 + 单 MCP gateway

> **现行落位（2026-09-06）：** 本 ADR 保留决策历史；当前实现由 ADR-0133 约束。连接器只向
> Information Hermes 提交 transport envelope，InfoInteractionOfficer 再经 OC App Contexture 创建和处理
> Information Event。ContentIngress/ContentOutgress 是 `oc_app/modules/information` 的内部阶段，
> LangBot/RSSHub 位于 `hermes/instances/information/connectors`。

> **一句话(Y-statement)**:在 _OC 要把飞书/IM/信息流/SaaS 工具的全部信息交互接通、且创始人要求"对外决策归脑、不锁死任何技术、不撑爆一人公司维护面"_ 的语境下,面对 _ADR-0042/0043 建在"飞书无原生、需自缝前门"的错误前提 + N 客户端×M 工具的集成爆炸 + 入站事件与出站工具被混为一层_,我们决定 _把信息交互重整成两条方向相反的线(A 入站事件走 Hermes 原生 handle_message、B 出站工具收敛成一个 Streamable HTTP /mcp 端点)+ 一个信息交互官枢纽 profile 独占 A 线总线 + agentgateway 当 B 线网关_,放弃 _自缝 LangBot 当飞书前门(降级为个人微信)、自造路由/权限引擎、让每只手各自直连每个平台_,以达成 _N×M→N+M 的维护面收敛 + 对外决策机器强制归脑 + 不锁死(端点后网关可替换)_,接受 _原生能力与网关需先 live 实测验证、信息交互官 charter 待写、个人微信仍需 LangBot 兜底_。

## 为什么 / 取舍

**触发**:核实发现 Hermes 原生有完整飞书/企业微信/QQ adapter(`gateway/platforms/feishu.py` 5144 行),整条「进站→脑→回原群原线程」的环是原生的、只是没启 —— ADR-0042/0043 自缝 LangBot+inbox+consumer 是重造了原生已有的环。

**三条决定性认知:**

1. **A/B 是两条方向相反的线,不是一层(纠正 0043 的概念混淆)。**

   | | A 线 入站事件 | B 线 出站工具 |
   |---|---|---|
   | 方向 | 外部推 → 脑醒 | 脑/手主动调 |
   | 机制 | Hermes 原生 `handle_message` | MCP tool-call(一个 gateway 端点) |
   | 例 | 飞书来消息 · RSS 新条目 · GitHub webhook | 发飞书 · 写 Notion · 查 DB · 搜网页 |

   **SaaS MCP 工具调用走 B,不走 message line;只有 app 的 webhook/trigger 才走 A。同一 app 常两面(收=A/发=B)。**

2. **三生态(Hermes/CC/Codex)都是 MCP 客户端,都把 gateway 降维成"一个远程 Streamable HTTP URL"。** → 决策分 **L1(不变·权威)= 一端点三客户端共指**(N×M→3+M)/ **L2(可逆)= 具体网关像 ORM 后换库**。硬指标:**必须 Streamable HTTP**(Codex 不支持 SSE、CC 弃用 SSE)。

3. **这是业界解 N×M 集成爆炸的 MCP Gateway/集成枢纽模式**,维护面 N×M→N+M;点对点直连被业界批为 brittle/insecure/unmanageable。

**治理(创始人钦定)**:信息交互控制到大脑层、对外决策归脑 → **信息交互官 profile 独占 A 线总线**(单写者,同 kanban:board 单写者、手只读+signal)+ **B 线 RBAC 把对外发布锁给脑**;手共享飞书经 `lark-mcp`(发)+`recall_inbound`(读),线程回复交回脑。

**L2 网关选型 = agentgateway**(对打 IBM ContextForge:赢在 Linux 基金会中立治理=不锁死、Rust 轻=合 2核7.4G 小机器、config-as-code、285 vs 1202 open issue、有 Admin UI/Playground;创始人三语言都会写=语言可改性不构成偏 ContextForge 的杠杆)。备选 ContextForge,快速冒烟 Docker MCP Gateway。横评剔除 bifrost(LLM 网关非纯 MCP)/klavis(商业)/Lunar(open-core 付费墙)/MetaMCP(要自建 namespace)。

**glue-only**:A 线复用原生 adapter,B 线复用社区 gateway,OC 只写信息交互官 charter + RBAC policy + 个人微信 LangBot 连接器。

## 后果

- **好**:① 信息交互回到大脑层、对外决策机器强制归脑(治理咽喉);② N×M→N+M,加平台只配 L3、客户端接入面恒定;③ 不锁死(B 线网关同 URL 后可替换、A 线原生标准 adapter);④ 复用原生「回原群原线程」真双向能力(现状 4 条链路都没有,只有固定群单推)。
- **坏 / 代价**:① 原生飞书能力 + agentgateway 均**未 live 实测**(验证门见下);② 信息交互官 charter(甄别/路由/回复/归档 + RBAC)是新工件待写;③ 个人微信原生没有,LangBot 仍要留作连接器;④ agentgateway 是 Rust,真要 patch 需 Rust(glue-only 下当黑盒缓解)。
- **后续动作(验证门,通过前别当既成事实)**:
  1. **验 A 线原生飞书往返**:配 `FEISHU_*` + 信息交互官 profile 绑定 + 真发飞书看回原群。**失败则飞书段退回 LangBot。**
  2. **B 线 agentgateway 冒烟**:`--transport streaming` + 挂 server + 三客户端各接一次 `/mcp` 验枚举。
  3. 写信息交互官 charter + B 线 RBAC policy。
  4. 现状 4 链路迁移:③飞书段退役 LangBot(留微信)、router 收编进 charter 安全地板、lark_notify/lark-mcp/recall_inbound 保留。
- **改了哪些设计章节(`design_refs`)**:新增 [`docs/briefs/info-interaction-draft-design.md`](../design/info-interaction.md)(本 ADR 同一 PR 建立)。
- **取代**:ADR-0042(LangBot 从"飞书哑管前门"降级为"原生覆盖不到的个人微信连接器")、ADR-0043(薄路由器从"独立消费者前置"降级为"信息交互官 charter 内的确定性安全地板 + 原生 allowed_group_users")。历史实现已按上方现行落位收编。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 [`docs/briefs/info-interaction-draft-design.md`](../design/info-interaction.md);本文过期会被加历史 banner。
