# `rsshub/` — 订阅入站感知前门(连接器②:RSS 轮询 → inbox)

> ADR 0042 入站感知系统的**第二个连接器**(连接器①=[`../langbot/`](../langbot/README.md) 多 IM 转发;
> ②=本目录 RSSHub 订阅)。三层架构同 langbot:**连接器(写 inbox)→ 总线([`../langbot/inbox/`](../langbot/))
> → 脑侧入站子系统([`../inbound/`](../inbound/README.md))**。本目录只建**连接器**,下游全复用、零改。
> 总表见 [`../README.md`](../README.md)。起栈=L6 七类硬门 → 创始人执行。

## 是什么 · 为什么补 LangBot
**RSSHub = 自托管的「万物皆可 RSS」多平台 feed 生成器**(OSS,[DIYgod/RSSHub](https://github.com/DIYgod/RSSHub),~45k★,AGPL-3.0)。
对一个订阅的号/话题(B站 UP 主、Reddit 板块、抖音用户、公众号…)生成标准 RSS feed,**feed item 本身就是文本**(标题+摘要)。

- **subscribe 模式,补 LangBot 的 IM-forward**:
  - **连接器①(LangBot)= 临时/推送**:人手动刷到一条素材,@OrgBot 转发进飞书群 → 即时落 inbox。一次性、靠人。
  - **连接器②(RSSHub)= 长期/拉取**:订阅一个**源**(某 UP 主/某板块),它**自动**把该源的新内容抓成 feed → 轮询落 inbox。常驻、无需人转发。
  - 两者写**同一个 inbox 契约**,下游消费者 `oc_inbox_consume.py` 一字不改照单处理。
- **`resolve 单链接不是它的活(铁律,别误导)**:RSSHub 是**订阅引擎**(给一个 *源* → 持续产出 *新 item 流*),
  **不**是「喂一个具体链接 → 解析出正文」的工具。要解析单条转发链接,那是 LangBot 漏斗 + 脑侧 WebFetch/ASR 的活,不是 RSSHub。

## OC 里只当「连接器」,不当脑(铁律,同 LangBot)
RSSHub 自带一些 feed 过滤/全文抓取/反爬中间件,但它**零 LLM、不路由、不分析**——天生就是哑的内容管。OC 对它:
- 部署**只起 `rsshub` 核心服务 + 一个薄 `rsshub-poller`**(轮询 feed → 写 inbox)。**不开 browserless/puppeteer 重型变体**(那是抓动态站用,按需再说),默认走轻量镜像。
- poller **纯 stdlib + feedparser、零 LLM token、不撞 ADR 0018 的 6-15 计量线**:它只感知 + 写 inbox 文件,真正分析由现有 oc-revolution 手(原生 Hermes profile)做。
- 只挂内网(hermes-net),**不公网暴露**(守 core-exposed-security-zoning「核心机永不公网」)。RSS 是 **poll**(本质拉取,无回调),不需要任何入站公网端口。

## 与 LangBot 的边界(连接器①②互补,不重叠)
| | 连接器①LangBot | 连接器②RSSHub(本目录) |
|---|---|---|
| 模式 | IM 入站转发(人 @OrgBot push) | 订阅源拉取(poller 定时 poll) |
| 触发 | 人手动转发一条 | 订阅一个源,自动持续 |
| 适合 | 临时素材、截图、一次性链接 | 长期跟的号/话题/板块 |
| 传输 | 飞书长连接(push) | RSS 轮询(pull,本质 poll) |
| 写谁 | 共享 inbox(同契约) | 共享 inbox(同契约) |

> 两者落**同一份 inbox**(`../langbot/inbox/`,经 env `OC_LARK_INBOX`,默认 `/one-creator-inbox`),
> 下游 push 消费者 + pull MCP 不区分来源(`chat_id` 携带来源名,pull 面 `recall_inbound` 可按来源分组)。

## 覆盖现实(诚实标注,别吹)
RSSHub 有几百个 route,但各平台成熟度天差地别——按需配 `feeds.yaml`,别假设都稳:
| 平台 | route 成熟度 | 注意 |
|---|---|---|
| **B站**(用户动态/视频) | ✅ 成熟稳定 | 一般无需 cookie;某些接口偶需 `BILIBILI_COOKIE` |
| **Reddit**(板块/用户) | ✅ 成熟稳定 | 海外源,容器需能出海外网 |
| **抖音**(用户文案) | ⚠️ 能跑但脆 | **需 cookie**(`DOUYIN_COOKIE`)+ 反爬,route 偶尔随平台改版失效需修;**只拿文案文本/链接,视频正文要脑侧 yt-dlp+ASR 二段** |
| **X/Twitter** | ⚠️ 脆 | 需 `TWITTER_AUTH_TOKEN` 之类,平台限制多 |
| **小红书** | ⚠️ 脆 | **需 cookie**,反爬强,route 不稳 |
| **微信公众号** | ⚠️ 靠第三方中继 | RSSHub 原生无官方接口,靠 `wechat/` 系第三方中继(如 wechat2rss/搜狗),需额外配,质量看中继 |
| **视频号** | ❌ 无 route | 平台完全封闭,RSSHub 无路;只能经 LangBot 漏斗(人转发链接)进来 |

> 总原则:**成熟源(B站/Reddit)放心订;脆源(抖音/X/小红书)配 cookie + 接受偶尔修;公众号靠中继;视频号走①不走②。**

## 数据流(全程 pull/poll,与①的 push 互补)
`订阅源 →(RSSHub 抓)→ RSS feed → rsshub-poller(feedparser 解析 + seen 去重)→ 原子写 ./external/mcp/langbot/inbox/<msg_id>.json → inotify 触发 oc-inbox-watcher → workflow → oc-revolution → notebook + lark_notify`

## 组成(纯连接器)
| 件 | 作用 |
|---|---|
| `poller.py` | 薄 RSS 轮询器:读 feeds 配置 → feedparser 解析每个 feed → 每个新 item 映射成 inbox JSON,原子写;seen-guid 去重;`--interval` 常驻或扫一遍即退 |
| `feeds.example.yaml` | 订阅源示例(成熟 route + 抖音/公众号/小红书 route 注释 + cookie 注意);真实 `feeds.yaml` 走 gitignore |
| `docker-compose.rsshub.yml` | compose 覆盖片:`rsshub`(官方镜像,钉版本)+ `rsshub-poller`(跑 poller),都在 hermes-net、不公网 |
| `selftest_rsshub.py` | 纯 stdlib 单测:feed item → inbox JSON 映射 / seen 去重 / 原子写 / 空·无链接处理 |

> **inbox 契约 + 下游消费**:与 LangBot 完全相同(见 [`../inbound/`](../inbound/README.md))。本连接器只**写**契约,
> 消费者 `oc_inbox_consume.py` / pull MCP `inbox_reader.py` **零改**就能处理 RSSHub 写的 item。

## inbox JSON 契约(与 LangBot 同一份)
```json
{"msg_id":"<feed item guid 派生·稳定唯一>","text":"<标题+摘要>","sender":"<feed 名>","chat_id":"<feed 名>","is_group":false,"links":["<item 链接>"],"ts":<epoch int>}
```
- `msg_id` = item guid/link 派生稳定值 → 消费者 `--run-id` 幂等 + 本连接器 seen 去重双保险。
- `chat_id` = feed/source 名 → pull 面 `recall_inbound` 能按来源分组(同 LangBot 用群 id)。
- `text` = item 标题 + 摘要 → 满足消费者 `_is_processable`(有链接 或 text≥8 字)。

## 部署 runbook(🔴 起停 = L6「改正在跑的栈」硬门 → 创始人执行)
1. **配订阅源**:`cp external/mcp/rsshub/feeds.example.yaml external/mcp/rsshub/feeds.yaml` 填真实 RSSHub route(`feeds.yaml` 已 gitignore)。脆源的 cookie 写进根 `.env`(`DOUYIN_COOKIE` 等),compose 会引用。
2. **起服务**(都在 hermes-net,合并根 compose):
   ```bash
   docker compose -f docker-compose.yml -f external/mcp/rsshub/docker-compose.rsshub.yml \
     --profile rsshub up -d rsshub rsshub-poller
   ```
   （脑侧入站子系统 `oc-inbox-watcher` + `oc-inbound-mcp` 与 LangBot 共用,若 ① 已起则无需再起;见 [`../inbound/`](../inbound/README.md)。）
3. **验证**:`docker logs oc-rsshub-poller`(应见 `inbox <- <id>`);inbox 出文件 → watcher 落卡 → oc-content 板出卡。
4. **建板**(与 LangBot 共用):`hermes kanban boards create oc-content --default-workdir /workspace/oc-content`(① 已建则跳过)。

## 状态
- ⭐ 代码全建 + 本地 selftest 跑过(映射/去重/原子写/空处理)。
- 🔴 起栈(rsshub + poller)= L6 创始人门,未上栈。
- 镜像 tag 钉 `diygod/rsshub:2026-06-20`(date-stamped 稳定 tag,非 latest;date 见 README 选型说明)。
- 诚实脆点:抖音/X/小红书需 cookie 且 route 随平台改版会坏;公众号靠第三方中继;视频号无 route。
- 真相源:ADR 0042。
