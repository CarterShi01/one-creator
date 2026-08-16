---
doc: runbook
title: "Codex onboarding runbook —— 把 Codex(创始人 Mac)接成 OC 的第二只手"
status: current
summary: "Codex onboarding runbook —— Mac(核心 tailnet)上的 Codex 接入 OC:brain-mcp 注册、work-mode 物化、领卡闭环;Windows 时代实证留附录"
last_reconciled: "2026-08-16"
---

# Codex onboarding runbook —— 把 Codex(创始人 Mac)接成 OC 的第二只手

> **2026-07-03 落点变更**:Codex 从 Windows VPS 改到**创始人 Mac**(核心 tailnet 成员,信任等同核心机)。
> 席位已建:**dev-codex**(targeted 修复/原型)+ **code-reviewer-codex**(第二意见交叉评审),派发链路已通
> (dispatcher→bridge 等待+飞书提醒,Mac 端领卡经 brain-mcp :8930)。
> 真相源：Team 的业务角色/资源、Agent Profile Release、Distribution target/编译链与 `distribution/cli/oc`。
> Windows 时代的 wire 实证(9 意图/work-loop)仍有效——协议层与机器无关,见附录 A。

## 0. 事实基线(实测 codex-cli 0.138.0;协议事实与 OS 无关)
- `CODEX_HOME = ~/.codex`(config.toml / AGENTS.md / skills/)。
- **MCP 原生 streamable-HTTP**:`codex mcp add <name> --url <URL>` → 写 `config.toml [mcp_servers.<name>]{url}`。brain-mcp 直连,无需 mcp-proxy。
- skills:`$CODEX_HOME/skills/<name>/SKILL.md`(= Anthropic SKILL.md 同款格式)。
- rules:`AGENTS.md`(全局 + 项目根,分层合并);无 hook → ambient 降级成 AGENTS.md standing 指令。
- brain-mcp 手面:worker/thin = `:8930`(失明 9 意图);座舱 `:8932` 不给手。
- 与 Windows 执行机的区别:**Mac = 创始人自己的核心机**——可 clone repo、可 push 分支/draft PR;Windows 那套「pull-only 只读」纪律不适用于 Mac。

---

## 1. 【CC 侧 · Ubuntu】—— 已完成(随 repo 走,不用贴给 Codex)
- roster 席位 `dev-codex` / `code-reviewer-codex`(hand: codex,engineering)+ SOUL(`team/core/roles/*-codex.md`)。
- handoff_roles 已含两席位并 live(hermes-agent 已重启);codex 卡 → bridge 等待 + 飞书提醒 → 等 Mac 领。
- Codex release 由 `distribution/package/build_release.py --target codex` 编译到
  `distribution/.gen/releases/codex.tar.gz`，brain-mcp `GET /bundle/codex` 只读发布。
- adapter 位于 Distribution 的 `resolve/plan/render/apply` 分层；Team 不再拥有 target 安装器。

## 1.5 【founder · tailnet 检查】—— Mac → 脑 :8930 可达性(一次性)
> Mac 已是核心 tailnet 成员;需确认 ACL 放行 Mac-peer → 脑 `:8930`(Windows 时代已给 Windows-peer 开过同款)。二选一:
> - **沿用 tailscale serve HTTPS 前置**(若 :9445 serve 仍在跑,tailnet 全员可达,Mac 直接用它,零改动):`tailscale serve status` 确认。
> - 或 ACL 显式 grant Mac-peer → `<脑 tailnet IP>:8930`(raw HTTP)。
> 快验(Mac 终端):`curl -m 5 -X POST http://$OC_TS_IP:8930/mcp -H 'Content-Type: application/json' -d '{}' -o /dev/null -w '%{http_code}\n'` → 4xx=通(协议错但 TCP 通),超时=ACL 未放行。

## 2. 【Codex 侧 · Mac】—— 整段贴给 Mac 上的 Codex/人
> 前置:Mac 已 `codex login`(自有 OpenAI 账号,绝不共享凭证)、在核心 tailnet、§1.5 可达性通过。
> `OC_TS_IP` = 脑的 tailnet IP(问创始人/看 tailscale 面板,不写死进文档)。

