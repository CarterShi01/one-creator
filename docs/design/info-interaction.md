---
doc: design
title: "外部信息交互 — A/B 双线 · 信息交互官枢纽 · L1/L2/L3 · MCP gateway"
adrs: ["0044", "0042", "0043"]
last_reconciled: "2026-06-23"
---

# 外部信息交互 · A/B 双线 + 信息交互官枢纽

> **OC 当前状态设计章节。** 本章定义 OC 怎么和外部世界做信息交互:**IM(有进有出)+ 信息流产品(主要是进)+ SaaS 工具(主要是出)**。
> 核心一句:**与外界的信息交互控制在大脑层,创始人/大脑拥有对外决策;下级手(L2)不直接拥有对外总线,只经共享工具访问。**
> 关联:[`l2-platforms.md`](l2-platforms.md)(B 线背后的 L2/L3 工具)、[`system-model.md`](system-model.md)(三层栈)、[`control-plane.md`](control-plane.md)(单写者纪律)。

## 0. 一页结论

1. **信息交互是两条方向相反的线,不是一层。方向决定走哪条,不是 app 决定。**
   - **A 线 = 入站事件**(message line):外部**推**事件 → 脑被唤醒/触发。走 Hermes 原生 `handle_message`。
   - **B 线 = 出站工具**(MCP tool-call):脑/手**主动调** → 去读或做。走一个 MCP gateway 端点。
   - **SaaS MCP 工具调用走 B,不走 message line。** 只有 app 的"事件"(webhook/trigger)才走 A。同一 app 常两面(收=A / 发=B)。
2. **A 线归一个「信息交互官」profile(枢纽)独占** —— 它既持入站总线,又是决策脑(甄别/路由/回什么/落哪 notebook)。**总线单写者**(同 kanban:board 单写者,手只读+signal)。
3. **下级手(L2 CC/Codex)不碰 A 线 adapter**(正确隔离,非缺陷)。手共享飞书的方式:`lark-mcp`(发)+ `recall_inbound`(读);**线程内回复一律交回脑**(只有总线主持 adapter + 原消息 anchor 才回原群)。
4. **B 线收敛成一个 Streamable HTTP `/mcp` 端点**,三个 MCP 客户端(Hermes L1 + CC + Codex)各接一次 → N×M 集成爆炸收敛成 (3+M)。端点背后 = **agentgateway**(可替换件)。
5. **整体 = MCP Gateway / 集成枢纽模式**(业界解 N×M 的标准答案)。**L1**(Hermes 脑=唯一自维护 moat)+ **L2**(手)→ 调 **L3**(社区 gateway/连接器,按类型聚类)。维护面 N×M→N+M。

## 1. 两条线(A/B)— 方向决定,不是 app 决定

| | **A 线:入站事件** | **B 线:出站工具** |
|---|---|---|
| 方向 | 外部**推**事件 → 脑被唤醒 | 脑/手**主动调** → 去读/做 |
| 发起方 | server-initiated | agent-initiated |
| 机制 | Hermes 原生 `handle_message` | MCP tool-call(一个 gateway 端点) |
| 谁管 | **信息交互官 profile**(单写者) | 工具枢纽(手+脑都可调,RBAC 门) |
| 例 | 飞书来消息 · RSS 新条目 · GitHub issue webhook | 发飞书 · 写 Notion · 查 DB · 搜网页 |

**20 个 app 按线归桶(教学样本):**

- **① 纯入站事件(只 A):** RSS 任意站 · arXiv · Hacker News · YouTube 频道新视频 —— 新内容 push → handle_message(RSSHub),只读纯感知,无 B 线。
- **② IM(收=A,发=B,同 app 两条线):** 飞书 · 微信 · Slack · Telegram · Discord —— 收经原生 adapter/LangBot → handle_message;发经 lark-mcp 等工具。
- **③ SaaS 双面(trigger=A,action=B):** GitHub(issue webhook→A / 建PR→B)· Gmail(新邮件→A / 发信→B)· Stripe(到账→A / 退款→B)· Linear · Notion · Calendar。
- **④ 纯工具(只 B,永不上 message line):** Web 搜索(Brave/Exa)· Postgres/DB · Drive/Sheets · Figma · Filesystem —— 无"推事件给你"的语义,只主动调。

**两线交汇在脑:** A 唤醒信息交互官(感知到事件)→ 它决策 → 调 B 线工具去做 → 再经 A 线回原会话。

