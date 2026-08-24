> ⚠️ **历史调研档（去锚定，无现状权威）。** 当前运行架构以 `docs/design/` 为准；本文只保留事故教训。

# oauth-haiku-shim — 事后复盘(已退役 · 留作教训,勿复活)

> 这个目录**只剩这一个 README**。可运行的代码(`oauth-haiku-shim.py`)、配置模板
> (`.shim.env.example`)、compose 服务块、启动脚本(`scripts/shim-up.sh`)**都已删除**——
> 因为这条链路曾**导致账号被封**。保留目录 + 这份复盘,是为了把"当时怎么做的、为什么、
> 最后栽在哪"记清楚,**避免任何人(包括未来的我)再走一遍**。
>
> 对应大脑记忆:`oauth-haiku-shim-caused-account-ban`。

---

## 一句话

把**订阅版 OAuth token**(`claude setup-token` 产的 `sk-ant-oat01-…`)当成一个**自动化 API 后端**
来给大脑供能,违反 Anthropic 使用条款,**触发封号**。省钱链路没省成,反而赔了账号。

## 当时想解决什么(动机)

- 大脑(Hermes)要调 Anthropic 模型,但**不想让真凭证进大脑环境**(凭证不进大脑的纪律)。
- 想**省钱**:订阅(Max)里 **Haiku 带 tools 能走 Max 车道**(零增量),而按量 API 要花钱。
- router(CLIProxyAPI)只能 `--claude-login`(被 Cloudflare 挡),**接不进 `setup-token`**。
- 于是想了个"薄 glue":一个本地小代理,把订阅 OAuth token 注进请求头,让大脑的
  Anthropic 流量走订阅车道。

## 当时怎么做的(机制,留档)

一个零依赖的 Python HTTP 代理(`oauth-haiku-shim.py`),核心就是**改写请求头**:

```
大脑 / 任意 Anthropic 客户端
   │  base_url 指向 shim(http://127.0.0.1:8788)
   ▼
oauth-haiku-shim  ──注入──►  Authorization: Bearer <sk-ant-oat01-…>
                            anthropic-beta: oauth-2025-04-20
                            (可选 FORCE_MODEL=claude-haiku-4-5 锁死,防误发 Opus/Sonnet 撞 overage)
   ▼
https://api.anthropic.com/v1/messages
```

- token 只活在 shim 进程的 env(`.shim.env` 的 `CLAUDE_CODE_OAUTH_TOKEN`,gitignore,不进 git)。
- compose 里以 `profiles: ["shim"]` 挂着(默认不启,`--profile shim` 才起)。
- `scripts/shim-up.sh` 把"迁文件 + 填 token + `docker compose up -d oauth-haiku-shim` + 自测打一发"
  收成一条幂等命令。
- 实测:Haiku 走 Max 车道(200 / 429 限流头可见);Opus/Sonnet 会被甩成 overage。

## 栽在哪(教训)

1. **用订阅 OAuth token 当自动化/程序化后端 = 违反 Anthropic 条款。** 订阅是给**交互式**人用的;
   把它接成一个常驻代理给系统自动打请求,属于明确禁止的用法 → **封号**。这不是"会不会被发现"
   的概率问题,是**用法本身越界**。
2. **省下的钱 ≪ 赔进去的账号。** 为省 Haiku 的按量费,押上了整个订阅身份。一旦封号,
   交互式 + 自动化全断,迁移成本远超省的那点。
3. **"凭证不进大脑"是对的,但解法选错了。** 正确的隔离是**换计费主体**(用按量 API key 或
   第三方后端),不是**伪装订阅身份**去蹭车道。
4. **越是"聪明的薄 glue"越要先问条款。** 这条 glue 技术上很干净(40 行、零依赖、实测能通),
   恰恰因为"能通"才危险——能通 ≠ 被允许。

## 现在的正解(2026-06-15 之后,这条路已被官方招安)

Anthropic 6-15 计费改版后,**程序化用量(`claude -p` / Agent SDK)有了官方的独立信用额度池**
(Max 5x $100 / Max 20x $200,按 API 标价计)。也就是说:

- **要用订阅跑自动化 → 走官方信用池**(`claude -p` 直接就走它),不再需要任何 shim,也不越界。
- **要省钱 / 跑量 → 换非 Anthropic 后端**:大脑主力走 **Tencent LKEAP**(`router` 的 `tc-code`,
  本系统现状),或别的引擎;Anthropic 只留给高价值任务。
- **永远不要**再用订阅 OAuth token 去伪装 API 后端(本目录就是反面教材)。

> 配套:`claude -p` 的成本现在由 `team/scripts/cc-headless-guard.sh` 默认**拦死**,
> 需创始人手动开关(见该脚本与 `team/scripts/cc.sh`)。封号风险(shim)与成本风险(信用池)
> 是**两件事**,都已分别堵上。
