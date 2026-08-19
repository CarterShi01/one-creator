# `external/mcp/` — 手的 MCP 工具区

手(Claude Code 等)要拿到「浏览器 / 文件 / 抓取…」这类工具能力,都经 **MCP server** 接进来。
**这是个「功能区」,不是单个工具**:按工具分子目录,每个子目录一台 MCP server,
**具体用哪台、是 OSS 还是自研随时可换** —— 上层只认"网络上有个 MCP 端点能调",不绑定实现。

> 设计原则(承接 `docs/design/README.md` 的 glue-only / 不锁死):同一作用进同一功能区;能换的就别焊死。
> 跟 [`../router/`](../router/README.md) 同形 —— router 是「调模型」的功能区,这里是「调工具」的功能区。

## 组件一览

| 子目录 | 作用 | 来源 | transport / 消费者 | 端点 / 拉起方式 | 配置在哪 |
|---|---|---|---|---|---|
| `playwright/` | **浏览器自动化**(开页、点选、填表、截图、读 DOM/可达性树) | 第三方 OSS 微软官方 `mcr.microsoft.com/playwright/mcp`(钉 digest) | **HTTP / 常驻服务** | 内网 `http://playwright-mcp:8931/mcp`(宿主调试 `127.0.0.1:8931`) | 根 `docker-compose.yml` 的 `playwright-mcp` |
| `lark/` | **飞书**(收发 IM、日历、读文档/wiki/多维表格) | 第三方 OSS `@larksuiteoapi/lark-mcp`(从 `infra/build/lark-mcp/` build,vendor 官方含 gnome-keyring) | **HTTP 常驻服务**(用户身份) | 内网 `http://lark-mcp:3000/mcp`(无宿主端口) | `docker-compose.yml` 的 `lark-mcp` + 根 `.env` 凭证 + named volume `lark-data` |

> 两台都是 **HTTP 常驻服务 → 注册给大脑(Hermes config.yaml 的 mcp_servers)**,但消费者口径上
> playwright 也注册给「手」(下面那节讲)。lark 用**用户身份**(OAuth + 持久令牌),首次需一次登录,
> 细节 + runbook 见 [`lark/.gitkeep`](lark/.gitkeep) 和 [`docs/hand-lark.md`](../../docs/hand-lark.md)。
> (lark 最初是 stdio 子进程,为拿持久用户身份改成了服务容器。)

## 接入路线图:7 类执行载体 → 工具(China 版,标 role + 场景)

> 对应 [`docs/super-team-map.md`](../../docs/super-team-map.md) §4.2 的 7 类执行载体。**已接=本目录有服务;⭐现在/GTM/占位=规划**。
> 每个工具一子目录,细节在各自 `README.md`;命中**对外发送/花钱/删数据 → L6 七类硬门**(super-team-map §6.2)。

| 工具(子目录) | 类 | 被哪个 role 用 | 场景举例 | 状态 | 许可/成本 |
|---|---|---|---|---|---|
| `playwright/` | A/D | qa · researcher · market-researcher | qa 跑小程序/H5 e2e;researcher 抓竞品页 | ✅已接 | OSS 免费 |
| `lark/`(飞书) | C | chief-of-staff · cto · support · all | 日报推飞书群;读飞书文档当上下文;建日程 | ✅已接 | OSS 免费(自托管) |
| `n8n/` | **D** | cto · chief-of-staff · growth · support | 反馈闭环/发布流水/监控告警/数据日报(详见 n8n/README) | 紧接着 | 自托管免费(fair-code) |
| `mongolian/` | F | **mongolist** | 校验整形/FVS-MVS;竖排渲染 PNG;Menksoft↔Unicode | ⭐现在(护城河) | 自建,免费 |
| `asr-tts/` | F/B | dev(集成)· qa/mongolist(测) | 用户语音→文本;蒙文→朗读音频 | ⭐现在 | 供应商按量计费 |
| `mt-zh-mn/` | F | dev · mongolist | 汉→传统蒙文机翻草稿 | ⭐现在 | 供应商按量计费 |
| `image-gen/` | B | designer · content-writer | 祝福图背景生成(竖排文字另由 mongolian 叠) | 内容期 | 自托管(GPU)免费/托管按张 |
| `posthog/` | E | data · growth · pm | 看小程序留存/漏斗;事件分析 | 有用户后 | 自托管免费 |
| `wechat-mp/`(微信公众号) | C | content-writer · social-media | 公众号草稿推送(**发布=HITL**) | GTM 期 | 官方 API 免费,人工门 |
| `xiaohongshu/`(小红书) | C | social-media | 种草笔记草稿/发布(**HITL**) | GTM 期 | OSS 免费,违 ToS 风险 |
| `douyin/`(抖音/视频号) | C | social-media | 短视频发布(无开放 API,cookie) | 占位 | — |
| `ads-cn/`(巨量/腾讯/聚光/百度) | C | growth · marketing-lead | 投放计划草稿(**投放=花钱硬门**) | 占位 | API 免费,广告费=真实支出 |
| `pay-cn/`(微信支付/支付宝) | C | dev(集成)· finance(对账) | 收款/对账(**收款=money 硬门**) | 占位 | 手续费,money 门 |

