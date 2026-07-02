---
doc: runbook
title: "接订阅省钱:OAuth-Haiku shim"
status: current
summary: "OAuth-Haiku shim"
last_reconciled: "2026-07-03"
---

# 接订阅省钱:OAuth-Haiku shim

想用 Claude 订阅(Max)替大脑省钱。**注意:不是 `--claude-login`** —— 那条已被 Anthropic 封死,
实测结论:

- CLIProxyAPI 的 `--claude-login` 走 `console.anthropic.com` 换 token,被 Cloudflare 人机校验挡死(403);
  且它接不进 `claude setup-token` 的长效 token。**订阅不走 cli-proxy-api。**
- Anthropic 服务端按**模型档位**分流:**只有 `Haiku 4.5` + tools + OAuth 进 Max 车道**;
  Opus/Sonnet 带 tools 会被甩进 overage(400)。判据:响应带 `anthropic-ratelimit-unified-*` 头 = 走 Max 车道。

所以订阅这条单独用 [`external/router/oauth-haiku-shim/`](../external/router/oauth-haiku-shim/):大脑 → shim → `api.anthropic.com`,
shim 注入 `Bearer` + `anthropic-beta: oauth-2025-04-20`,token 只活在 shim 进程、**不进大脑**。

## 一次性:出 token(宿主,需订阅)

```bash
claude setup-token          # 浏览器授权 → 打印 sk-ant-oat01-…(约 1 年长效串,可手动 copy 到 VPS)
```

## 起 shim + 接大脑

```bash
cd external/router/oauth-haiku-shim
cp .shim.env.example .shim.env          # 把 token 填进 CLAUDE_CODE_OAUTH_TOKEN(.shim.env 已 gitignore)
set -a; . ./.shim.env; set +a
python3 oauth-haiku-shim.py             # 起在 127.0.0.1:8788

# 自测:有 unified 头 = 走 Max 车道(429 也算通,只是 5h 额度满了)
curl -s -D- http://127.0.0.1:8788/v1/messages -H 'content-type: application/json' \
  -d '{"model":"x","max_tokens":32,"tools":[{"name":"t","description":"d","input_schema":{"type":"object"}}],"messages":[{"role":"user","content":"hi"}]}' \
  | grep -i ratelimit-unified
```

让大脑主力走它:把 Hermes 的 Anthropic `base_url` 指向 `http://127.0.0.1:8788`(模型 = Haiku)。
兜底 / 复杂编排仍走 `cli-proxy-api` 的 `brain-model`(sonnet 计量),webui 下拉逐对话切。

> ⚠️ Haiku(订阅)与 Claude Code(手)共用同一个 Max 的 5h 窗口,高峰互抢 —— 兜底那条留着。
> 详见路由功能区说明:[`external/router/README.md`](../external/router/README.md)。
