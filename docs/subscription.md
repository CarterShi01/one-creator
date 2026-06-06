# 订阅接入 —— ⚠️ 已移除(OAuth-Haiku shim 被禁用)

> **不要用 Claude 订阅(Max)的 OAuth token 当自动化 API 后端。** 这违反 Anthropic 使用条款,
> 本项目曾因此**被封号**(见大脑记忆 `oauth-haiku-shim-caused-account-ban`)。

## 发生了什么
早前有一条 `external/router/oauth-haiku-shim/` 链路:把 `claude setup-token` 产出的订阅 OAuth token
(`sk-ant-oat01-…`)注入 `Authorization: Bearer` 转发到 `api.anthropic.com`,让大脑走订阅"省钱"。
**该做法把订阅当成了自动化 API 后端 → 触发封号。** 已于本次彻底移除:
- 删除 compose 服务 `oauth-haiku-shim`、源码 `oauth-haiku-shim.py`、`scripts/shim-up.sh`、`.shim.env(.example)`;
- 磁盘上的活 token 文件 `.shim.env` 已 `shred` 抹除。

## 你仍需手动做(Anthropic 侧,我无法代劳)
1. **撤销那个 OAuth token**:登录 [claude.ai](https://claude.ai) → 账户/设置 → 撤销 `claude setup-token` 产出的长效 token。
   (删本地文件**不会**让 token 失效,必须在 Anthropic 侧吊销。)
2. 若账号有异常告警,按 Anthropic 指引处理。

## 现在大脑/手怎么调模型(正道)
**只走计量 API key,经 `cli-proxy-api`**(`external/router/cli-proxy-api/`,本地 `:8317`):
- 当前 `hermes-home/config.yaml` 的 `model.default: tc-code` → 腾讯 LKEAP(有 key、即用);
- 需要别的 provider(Anthropic 计量 key / OpenAI / DeepSeek…)在 `cli-proxy-api/config.yaml` 配,统一出 `:8317`。

> 路由功能区说明见 [`external/router/README.md`](../external/router/README.md)。
> **订阅(Max)只在交互式终端里给"人"用,不接进任何自动化后端。**
