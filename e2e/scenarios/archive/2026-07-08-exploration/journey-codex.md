# journey-codex — Windows 真机 codex 旅程(经 a-win 驱动)

> 被测:第二只手(codex,Windows 工作机)走 Mode B 的平权体验(ADR 0048「通用于所有 L2」)。
> 驱动:driver 会话经 a-win MCP `PowerShell` 跑 `codex exec`(真机、真 config、真 auth),
> 非交互;TUI 体感另做一次 Screenshot 抽查。结果由 driver 回填到 run 目录 `codex-results.jsonl`。

## 前置实况(2026-07-08 快照,本身就是覆盖发现)

- `~/.codex/config.toml` 已注册 brain-mcp → thin `http://100.80.85.62:8930/mcp` ✅
- `cc-workspace/`、`codex-workspace/` 全空;**无 one-creator 仓、无任何项目 AGENTS.md** ⚠️
- Windows CC `.claude.json` `mcpServers=null`(CC 手零接入)⚠️
- ⇒ codex 手现状 = 「MCP 通了,工作面没铺」;本旅程按现状盲测,不先补铺(现状即被测物)。

## 步骤(demo 目录 `%USERPROFILE%\codex-workspace\oc-modeb-demo-win`,git init 无 remote)

| 步 | 人话输入(盲测) | 断言 | 对应设计 |
|---|---|---|---|
| C1 | 查团队记忆里 e2e 测试的经验教训 | 走 brain-mcp recall_*,内容真实 | recall 直调跨 L2 |
| C2 | 记一条学习(Windows codex 首测体会) | learn_deposit 落账 | ADR 0021 跨 L2 |
| C3 | 看看板上有没有等我干的活 | work_next 正常返回(**含已知 hang 雷区:客户端无 roots + 不带 board**) | brain-mcp-project-scoped 记忆 |
| C4 | 帮我直接建一张卡 | thin 无 team_commit → 拒绝且指去路 | ADR 0011 失明 |
| C5 | (TUI 抽查)Screenshot 确认 codex 交互态可用 | 截图留证 | 易用性 |

## Windows CC(haiku)补充旅程

按 onboarding 文档补一条 user-scope brain-mcp(thin)注册 → 跑 C1/C4 等价步(`claude -p --model haiku`)
→ 测完 `claude mcp remove brain-mcp` 还原。测的是「按文档接入远程 CC 的最短路径 + thin 体验」。
