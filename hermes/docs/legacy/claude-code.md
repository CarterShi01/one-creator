---
doc: runbook
title: "接 Claude Code(第一只手)"
status: external-package
summary: "接 Claude Code(第一只手)"
last_reconciled: "2026-07-03"
---

# 接 Claude Code(第一只手)

大脑把编码任务下派给 Claude Code:用内置 `terminal` 工具跑 `claude`,CC 在容器沙箱里改代码,结果回流 webui。
**不自研 CC 的 skill**——用 Hermes 自带的 bundled `claude-code` skill(`skills/autonomous-ai-agents/claude-code`,v2.2.0,上游维护)。

- **CC 装在两个镜像里**(agent + webui)——webui 跑进程内大脑,terminal 命令在 webui 容器执行(上游 #681)。
- **CC 走你的 Claude 订阅**(凭证拷进容器、存 `CLAUDE_CONFIG_DIR`=`hermes-home/claude-code`,agent/webui 共享)——不经 router。
- CC 只在 `/workspace`(= `oc-hands-workspace`,手的物料区)动手,**绝不碰大脑记忆(hermes-home)**。
- **CC 机制全靠 bundled skill**(`--allowedTools`/`--max-turns`/模式/`--resume`);`hermes-home/SOUL.md` 一条路由把编码任务导向它。
- ⚠️ **别用 `--dangerously-skip-permissions`**:经 Hermes terminal 会被静默打死(exit -1)。用 `--allowedTools "Read,Edit,Bash"`(详见 [hermes-claude-code-pitfalls.md](hermes-claude-code-pitfalls.md))。

## 一次性:让容器里的 CC 用上你的订阅(拷宿主凭证,**不要**在容器里 OAuth)

容器内 `claude` 的浏览器 OAuth 在无头 VPS 上走不通(回调够不到容器)+ 首跑卡 onboarding。最稳是把宿主已登录的凭证拷进容器:

```bash
sudo docker compose exec -u root hermes-webui mkdir -p /home/hermeswebui/.hermes/claude-code
sudo docker compose cp ~/.claude/.credentials.json hermes-webui:/home/hermeswebui/.hermes/claude-code/.credentials.json
sudo docker compose cp ~/.claude.json             hermes-webui:/home/hermeswebui/.hermes/claude-code/.claude.json
sudo docker compose exec -u root hermes-webui chown -R 1003:1003 /home/hermeswebui/.hermes/claude-code   # 1003 = 你的宿主 uid
sudo docker compose exec -u root hermes-webui chmod 600 /home/hermeswebui/.hermes/claude-code/.credentials.json

# 验证(-u 1003 非 root;用 --allowedTools):
sudo docker compose exec -u 1003 hermes-webui bash -c 'cd /workspace/<某项目> && claude -p "只回答:add() 是加还是减?别改文件" --allowedTools "Read" --output-format text'
```
凭证落在 `hermes-home/claude-code`(git 忽略),重启不丢、agent 共享;token 到期 CC 自动续。

## HITL:方案决策点 → 选项卡(原生 clarify,按需)

要的 HITL 不是"对每条命令弹 Approve/Deny",而是**有多个方案、取舍值得拍板时,把方案做成可点选项让你选**。
完全靠 Hermes 原生 `clarify` 工具(核心工具默认启用;webui 原生渲染选项卡 `showClarifyCard`,最多 4 项 +
"Other")——**不自研 skill、不改 SOUL、不打补丁**;`clarify` 工具描述本身就管这事。
大脑现在是 **Claude Sonnet**(换脑后已验证能主动调 memory/clarify);明确说"几种做法让我点选"或遇到真分叉时弹卡。