## 2. A 线:入站事件 — 用 Hermes 原生 adapter

**关键事实(2026-06-23 核实):Hermes 原生就有 IM 平台 adapter,整条「进站→脑→回原群」的环是原生的。**

- 原生平台 adapter 在 `vendor/hermes-agent/gateway/platforms/`:`feishu.py`(**5144 行**,WS 长连接+webhook+lark_oapi+im/v1 收发+卡片+`allowed_group_users`+per-profile 绑定)、`wecom.py`(企业微信)、`qqbot/adapter.py`(QQ)、`feishu_comment.py`,以及 slack/telegram/discord/line/mattermost/teams 等。
- 环:`FeishuAdapter.handle_message(event)` → `_message_handler(event)`(派给绑定 profile 的脑)→ `_send_with_retry(reply_to=_reply_anchor_for_event(event))`(**回原群原线程**,base.py 有 `platform=="feishu"` 专门 reply-anchor 逻辑)。
- **当前没启**:容器 env 是 `LARK_*`(喂 OC 自己的推送器),不是原生要的 `FEISHU_APP_ID/SECRET/ENCRYPT_KEY/VERIFICATION_TOKEN`;config.yaml 无 `feishu:` 段;`orchestrator_profile:''`。
- 加飞书的原生路子(若要补别的平台):`gateway/platforms/ADDING_A_PLATFORM.md` —— 继承 `BasePlatformAdapter` + `ctx.register_platform()`,插件系统自动接管 config/env/discovery。

**A 线连接器分工:**
- **飞书 / 企业微信 / QQ** → 原生 adapter(主力)。
- **个人微信**(原生没有)→ LangBot(rockchin/langbot)当哑管 → 喂 handle_message。LangBot 从"飞书前门"降级为"原生覆盖不到的平台(个人微信)的连接器"。
- **信息流(RSS,只读)** → RSSHub → 轻 ingest 喂 handle_message(现 poller→inbox 形态可用,日后可做只读 adapter)。

## 3. 信息交互官 profile = A 线枢纽 + 总线纪律

- **信息交互官 = 一个 Hermes profile**(config + charter,像 oc-revolution 那样一个文件),绑成平台 adapter 的 orchestrator。原生把入站消息派给它,它的 charter 写死「甄别 / 路由 / 回什么 / 落哪个 notebook」策略,脑逐条决策,原生帮它回原会话。这就是创始人设想的"特殊 profile 处理消息总线"——**是 Hermes 原生概念,不是自造。**
- **总线单写者**:IM 总线必须单一所有者,否则 N 个手抢回同一群=竞态/重复回。同 kanban 纪律(board 单写者=脑/dispatcher,手只 `work_context` 读 + `work_signal` 报,从不直接写板)。
- **下级手共享飞书(不碰 adapter):**

| 手要干啥 | 走哪(共享) | 状态 |
|---|---|---|
| **发**独立飞书消息 | `lark-mcp`(`preset.default` 含 IM 发送+文档+日历) | ✅ live |
| **读**入站("X 群最近转发了啥") | `recall_inbound` / `inbound_groups`(oc-inbound-mcp) | ✅ live |
| **线程内回复**原消息 | **手不做** → 结果经 kanban 交回信息交互官,由总线主回 | 切原生后获得 |

> 手想绕过脑直接回原群 —— 结构上做不到(adapter 不共享)。这是特性,不是缺陷 = "对外决策归脑"。

## 4. B 线:出站工具 — 一个 Streamable HTTP gateway,三客户端共指

**三生态调研收敛铁律(2026-06-23,Hermes/CC/Codex 三路):三家全是 MCP 客户端,都无原生聚合器,都把 gateway 降维成"一个远程 Streamable HTTP URL",都官方支持指向它。**

- Hermes:`mcp_servers.<n>.url` + `headers`/`auth: oauth`/mTLS;`tools/mcp_tool.py` 三传输(stdio/HTTP/SSE)。官方立场 = N×M 留给用户 + "smallest useful surface" 过滤 + 信任 catalog(`hermes mcp catalog/install`,registry 非 aggregator)。
- Claude Code:`claude mcp add --transport http`,HTTP 为官方推荐传输;SSE 已弃用。
- Codex:`codex mcp add --url`,Streamable HTTP 一等公民;**不支持 SSE**;Issue #25750 实证接 gateway registry。

