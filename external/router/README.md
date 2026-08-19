# `external/router/` — 推理路由功能区

大脑和手要调模型,都经这一层。**这是个「功能区」,不是单个工具**:按组件分子目录,每个组件做路由的一块,
**具体用什么(OSS 或自研)随时可换** —— 上层只认"有个本地端点能打模型",不绑定实现。

> 设计原则(承接 `docs/design/README.md` 的 glue-only / 不锁死):同一作用进同一功能区;能换的就别焊死。

## 组件一览

| 子目录 | 作用 | 来源 | 本地端点 | 凭证位(gitignore) |
|---|---|---|---|---|
| `cli-proxy-api/` | 计量 **API-key** 多 provider 路由(Anthropic / 腾讯 LKEAP / OpenAI / DeepSeek…) | **第三方 OSS** `eceasy/cli-proxy-api`(钉 digest) | `:8317` (`/v1`) | `cli-proxy-api/config.yaml`、`auths/` |
| `oauth-haiku-shim/` | **订阅 OAuth** → Haiku 走 **Max 车道**(零钱增量) | **自研薄 glue**(零依赖 py) | `:8788` (`/v1/messages`) | `oauth-haiku-shim/.shim.env` |

## 为什么是两个组件(而不是一个)

两条计费模型天差地别,得分开走:

1. **计量 key → `cli-proxy-api`**:有 API key 的 provider 都塞这里,统一出 `:8317`。大脑兜底 `brain-model`
   (Anthropic sonnet)、批量手用的 DeepSeek/腾讯,都走它。

2. **订阅(Claude Max)→ `oauth-haiku-shim`**:订阅想当 API 用,有两道坎(均已实测):
   - CLIProxyAPI 的 `--claude-login` 被 `console.anthropic.com` 的 Cloudflare 人机校验挡死(403),
     且它**接不进** `claude setup-token` 产出的长效 token → 所以订阅这条**不走 cli-proxy-api**。
   - Anthropic 服务端按**模型档位**分流:**只有 `Haiku 4.5` + tools + OAuth 进 Max 车道;
     Opus/Sonnet 会被甩进 overage(400)**。所以 shim 用 `FORCE_MODEL` 锁死 Haiku。

   shim 做的事极薄:把 `sk-ant-oat01-…`(`claude setup-token` 产出)注入为 `Authorization: Bearer`
   + `anthropic-beta: oauth-2025-04-20`,转发到 `api.anthropic.com`。token 只活在 shim 进程的 env,
   **不进大脑**(env 消毒)。详见 [`../../docs/subscription.md`](../../docs/subscription.md)。

## 谁用哪条

| 角色 | 走哪 | 为什么 |
|---|---|---|
| 大脑主力(kanban 聊天 + 工具) | `oauth-haiku-shim`(Haiku,订阅) | 够强当 orchestrator + 零增量 |
| 大脑兜底 / 复杂编排 | `cli-proxy-api` 的 `brain-model`(sonnet 计量) | Haiku 5h 窗口被挤爆或扛不动时顶上 |
| 批量「手」活 | `cli-proxy-api` 的 DeepSeek / 腾讯 | 便宜够用 |

> ⚠️ Haiku 经订阅和 Claude Code(手)**共用同一个 Max 的 5h 窗口**,高峰会互抢 —— 兜底那条要留着。

## 加一个新路由组件

1. `external/router/<新组件>/` 建目录,放它的配置/代码;
2. 真实 key/token 落到该目录内、并加进根 `.gitignore`(凭证绝不进大脑、不进 git);
3. 来这张表加一行(作用 / 来源 / 端点 / 凭证位);
4. 让大脑或 compose 指向它的本地端点即可 —— 换实现不动上层。