```bash
# (1) clone OC repo(Mac 首次;dev-codex 干活也要项目 repo,一并 clone 到 ~/oc/)
mkdir -p ~/oc && cd ~/oc
git clone git@github.com:CarterShi01/one-creator.git && cd one-creator

# (2) 编译并安装 Codex target release（repo fast-path）
export OC_HAND=codex
export OC_TS_IP=<脑tailnet IP>
export OC_BRAIN=http://$OC_TS_IP:8930
python3 distribution/package/build_release.py --target codex
distribution/cli/oc join

# (3) 上一步已按 release 注册 brain-mcp；这里只做显式核对，缺失时再补
codex mcp get brain-mcp >/dev/null 2>&1 || codex mcp add brain-mcp --url "$OC_BRAIN/mcp"

# (4) 验证:9 个意图工具 = 能当 OC 手(work_*/learn_deposit/recall_*,无 team_*/写原语)
codex mcp list && codex mcp get brain-mcp
codex exec --skip-git-repo-check --sandbox read-only "List the tool names from MCP server brain-mcp"

# (5) 可选:免网关直连 context7(官方远程,免凭证;组级 binding 已声明给工程席位)
codex mcp add context7 --url https://mcp.context7.com/mcp

# (6) 核验:custom prompts 能不能当真 slash 用(升级 OC command 物化的前置)
#     新版 codex 支持 ~/.codex/prompts/<name>.md → slash 菜单;hands.yaml 现按 0.138 实测标 degrade。
mkdir -p ~/.codex/prompts && printf -- '---\ndescription: OC probe\n---\nSay OC-PROMPT-OK.\n' > ~/.codex/prompts/oc-probe.md
codex   # 交互里敲 / 看菜单有没有 oc-probe;有→回报 CC,升级 emit.command degrade→native(真能敲 /team /work)
```

**领卡闭环(交互 TUI 里)**:`work_next(role='dev-codex', board=<slug>)` → `work_context` → 干活(targeted 修复/原型;评审卡用 role='code-reviewer-codex')→ `work_signal(sig='done', result=…, summary=…)`。首次调 brain-mcp 工具会弹一次审批,选 always allow 即可。
> `summary` 是**写给下游子卡的交接**(子卡读到的上游信息只有这一段 —— Hermes 刻意不传聊天上下文):写清改了什么、关键决策与理由、留下的约束/坑、下一步从哪接。省了它会回退拿 `result` 顶上;两个都省 → 下游只看到一条"未回传交接"占位符,并记一条告警事件。
⚠️ headless `codex exec` 会把 MCP 副作用调用自动判 cancelled,自动化需 `--dangerously-bypass-approvals-and-sandbox`;日常推荐交互 TUI。

## 3. 验证判据
- `codex mcp` 枚举出 **12 个工具**(work_*×5 + learn_deposit + recall_*×3 + team_surface/team_roster/team_resources)= MCP 总闸 + ADR 0011 手失明 + ADR 0041 团队只读咨询任何手可读(2026-07-03 实测 :8930;Windows 时代为 9,后加 team 读面)。
- **custom prompts 核验**(§2(6)):`/oc-probe` 出现在 slash 菜单 → 回报 CC 把 `hands.yaml` `emit.command` 从 `degrade` 升 `native`(四个 OC 命令 /team /work /learn /brain 变真 slash;不出现则维持 degrade=AGENTS.md 指针照做,功能等价)。
- 真 work-loop:throwaway board 上 create→`work_next`(**带 board,避 roots hang**)→`work_context`→`work_signal done`→bridge complete。
- 端到端真验:脑侧给 dev-codex 建一张 targeted 小卡 → 飞书提醒 → Mac 领卡跑完 → webui 卡 done → `hands.yaml` status 翻 active。

## 4. 回滚
`codex mcp remove brain-mcp`(+context7)+ 删 `~/.codex/AGENTS.md`。席位下线=roster 删两条+重跑 gen-handoff-roles+restart。完全可逆。

---

## 附录 A. Windows VPS 时代实证记录(2026-06-19,历史)
- ACL 放行 Windows-peer → 脑 `:8930` 后,`codex mcp add` + `codex exec` 实测枚举**恰好 9 个 thin-hand 意图**(手失明被真客户端在 wire 上证实)。
- 真 work-loop 在 `codex-smoke` 板端到端跑通(work_next 带 board 规避 roots hang → work_context → work_signal done → complete)。
- Windows 侧纪律(pull-only、对 repo 只读、经 git 契约 + a-win 桥)见 `docs/cc-codex-collab-standard.md`——**仍适用于 Windows 桥类跨机任务**,不适用于 Mac(创始人机)。
