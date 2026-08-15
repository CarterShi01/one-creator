---
name: claude-code-sanitize
description: 当 security 角色要给一台机器、一个工作区或 OC 手环境做 Claude Code 旧账号消毒/凭证卫生审计时,用本 skill 按“先盘点、再隔离、后验证”的流程处理 ~/.claude、.claude.json、浏览器/root 自动化缓存、workspace 内 claude-code 状态目录,区分 OAuth 登录态与 API key 配置,为新的官方 Claude Code 登录准备干净环境。security 拥有。本 skill 只做本地卫生和官方登录准备,不指导第三方 session token 注入、卖家插件或绕过平台账号边界。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [security, credential-hygiene, claude-code, local-state, account-boundary]
---

# claude-code-sanitize

security 角色处理 Claude Code 账号边界污染的本地卫生手艺。目标是把旧账号/旧设备态/旧浏览器态从当前机器和目标 workspace 中隔离出来,同时不误伤项目源码、API key 路由配置和 Claude Code 程序本体。

## 何时用
- 用户经历 Claude / Claude Code 账号封禁后,要在同一台机器重新登录官方 Claude Code。
- 用户要切换 Claude Code 账号,担心旧 OAuth、Device ID、浏览器 Cookie 或 root-run browser profile 连带污染。
- `~/workspace/one-creator` 或其他 workspace 下出现 `claude-code` 状态目录、`.credentials.json`、旧 `CLAUDE_CONFIG_DIR` 物化目录。
- 需要解释“消毒移动了什么、会影响哪些 OC workmode 功能”。

## 红线
- **只隔离不删除**:默认 `mv` 到 `~/claude-code-quarantine-<timestamp>/`,不 `rm -rf`。不可逆删除必须让创始人点名确认具体路径。
- **不打印秘密**:不要 cat `.credentials.json`、Cookie、token、API key。查命中用 `rg -l`/路径级输出,报告只写路径和类型。
- **不帮 session 注入**:不指导安装卖家插件、导入 `sk-ant-sid*`、复用第三方 OAuth/session token 或绕过账号边界。可做风险说明和官方登录准备。
- **区分登录态和 API key**:`sk-ant-oat*`/`.credentials.json` 属 Claude Code 登录态;`sk-ant-api*` 在明确的 router/proxy 配置里可能是用户购买的 API key,不要当残留账号态擅自移动。
- **root 面要授权**:读/移 `/root` 浏览器缓存、停进程、改 shell 启动文件、动凭证文件都属于高风险动作,先说明影响并拿 YES。

## 标准流程
1. **定 scope**:确认 home、目标 workspace、是否查 root-run 浏览器、是否保留 Claude Code 安装。定隔离根目录:  
   `q="$HOME/claude-code-quarantine-$(date +%Y%m%d-%H%M%S)"`。
2. **盘点用户级 Claude 状态**:查 `~/.claude`、`~/.claude.json`、`~/.cache/claude-cli-nodejs`、shell 启动文件中的 `CLAUDE_CONFIG_DIR` / `CLAUDE_CODE_OAUTH_TOKEN` / `ANTHROPIC_API_KEY`。
3. **隔离用户级登录态**:移动 `~/.claude`、`~/.claude.json`、Claude CLI cache。保留 `claude` binary/package,除非用户要求重装。
4. **浏览器面审计**:查 Chrome/Chromium/Edge/Brave/Firefox/Playwright/OpenClaw profile。root-owned profile 只在授权后移动旧 profile;若服务自动重启生成空 profile,不要反复 kill,只验证新 profile 无旧 Claude token/cookie。
5. **workspace 面审计**:在目标 repo 内搜索 Claude Code 状态目录和凭证路径。对 `one-creator`,重点是 Storage `provider.hermes.home/claude-code` 与 `provider.hermes.home/profiles/*/claude-code`。
6. **隔离 workspace Claude Code 状态**:把旧 `claude-code` 状态目录移入 quarantine。保留源码、git、角色 profile 本身、skills、数据库、`config.yaml`、明确 router/API-key 配置。
7. **验证**:确认目标位置没有活跃 `.credentials.json`、旧 `CLAUDE_CONFIG_DIR`、`CLAUDE_CODE_OAUTH_TOKEN`;`claude --version` 仍可用。如果当前 agent 运行中自动生成空 `~/.claude`,检查它是不是 skeleton,不要当旧账号残留。
8. **报告影响**:列出移动路径、隔离路径、可能受影响的旧 per-role `CLAUDE_CONFIG_DIR` workmode/plugin 物化功能,以及没有受影响的源码/API key/Claude Code 安装。

## one-creator 解释口径
`provider.hermes.home/profiles/<role>/claude-code` 是 per-role Claude Code config 物化目录,原意是隔离每个 role 的 settings/plugins/MCP/history,不是多套 Claude 账号。若其中出现 `.credentials.json` 或凭证软链,按账号绑定状态处理并隔离。

在 plugin/resource 已声明式化后,这些目录应视作可再生成 cache。需要恢复旧 workmode 时,应从 `team/core/catalog.yaml`/roster 重新 materialize,且不得把真实凭证复制进 per-role 目录。

## 常用只读检查
```bash
ls -la "$HOME/.claude" "$HOME/.claude.json" "$HOME/.cache/claude-cli-nodejs" 2>/dev/null
rg -l --hidden --no-ignore 'sk-ant-|CLAUDE_CODE_OAUTH_TOKEN|ANTHROPIC_API_KEY|accessToken|refreshToken' "$HOME" 2>/dev/null
claude --version
```

报告命中时只写路径和判断,不要贴 secret 内容。
