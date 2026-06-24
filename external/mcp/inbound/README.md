# `inbound/` — 脑侧入站子系统(push 消费者 + pull MCP,ADR 0042)

- **类型**:脑侧入站子系统 · **IM-无关**(读所有 connector 汇入的同一 inbox)。两脸,共享 `inbox_reader`:
  - **pull** = `oc-inbound-mcp`(HTTP MCP 常驻服务,tailnet 鉴权):Hermes 对话里**按需查**入站日志。
  - **push** = `oc-inbox-watcher`(inotify 常驻):新素材**主动**落卡 → oc-revolution 分析。
- **被谁用**(pull):**Hermes 本体**(对话里感知外部消息)· 创始人座舱 · 需要的执行手(按 label 配)。
- **场景**:对话里问「MongoAI 群最近转发了什么」「近 24h 有哪些抖音链接进来」→ Hermes 调 `recall_inbound`。
- **状态**:✅ pull MCP 已 LIVE(Hermes 已注册 + 真 MCP 往返验过)· push 同栈常驻 · **成本**:零 LLM/零 token(纯读 JSON;push 落卡也零 LLM,分析才花)。

## 收口:连接器 / 总线 / 脑侧子系统(三层)
- **连接器**([`../langbot/`](../langbot/README.md)):持飞书长连接 + oc-forward 插件**写 inbox**。纯哑管。
- **总线**:`../langbot/inbox/`(connector 写 → 脑侧读;留存 + `_processed/` 归档不删)。
- **脑侧子系统(本目录)**:push + pull 两脸,**共享 `inbox_reader.py`**(inbox 路径解析 + URL 抽取一处真相)。

## 为什么 pull 是独立外围 MCP,而不是塞进 brain-mcp
brain-mcp 的 MCP 面**只给外部手 + 创始人座舱**用 —— **ADR 0009:Hermes(脑)不消费 brain-mcp**。
要让**脑本体**在对话里拥有「外部消息感知」,就得是一个 **Hermes 可注册、手也可配的外围 MCP**(同 `lark/` `asr-tts/`)。

> 业界共识(ADR 0042 调研):MCP 协议本质是 **pull**,做不了主动唤醒;主动感知靠 MCP 之外的 trigger
> (= push 消费者落卡 → dispatcher)。故 pull 与 push 是两条互补管线,不是一条。

## 组成
| 件 | 脸 | 作用 |
|---|---|---|
| `inbox_reader.py` | 共享 | inbox 路径解析 + URL 抽取 + 只读查询(recent/groups);push/pull 都 import 它 |
| `server.py` | pull | FastMCP HTTP 服务,暴露 `recall_inbound` / `inbound_groups` |
| `oc_inbox_consume.py` | push | inotify 监 inbox → `workflow.py instantiate` 落卡 → 归档(`--watch`) |
| `docker-compose.inbound.yml` | — | `oc-inbound-mcp`(pull)+ `oc-inbox-watcher`(push)两服务 |
| `selftest_inbound.py` | — | reader 读取/过滤/汇总/容错单测 |

## 工具(pull MCP)
| 工具 | 作用 |
|---|---|
| `recall_inbound(group?, since_hours?, query?, limit=30)` | 某群(或全部)最近入站素材,按时间倒序 |
| `inbound_groups()` | 哪些群有动静:每群条数 + 最近时间(先拿 group id) |

数据源 = connector 写、push 消费者归档的 inbox JSON(`../langbot/inbox/` + `_processed/`,留存不删)。

## 部署(创始人 L6:改正在跑的栈)
```bash
# pull MCP + push 消费者 一起起(复用 hermes-agent:cc 镜像):
docker compose -f docker-compose.yml -f external/mcp/inbound/docker-compose.inbound.yml \
  --profile inbound up -d oc-inbound-mcp oc-inbox-watcher
```
- pull MCP 只发布在 `OC_TS_IP:8933`(零公网);tailnet 成员即鉴权,无 token。
- **注册给 Hermes**:Hermes `config.yaml` 的 `mcp_servers` 加 `oc-inbound`(url `http://oc-inbound-mcp:8933/mcp`,
  走 hermes-net 容器名)→ 重启 hermes-agent。已落 `team/core/resources.yaml` 的 mcp 条目(gen-profiles 可注入手)。
- **漫游手**:`claude mcp add oc-inbound --transport http http://<OC_TS_IP>:8933/mcp`。

## 自测
`python3 external/mcp/inbound/selftest_inbound.py`(纯 stdlib,覆盖读取/过滤/汇总/容错)。
真相源:ADR 0042 · 入站 connector 见 [`../langbot/README.md`](../langbot/README.md)。
