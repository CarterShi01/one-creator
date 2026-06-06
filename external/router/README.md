# `external/router/` — 推理路由功能区

大脑和手要调模型,都经这一层。**这是个「功能区」,不是单个工具**:按组件分子目录,每个组件做路由的一块,
**具体用什么(OSS 或自研)随时可换** —— 上层只认"有个本地端点能打模型",不绑定实现。

> 设计原则(承接根 `CLAUDE.md` 的 glue-only / 不锁死):同一作用进同一功能区;能换的就别焊死。

## 组件一览

| 子目录 | 作用 | 来源 | 本地端点 | 凭证位(gitignore) |
|---|---|---|---|---|
| `cli-proxy-api/` | 计量 **API-key** 多 provider 路由(Anthropic / 腾讯 LKEAP / OpenAI / DeepSeek…) | **第三方 OSS** `eceasy/cli-proxy-api`(钉 digest) | `:8317` (`/v1`) | `cli-proxy-api/config.yaml`、`auths/` |

> ⚠️ **曾有 `oauth-haiku-shim/` 组件,已彻底移除**:用订阅 OAuth token 当自动化 API 后端违反 Anthropic
> 条款、曾导致封号(见大脑记忆 `oauth-haiku-shim-caused-account-ban` 与 [`../../docs/subscription.md`](../../docs/subscription.md))。
> **请勿重建。** 所有模型调用统一走 `cli-proxy-api`(计量 key)。

## 谁用哪条(全部经 `cli-proxy-api`)

| 角色 | 走哪 | 为什么 |
|---|---|---|
| 大脑主力 / 兜底 / 编排 | `cli-proxy-api`(当前 `tc-code` = 腾讯 LKEAP;可配 Anthropic 计量 key) | 计量 key,合规、不依赖订阅 |
| 批量「手」活 | `cli-proxy-api` 的 DeepSeek / 腾讯 | 便宜够用 |

> **订阅(Claude Max)只在交互式终端里给"人"用,不接进任何自动化后端。**

## 加一个新路由组件

1. `external/router/<新组件>/` 建目录,放它的配置/代码;
2. 真实 key/token 落到该目录内、并加进根 `.gitignore`(凭证绝不进大脑、不进 git);
3. 来这张表加一行(作用 / 来源 / 端点 / 凭证位);
4. 让大脑或 compose 指向它的本地端点即可 —— 换实现不动上层。
