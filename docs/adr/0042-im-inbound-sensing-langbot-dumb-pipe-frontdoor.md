---
id: "0042"
title: "IM 入站感知层:LangBot 当哑管前门(多 IM 入站归一化 → 落卡),复用 oc-revolution 分析"
status: superseded
date: 2026-06-22
superseded_by: "0044"
superseded_note: "被 ADR-0044 取代:核实发现 Hermes 原生有完整飞书/企业微信/QQ adapter(gateway/platforms/feishu.py,5144 行,进站→脑→回原群整条环原生),LangBot 自缝前门是重造原生已有的环。LangBot 从『飞书哑管前门』降级为『原生覆盖不到的个人微信连接器』;飞书入站改走原生 adapter → 信息交互官 profile。现状见 docs/design/info-interaction.md。"
decision: "为'人把外部素材(视频号/抖音/公众号链接)转发进飞书群 → 大脑主动感知 → 甄别 → 深读 → 产出可借鉴评估报告'这条闭环,新增一个【入站感知层】:用 OSS LangBot(rockchin/langbot)当多 IM 前门,飞书走长连接(零公网),装一个转发插件(event listener → prevent_default 抑制 LLM 回复 → 调 workflow.py instantiate 落卡),把活交回大脑现有 oc-revolution 分析 DAG。LangBot 只当【哑管】:不开它的 box 沙箱/agent 脑、不绑 LLM pipeline。抖音/视频号/小红书无任何入站 API → 不接入,只作经飞书漏斗进来的内容源。落位 external/mcp/langbot/(D 类执行手·入站方向)。"
why: "缺口是飞书【只出站】(lark_notify 只推通知,ADR-0018),没有入站感知。自写飞书长连接适配器能跑但要逐平台重写;而'多 IM 入站归一化'是成熟 OSS 品类。选 LangBot 理由:① 唯一原生把'脑'当外部可插拔后端(Dify/n8n/hermes agent),架构上就是哑管前门,阉割成本最低;② 飞书 adapter 默认 WebSocket 长连接=零公网暴露,守 core-exposed-security-zoning'核心机永不公网';③ 一个组件覆盖飞书+微信全系+钉钉+QQ+海外 IM 入站=未来多平台一次到位。不选 star 更高的 CowAgent(45k)/AstrBot(35k):它们已长成 agent harness=和 Hermes 抢脑,违'一个脑'铁律。本决策是 ADR-0031'n8n 仅作 headless 边缘适配器(webhook→建卡)'同一原则的 IM 子类实例,不是新方向。"
design_refs: []
deciders: [founder, architect]
tags: [inbound, im, sensing, langbot, glue-only, feishu, event-driven, dumb-pipe]
depends_on: ["0031", "0019"]
related_to: ["0018", "0021"]
agent: architect
model: claude-opus-4-8
session: "2026-06-22 IM 入站感知层选型(多 IM↔LLM 框架调研 + LangBot spike)"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0044](0044-external-info-interaction-two-planes-hub-and-mcp-gateway.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0042. IM 入站感知层:LangBot 当哑管前门(多 IM 入站归一化 → 落卡)

> **一句话(Y-statement)**:在「飞书只出站(lark_notify 推通知)、缺入站感知」、且创始人要把刷到的视频号/抖音/公众号素材转发进飞书群让大脑主动消化的诉求下,面对「自写逐平台飞书适配器 vs 复用成熟多 IM 框架」与「永不公网 / 一个脑 / 不撞 6-15 / glue-only」四条约束,我们决定**引入 OSS LangBot 当多 IM 入站【哑管前门】(飞书长连接 + 转发插件 → 落 kanban 卡),把分析交回现有 oc-revolution DAG**,放弃「自写适配器」和「上抢脑的 CowAgent/AstrBot」,以达成**入站归一化复用成熟件 + 零公网 + 未来多平台一次到位**,接受**多跑一个常驻服务(langbot + plugin_runtime)+ 与 n8n 在 D 类槽位上有职能边界要守**的代价。

## 为什么 / 取舍

**问题**:ADR-0018 把飞书定为**只出站**(零 token 通知 + 审批)。本闭环需要反向的**入站感知**——飞书群里一条转发,大脑要能感知、甄别、深读、出报告。这是结构性缺口,不是参数问题。

**这是 ADR-0031 的 IM 子类,不是翻案**。0031 已裁:外部引擎(n8n 等)**仅可作「可选、headless、UI 不露面的边缘 SaaS 集成适配器(webhook→建卡),非大脑」**。本 ADR 完全继承该纪律,只是为**IM 入站这个子类**挑了比 n8n 更合的适配器:

| D 类入站适配器候选 | 飞书入站 | 多 IM 未来 | 抢脑? | 结论 |
|---|---|---|---|---|
| **LangBot**(本决策) | **长连接·零公网** ✅ | 微信全系/钉钉/QQ/海外全包 ✅ | 否(哑管模式) | ✅ 选 |
| n8n(0031 earmark) | webhook→**多半要公网暴露**,撞永不公网 ❌ | 飞书有节点;**微信/QQ 入站无** ❌ | 否 | IM 入站不如 LangBot;n8n 留作出站编排/非 IM 事件总线 |
| 自写飞书长连接适配器 | 长连接 ✅ | **逐平台重写** ❌ | 否 | 违 glue-only/别造轮子 |
| CowAgent 45k★ / AstrBot 35k★ | ✅ | ✅ | **是(已成 agent harness)** ❌ | 排除:和 Hermes 抢脑 |

> 选型全景(star/活跃/贴合,2026-06-22 实拉):LangBot 16.4k(Apache-2.0,描述列 hermes agent)· NoneBot2 7.6k(纯框架无脑,退路)· AstrBot 35.1k/CowAgent 45.6k(抢脑,排除)· Koishi/Wechaty(活跃度掉队)· matterbridge(停更)。**star 最高者最不贴合**——因其长成了脑。

**哑管纪律(铁律,否则违「一个脑」)**:LangBot 自带 LLM 路由/RAG/Agent/box 沙箱。OC 一律不用——只起 `langbot` 核心 +(走插件方案再加)`langbot_plugin_runtime`,**绝不起 `langbot_box`**(那是它的 agent 脑);bot 不绑 LLM pipeline;插件 `prevent_default()` 抑制回复。它只感知 + 落卡,**零 LLM token**。

**不撞 ADR-0018 的 6-15**:0018 的因果链是「飞书流式卡片 ⟹ headless `claude -p` ⟹ 6-15 计量池」。本设计**不渲染流式卡片、不经 `claude -p` 驱动 CC**:LangBot 落卡(零 LLM)→ 真正分析由**原生 Hermes profile**(oc-revolution,跑订阅/LKEAP,非 headless)做 → 报告 + 一行 `lark_notify` 回推。无 `claude -p`,无 6-15 暴露。

**抖音/视频号/小红书 = 内容源,不是感知通道**:全行业(13 个框架核实)无一支持这三者入站——平台不开放。它们的链接经「转发进飞书」漏斗进来,感知通道唯一=飞书。所以入站层只需飞书(+ 未来微信系),不为短视频平台各接一路。

**Spike 实测(2026-06-22,rockchin/langbot:v4.10.2 隔离跑)**:① 启动干净,WebUI+API HTTP 200;② 镜像内置 `lark_oapi.ws`=飞书长连接 SDK 二进制级坐实;③ 不起 `langbot_box` 时只 warn「sandbox disabled」继续跑=**哑管可干净剥离**;④ 命门 API 确认:`prevent_default()` 停默认 LLM 回复 / `event_context.event` 取消息文本+chat id / handler 跑任意 Python 调 OC。三道关(可部署/长连接/可剥脑)全过。

## 后果

- **落位(三层收口)**:**连接器** `external/mcp/langbot/`(只持飞书长连接 + oc-forward 插件写 inbox,纯哑管)
  → **总线** `external/mcp/langbot/inbox/`(留存 + `_processed/` 归档)→ **脑侧入站子系统** `external/mcp/inbound/`
  (push 消费者 `oc_inbox_consume.py` + pull MCP `server.py` 两脸同处、共享 `inbox_reader.py`)。与 `n8n/`
  (出站编排+非 IM 事件总线)、Hermes Kanban(LLM 判断的 DAG 编排)边界写在各 README。
- **两条互补管线(push + pull,业界共识印证)**:入站感知不是一条管线而是两条 ——
  - **push(主动反应)**:connector 写 inbox → `oc-inbox-watcher`(inotify)→ `workflow.py instantiate` 落卡
    → dispatcher spawn → oc-revolution 分析。**这才是"主动感知":外部事件 → 卡 → Hermes 原生唤醒环。**
  - **pull(按需查)**:`oc-inbound-mcp`(HTTP MCP)暴露 `recall_inbound` / `inbound_groups`,**Hermes 本体**
    在对话里查入站日志("某群最近转发了什么")。
  - 调研坐实(Confluent/AWS EDA + MCP 官方 Triggers/Events WG):**MCP 协议本质 pull,做不了主动唤醒**;
    proactive 必须靠 MCP 之外的 trigger。故 push 走"卡→dispatcher"、pull 走 MCP,二者不可互相替代。
- **pull 面为何是独立外围 MCP,不进 brain-mcp**:**ADR-0009 — Hermes(脑)不消费 brain-mcp**(那是外部手 +
  创始人座舱的面)。要让**脑本体**对话里感知外部消息,必须是 Hermes 可注册、手也可配的外围 MCP(同 `lark/`
  `asr-tts/`)。落 `team/core/resources.yaml` 的 `kind: mcp` 条目(gen-profiles 可注入手)+ Hermes `config.yaml`
  的 `mcp_servers`(url 走 hermes-net 容器名 `http://oc-inbound-mcp:8933/mcp`)。
- **复用,零改**:分析管线 = 新 `workflows/oc-content-intel.yaml`(镜像 `oc-self-evolution-weekly`)+ oc-revolution + notebook 存档(可搜索)+ ASR-TTS(视频转写)。
- **视频两阶段**:Phase 1 先公众号文章/可访问网页(WebFetch 即用);Phase 2 加 yt-dlp→音轨→现成 ASR-TTS 转写抖音/视频号视频(接受反爬/住宅 IP/封号风险)。
- **✅ 飞书控制台(已做+实测,2026-06-23)**:事件订阅=长连接 + `im.message.receive_v1`;权限 **`im:message.group_at_msg:readonly`(群里 @机器人消息)** + `im:message.p2p_msg:readonly`;发版 v1.0.2。**坑(实测)**:群 @ 事件必须 `im:message.group_at_msg:readonly`,`im:message:readonly` 只是 API scope 不触发事件;**交互模型=转发时 @OrgBot**(免审,已验证);「不@读全群」需更重权限,本期不做。
- **✅ 入站端到端 LIVE 验证(2026-06-23)**:真人在 MongoAI 群 @OrgBot 发带抖音链接消息 → 长连接收到 `im.message.receive_v1`(group,含链接,sender=user)→ 插件可抽链接。传输全链路坐实。
- **✅ pull 面已 LIVE(2026-06-23)**:`oc-inbound-mcp` 起在 hermes-net `:8933`,已注册进 Hermes `config.yaml`
  的 `mcp_servers`(`oc-inbound`)+ 重启加载;**真 MCP 客户端往返验过**(`list_tools` + `call_tool("recall_inbound")`
  经 hermes-net 返回真实 inbox 数据)。Hermes 对话里即可查入站日志。未给手(按需再 gen-profiles 注入)。
- **🔴 创始人人工门(连接器侧)**:起连接器 = L6「改正在跑的栈」硬门:`docker compose -f docker-compose.yml -f external/mcp/langbot/docker-compose.langbot.yml --profile langbot up`(`langbot`+`langbot_plugin_runtime`,**不要 box**),复用 `.env` 的 `LARK_APP_ID/SECRET`;WebUI 配 lark adapter(长连接)+ 启用 oc-forward 插件;建 `oc-content` 板。脑侧子系统 = `external/mcp/inbound/docker-compose.inbound.yml --profile inbound up`(`oc-inbox-watcher` push + `oc-inbound-mcp` pull)。
- **🟢 已实现(代码全建 + 自测/集成测全过)**:连接器插件 `oc-forward`(event listener→prevent_default→写 inbox);脑侧子系统 `external/mcp/inbound/`(push 消费者 `oc_inbox_consume.py` + pull MCP `server.py` + 共享 `inbox_reader.py` + selftest);`oc-content-intel.yaml`;两片 compose;`team/core/resources.yaml` 的 mcp 条目。Phase 2 视频转写(yt-dlp+ASR)待接。
- **设计文档**:本系统**尚未建成**,按 ADR-0022/0026「design/ = 现状真相源」纪律,**不预写** `docs/design/` 章节;accept + 建成后再补 `docs/design/im-inbound.md` 并回填本 ADR `design_refs`(CI 守)。
- **复查 tripwire**:若飞书长连接在生产不稳/被限,退 NoneBot2(MIT,纯框架)自写薄路由;若 LangBot 升级强耦 box,重估剥脑可行性。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`;本文过期会被加历史 banner。