> CLI 类手(Claude Code / gh / Codex / 视频渲染)在 [`../cli/`](../cli/README.md);会计(金蝶/用友)对口中国税务,交 human(`accounting`),不在此建手。

### 为什么这些是 China 版(不是 Buffer/Stripe/Google Ads)
国内生态必须换栈,西方默认件大多在国内不展业/不支持:
- **社媒**:不是 Twitter/Instagram/Buffer → **微信(公众号/视频号/小程序/朋友圈)· 小红书 · 抖音 · B站 · 知乎 · 微博 · 快手**。Buffer/Postiz 不支持国内平台;国内多靠 **cookie 自动化**(小红书/抖音无开放发布 API)或**官方 API**(公众号有)。
- **广告**:不是 Google/Meta/国际 TikTok → **巨量引擎(字节:抖音/头条)· 腾讯广告(微信/朋友圈)· 小红书 聚光/蒲公英 · 百度营销 · 快手磁力**。
- **支付**:不是 Stripe(国内不展业)→ **微信支付 · 支付宝**。
- **分析**:PostHog 可**自托管**(数据留境内,合规友好);或 **友盟+/神策/GrowingIO**。
- **IM/通知**:**飞书(已有)· 企业微信 · 钉钉**。
- **会计**:西方 OSS 不对口中国税务 → **金蝶/用友 + 人**(`accounting`=human-only)。

## 拓扑:为什么是「网络服务」而不是「stdio 子进程」

MCP server 有两种跑法:① 客户端把它当子进程 `stdio` 拉起;② 它自己当常驻 HTTP 服务,客户端连 URL。
**本栈一律选 ②**(playwright、lark 都是独立服务容器);只支持 stdio 的件就 vendor 它官方的服务镜像
(lark 就是这么做的——官方 Dockerfile 带 gnome-keyring,`--mode streamable` 暴露 HTTP)。

playwright 这台选 **② HTTP 常驻服务**,理由:
- 手(Claude Code)跑在 `hermes-agent` / `hermes-webui` **容器内**;浏览器(Chromium)很重,
  不该塞进大脑容器里当子进程 —— 单独一个容器隔离干净,崩了不连累大脑。
- 多个手 / 多会话共用同一台 server(同 router 的复用思路)。
- 钉 digest 的预构建镜像,**只配置不 build**(同 cli-proxy-api / silverbullet)。

服务定义在根 `docker-compose.yml` 的 `playwright-mcp`,挂在 `hermes-net`,手在内网用
`http://playwright-mcp:8931/mcp` 直达;宿主 `127.0.0.1:8931` 仅供调试。

## 给手注册(让 Claude Code 用上)

MCP 注册落在手的配置里 —— 即 `CLAUDE_CONFIG_DIR`(= `hermes-home/claude-code/`,**大脑自己的 git 仓**,
不在本 repo)。所以这里只给"怎么注册",真正的写入在 hermes-home 侧执行一次即可。

**法一(推荐):在大脑容器里跑一行 CLI**(user scope,所有 workspace 通用):

```bash
# 进任一带手的容器(agent 或 webui 都行,共用同一份 hermes-home/claude-code)
docker compose exec hermes-agent \
  claude mcp add --transport http --scope user playwright http://playwright-mcp:8931/mcp
# 核对
docker compose exec hermes-agent claude mcp list
```

**法二:直接写 JSON**(写进 `hermes-home/claude-code/.claude.json` 的 `mcpServers`):

```json
{
  "mcpServers": {
    "playwright": {
      "type": "http",
      "url": "http://playwright-mcp:8931/mcp"
    }
  }
}
```

> 注册项随 hermes-home 的 git 备份到 oc-brain-bus,换机重放即可,不必重配。

## 换壳 / 加工具

- **换浏览器实现**(如改 `browser-use` / `browserbase`):换 `playwright/` 这台 server + compose 服务,
  手侧只改注册 URL,其余无感。
- **加新工具**(filesystem / fetch / DB…):在本目录开新子目录 + compose 加一台 server + 给手注册,照本模板。