**→ 决策分两层(别混):**

| 层 | 内容 | 性质 |
|---|---|---|
| **L1(拍定·不变·权威)** | 一个 Streamable HTTP `/mcp` 端点,三客户端各自 `url` 指向它 | 三家官方文档共同证实,N×M→(3+M) |
| **L2(产品·可逆·像 ORM 换库)** | 端点背后具体跑哪个 gateway 实现 | 换它不动任何客户端 |

**硬指标(三客户端反推):gateway 必须说 Streamable HTTP**(Codex 不支持 SSE、CC 弃用 SSE)→ 淘汰一切 SSE-only。

**L2 选定 = agentgateway**(`github.com/agentgateway/agentgateway`),理由按 OC 命门对打(见 §7 附录)。**RBAC 焊「对外发布类工具只放给脑/信息交互官,读类/工具类放给手」**——这是 B 线的治理咽喉,把"对外经脑"从自觉变机器强制。

## 5. L1/L2/L3 分层 + N×M→N+M

```
L1  Hermes 脑(唯一自维护的 moat,"增强生态的能力"在这)
       │  既持 A 线入站 adapter,又是信息交互官决策
L2  CC / Codex 手
       │   ├─(读/工具)→ 调 L3-B
       └───┼─(对外发布)→ 不直调,经 L1 决策
L3  社区 gateway/aggregator(哑 infra,只 deploy/跟版,glue-only):
     ├ A 线 comms : Hermes 原生 adapter + LangBot(微信)
     ├ A 线 content: RSSHub
     └ B 线 tools  : agentgateway(一个 /mcp 端点)→ 背后 lark-mcp / 各 SaaS-MCP
```

- **维护面 N×M→N+M**:不是"每个 app 接到每只手"(N×M 膨胀),而是"平台/工具接一次(在 L3)+ 客户端接一次(接 L3)"。加平台 = A 线挂连接器或 B 线从目录启用,**Hermes/手的接入面恒定**。
- 业界佐证:Composio MCP Gateway · IBM ContextForge · Matrix/Beeper(IM 桥)· Courier/Knock(出站 fan-out)· ESB/iPaaS(老原理)。点对点直连被业界明确批为 brittle/insecure/unmanageable。

## 6. 现状链路 + 迁移(从自缝 glue → 收敛)

**现在系统里飞书共 4 条链路,全是自缝 glue,没一条走原生:**

| # | 链路 | 方向 | 实现 | 迁移去向 |
|---|---|---|---|---|
| ① | `brain-mcp/lark_notify.py` 推送器 | 出站 | stdlib→tenant_token→im/v1,固定群(MongoAI) | **保留**(零 LLM 通知,bridge 新卡/报告;但"回原群"由 A 线总线接管) |
| ② | `oc-lark-mcp`(lark-mcp 手) | 双向 | MCP server,tenant 身份 | **保留** = B 线手共享发飞书/文档的工具 |
| ③ | LangBot 入站(oc-langbot + oc-forward + oc-inbox-watcher) | 入站 | LangBot 收→哑管写 inbox→消费落卡 | **飞书段退役**(原生 adapter 替);**个人微信段保留** |
| ④ | `oc-inbound-mcp`(recall_inbound) | 入站(按需) | MCP 拉取 | **保留** = 手读入站的共享只读 |

**被收编的 glue:** ADR-0043 的 `external/mcp/inbound/router.py`(信任/访问/Rule-of-Two 确定性门)从"独立消费者前置"移成**信息交互官 charter 内的安全地板 + 原生 `allowed_group_users`**;`oc-content-intel` 策展 workflow(截图→VLM→评估报告→notebook)保留,变成信息交互官判定"值得分析的内容"时调用的一个 B 线 workflow。

## 7. 落地进度 + 待落地(2026-06-23 实测更新)

> ✅=已 live 验证 · 🟡=已备好待执行(有阻塞,见下)· 🔴=硬门待创始人

**✅ B 线 agentgateway 全链路 PASSED**:`external/gateway/agentgateway/`(config+compose+testsrv+smoketest)。2 路 remote MCP backend 聚合成一个 `/mcp` 端点 → 客户端枚举 `['alpha_echo','alpha_add','beta_echo','beta_add']`(扁平+前缀分组实证)+ 路由正确。覆盖容器网/host口8955/compose/Admin UI :15000。

