# `langbot/` — 多 IM 入站感知前门(D 类执行手 · 入站方向)

> 7 类执行载体里的 **D「常驻/事件驱动」**(super-team-map §4.2)——但方向与 [`../n8n/`](../n8n/README.md) 互补:
> n8n 偏**出站编排 + 跨系统事件总线**;LangBot 专做**多 IM 入站归一化前门**(IM 平台 → 归一事件 → 交回大脑)。
> 总表见 [`../README.md`](../README.md)。命中对外/花钱/删数据 → L6 七类硬门(super-team-map §6.2)。

## 是什么 · 为什么 CC / lark_notify 替不了
**LangBot = 自托管的多 IM ↔ Agent 前门**(OSS,[langbot-app/LangBot](https://github.com/langbot-app/LangBot),16k★,Apache-2.0)。
常驻监听多个 IM 平台的**入站消息**,归一成统一事件,再路由到外部 agent/工作流。

- **`lark_notify.py` 替不了**:它是**只出站**(脑 → 飞书发通知)。本目录解决的是**入站感知**(飞书群里一条转发 → 脑能感知到)。
- **CC 替不了**:CC 请求驱动 + 短命,不常驻、不监听事件(同 n8n 那条理由)。
- **为什么不自写飞书长连接适配器**:LangBot 已把「归一化事件 + N 平台 adapter」做成成品,飞书/微信全系/钉钉/QQ/海外 IM 入站全包。未来加平台 = 配一个 adapter,不重写。glue-only + 别造轮子。

## OC 里只当「哑管」,不当第二个脑(铁律)
LangBot 自带 LLM 路由 / RAG / Agent / 沙箱(`box`)。**OC 一个脑(Hermes),这些一律不用**:
- 部署**只起 `langbot` 核心**,**不开 `--profile all`**(那会拉起 `box` 沙箱 + 挂 `docker.sock` = 它的 agent 脑,正是我们不要的)。
- bot 不绑任何 LLM pipeline;**装一个转发插件**(event listener):命中入站消息 → 调 OC(`workflow.py instantiate` / brain-mcp 落卡)→ `prevent_default` 抑制 LLM 回复。
- 因此**零 LLM token、不撞 ADR 0018 的 6-15 计量线**(它只感知 + 落卡,真正分析由现有 oc-revolution 手做)。

## 飞书入站 = 长连接(零公网暴露,守永不公网铁律)
LangBot 飞书 adapter **默认 WebSocket 长连接**(bot 主动外连飞书收事件),**不需要公网回调 URL** →
契合 core-exposed-security-zoning「核心机永不公网」。(webhook 模式要 `enable-webhook:true` + 公网端口,**不用**。)
飞书后台需:① 事件订阅开「接收消息」② 权限开 `im:message` 读 ③ bot 在目标群(MongoAI 群已在)——**这步是创始人在飞书控制台做的人工门**。

## 与 n8n / Hermes Kanban 的边界(三者互补,不重叠)
- **LangBot** = 多 IM **入站归一化前门**(感知:一条群消息 → 一个归一事件)。
- **n8n** = 跨系统**出站编排 + 非 IM 事件总线**(出站副作用、定时、监控)。
- **Hermes Kanban** = 跨角色**任务 DAG 编排**(要 LLM 判断的协作)。
- 衔接:LangBot 感知到料 → **落 Kanban 卡 / 触发 workflow** 把活交回大脑 → oc-revolution 分析 → 报告写 notebook + `lark_notify` 回推。

## 组成(收口后:本目录 = 纯连接器)
| 件 | 作用 |
|---|---|
| `plugins/oc-forward/` | LangBot 哑管插件:群消息 → 抽文本/链接 → 写 inbox JSON → `prevent_default`(抑制 LLM) |
| `inbox/` | 共享 inbox 卷(连接器写 → 脑侧读)。运行时数据 gitignore,只留占位 |
| `docker-compose.langbot.yml` | compose 覆盖片:**纯连接器** `langbot`+`langbot_plugin_runtime`(无 box) |

> **脑侧入站子系统已收口到 [`../inbound/`](../inbound/README.md)**(ADR 0042):push 消费者
> `oc_inbox_consume.py`(原在本目录)+ pull MCP `server.py` 两脸同处、共享 `inbox_reader.py`。
> 本目录只剩**连接器**(持飞书长连接 + 插件写 inbox)。分析 DAG = `../../../workflows/oc-content-intel.yaml`。

数据流(全程 push,零轮询):`飞书群 @OrgBot 转发 →(长连接)→ langbot → oc-forward 插件即时写 ./external/mcp/langbot/inbox/<msgid>.json → inotify 即时触发 oc-inbox-watcher → workflow → oc-revolution → notebook + lark_notify`

## 部署 runbook(🔴 起停 = L6「改正在跑的栈」硬门 → 创始人执行)
1. **飞书后台**(✅已做+实测,2026-06-23):事件订阅=长连接 + `im.message.receive_v1`;权限 **`im:message.group_at_msg:readonly`(获取群组中用户@机器人消息)** + `im:message.p2p_msg:readonly`(单聊);发版 v1.0.2。
   - ⚠️ **关键坑(实测踩中并修复)**:群里收 @机器人消息的事件**必须**开 `im:message.group_at_msg:readonly` —— `im:message:readonly` 只是 API 读 scope,**不**触发事件投递。只加后者时事件日志为空、长连接收不到;加了 group_at_msg 后立刻收到(免审,即时生效)。
   - **交互模型 = @机器人**:转发素材进群时**要 @OrgBot**(免审、已验证)。「不@、读群内全部消息」需更重的群历史权限(可能需管理员审核),本期不做。
2. **起服务**(复用根 `.env` 的 `LARK_APP_ID/SECRET/NOTIFY_CHAT_ID`):
   ```bash
   docker compose -f docker-compose.yml -f external/mcp/langbot/docker-compose.langbot.yml \
     --profile langbot up -d langbot langbot_plugin_runtime
   docker compose -f docker-compose.yml -f external/mcp/langbot/docker-compose.langbot.yml \
     up -d hermes-agent   # 让脑挂上 inbox 卷(合并追加,--force-recreate 若已在跑)
   ```
3. **WebUI 配飞书 adapter**(`http://127.0.0.1:5300`,VPS 经 `ssh -L 5300:127.0.0.1:5300`):加飞书机器人 → 填 `app_id/app_secret`(= .env)→ 订阅方式选**长连接** → bot name 填 `OrgBot-v1`(须与飞书 app 名一致)→ 该 bot 的 pipeline **不绑 LLM**。
4. **启用插件**:WebUI 插件页启用 `oc-forward`,配 `group_id`=MongoAI 群(`oc_e40b25ffbbf3095c54c91dd5af20c4c7`,或留空走 env `OC_LARK_GROUP`)。
5. **脑侧入站子系统**(收口到 [`../inbound/`](../inbound/README.md)):起 push 消费者 `oc-inbox-watcher`
   (inotify 常驻、**无 cron**)+ pull MCP `oc-inbound-mcp`:
   ```bash
   docker compose -f docker-compose.yml -f external/mcp/inbound/docker-compose.inbound.yml \
     --profile inbound up -d oc-inbox-watcher oc-inbound-mcp
   ```
   inbox 一来文件 → push 立刻 `workflow.py instantiate` 落卡;pull MCP 供 Hermes 对话里查入站日志。
6. **建板**:`hermes kanban boards create oc-content --default-workdir /workspace/oc-content`(workflow 落卡的目标板)。

## 测试进度(2026-06-22/23)
- ✅ `oc-content-intel.yaml` 校验过(topology/role/skill);`workflow.py show` 通过。
- ✅ 消费者单测:链接素材落卡 / 短文跳过 / 坏 JSON 留 inbox 重试 / 归档去重。
- ✅ 插件:py_compile + helper 单测(抽文本/链接、msgid 去重)。
- ✅ compose 合并校验:langbot+runtime 在 hermes-net、**无 box**、脑挂 inbox。
- ✅ **集成测**:真插件 → inbox(JSON 契约)→ 真消费者 → `workflow.instantiate`,`prevent_default` + 群过滤 + 去重归档 全过。
- ✅ **飞书长连接 LIVE**:`lark-oapi` 探针用真 app 凭证连上 `wss://msg-frontier.feishu.cn/ws/v2` —— 证实飞书后台配置 + 长连接 + 订阅全通。
- ✅ **真·用户消息端到端 LIVE(2026-06-23 实测过)**:真人在 MongoAI 群 @OrgBot 发带抖音链接的消息 → 长连接收到 `im.message.receive_v1` 事件(`chat_type:group`,content 含抖音链接,sender_type:user,mentions:OrgBot);并验证插件 `_links` 能从该真实 payload 抽出抖音链接。**入站传输全链路坐实**。(踩坑+修复见上「关键坑」。)

**状态**:⭐ 代码全建 + 自测全过 + **飞书入站端到端 LIVE 验证通过**。剩:创始人 L6 上栈(起 langbot+runtime+oc-inbox-watcher、配 WebUI lark adapter、建 oc-content 板)即接通生产。真相源:ADR 0042。