**✅ ④ live Hermes(L1 真客户端)接 agentgateway**:`config.yaml` `mcp_servers.gw.url: http://oc-agentgateway:3000/mcp`(playwright 后);`hermes mcp test gw` → ✓ Connected 77ms / 4 工具发现;重启 hermes-agent 干净启动、运行态生效、全栈健康。config 备份 `config.yaml.bak-pre-agentgateway-*`。

**🟡 ⑤ A 线原生飞书往返 —— 已查实两个真阻塞,需创始人解:**
- **同 app 长连接冲突(已实测确认)**:LangBot 正用飞书 app `cli_aaac0abee2b8dbd3` 长连接收事件;原生 adapter 用**同 app** 起第二条长连接会**互踢**,打断当前能用的 LangBot 入站。→ 安全做法二选一:**(a) 给信息交互官用独立飞书 app**(推荐,零 downtime)/ **(b) 先停 LangBot 再起原生**(接受切换期飞书入站 downtime)。
- **往返需真人**:配 `FEISHU_APP_ID/SECRET`(+ webhook 模式才需 `ENCRYPT_KEY/VERIFICATION_TOKEN`;长连接模式不需)+ `orchestrator_profile: 信息交互官` + 重启 hermes → **创始人真发一条飞书消息**看原生回原群。我代替不了发消息。
- 信息交互官 profile(charter:甄别/路由/回复/归档 + RBAC 对外经脑)= 待写的 OC 工件(不在本轮 live 改 roster,避免 CI 漂移)。

**🔴 ⑥ 删 live 自缝入站管线 —— 依赖 ⑤,硬门:** `oc-inbox-watcher` 是**当前唯一在用**的飞书入站路径(已确认),原生飞书验通前删它=切断飞书入站。删除顺序:⑤ 原生飞书验通 → 切流量 → **先 stop 后 rm**(可逆)`oc-inbox-watcher` + `oc_inbox_consume/router/policy/inbox/feishu_push`;`oc-inbound-mcp`(recall)按 §6 重估;LangBot 降级为微信/公众号连接器(forward → 原生 webhook adapter)。

**🟡 个人微信连接器**:LangBot 降级为只接原生没有的平台(微信/公众号/钉钉),forward 改 POST 到原生 `gateway/platforms/webhook.py` → handle_message。

## 8. 附录:B 线 gateway 选型(2026-06-23 横评结论)

**三选一短名单(全部纯 OSS 自托管 + Streamable HTTP + 大厂/基金会背书):**

| 选项 | 背书 | 语言 | 为何 | 何时选 |
|---|---|---|---|---|
| **agentgateway** ★选定 | **Linux 基金会**(中立,结构性抗弃坑)· 163 贡献者(最多) | Rust(单二进制低占用,合 2核7.4G) | 不锁死 + 小机器 + config-as-code + 285 issue 范围干净 + 有 Admin UI/Playground | 深治理默认 |
| IBM ContextForge | IBM 自有 · 16万用户实战 | Python/FastAPI(同 Hermes 栈) | 更久经 + Admin 控制台 + 显式 A2A/REST 联邦;唯一刺眼=1202 open issue | 要"Python 同栈可改 + 更成熟控制台"时,同 URL 后换 |
| Docker MCP Gateway | Docker 自有 | Go | 最快冒烟 + Catalog 社区策展分类 + 容器隔离 | 只要"快速起步/社区已分好类目录" |

**横评剔除(别当核心基建):** bifrost(6k★但真身 LLM 网关非纯 MCP)· klavis(YC 商业平台)· Lunar MCPX(治理 RBAC/审计锁付费墙=open-core 陷阱)· MetaMCP/MCPJungle(无金主,弃坑风险)· Smithery(registry 非网关,社区未审)· ~~mcgravity~~(已改成 TUI,作为 MCP 代理已废)。

**"接一个相当于都有"的诉求(社区已分类目录)** = meta-MCP/策展目录能力:Docker MCP Catalog(自托管策展)/ Composio Rube(10k 工具,但托管=token 离机,与核心私域有张力)/ Smithery Toolbox(社区未审)。**不是 MetaMCP**(要自建 namespace)。可作为 B 线 gateway 背后的 server 来源。

> 注:这是 OC 当前状态设计。决策的不可变增量见 [ADR-0044](../adr/0044-external-info-interaction-two-planes-hub-and-mcp-gateway.md)(取代 0042/0043)。
