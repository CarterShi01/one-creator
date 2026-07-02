---
doc: runbook
title: "Codex onboarding runbook —— 把 Codex(Windows VPS)接成 OC 的第二只手"
status: current
summary: "Codex onboarding runbook —— 把 Codex(Windows VPS)接成 OC 的第二只手"
last_reconciled: "2026-07-03"
---

# Codex onboarding runbook —— 把 Codex(Windows VPS)接成 OC 的第二只手

> 跨机任务,按 [`cc-codex-collab-standard`](cc-codex-collab-standard.md):**Ubuntu = 设计/repo 权威**(CC 出 adapter/spec/commit)·
> **Windows = 执行机**(Codex,只 `pull` 照做,对 repo 只读)· **介质 = git**。下面 CC 侧与 Codex 侧 prompt **物理分开**,各贴各机。
> 真相源:`team/bridge/codex/apply.sh`(materializer)· `team/bridge/hands.yaml` codex 描述符 · `docs/design/platform-projection.md`。

## 0. 事实基线(实测 codex-cli 0.138.0,Windows VPS)
- `CODEX_HOME = C:\Users\<user>\.codex`(config.toml / AGENTS.md / skills/)。
- **MCP 原生 streamable-HTTP**:`codex mcp add <name> --url <URL> [--bearer-token-env-var X]` → 写 `config.toml [mcp_servers.<name>]{url,...}`。**brain-mcp 直连,无需 mcp-proxy。**
- skills:`CODEX_HOME/skills/<name>/SKILL.md`(name/description + metadata frontmatter,= Anthropic SKILL.md 同款)。
- rules:`AGENTS.md`(全局 `$CODEX_HOME/AGENTS.md` + 项目根 AGENTS.md,分层合并)。无 hook 机制 → ambient 降级成 AGENTS.md standing 指令。
- 无 per-subagent .md 机制 → 角色汇进单一 AGENTS.md;无确认的自定义 `/command` → 命令降级成 standing 指令。
- brain-mcp 手面:worker/thin = `:8930`(失明 9 意图);座舱 = `:8932`。Codex 作打工手 → **:8930**。Ubuntu tailnet IP = `100.80.85.62`。

---

## 1. 【CC 侧 · Ubuntu】—— 已完成(设计 + 物化器,随 repo 走)
> 这段不用贴给 Codex;是 Ubuntu/CC 的活,已 commit。
- `team/bridge/hands.yaml` codex 描述符(真实事实:skills_dir=CODEX_HOME/skills、mcp=native http、AGENTS.md)。
- `team/bridge/codex/apply.sh`:生成 `$CODEX_HOME/AGENTS.md`(work-mode + 角色 + ambient 降级)+ 打印 `codex mcp add` 注册命令。
- `team/bridge/project.sh codex`(generate 模式):打印 tools.yaml 里 codex-targeted MCP 的 `codex mcp add` 命令。
- conformance:`python3 brain-mcp/selftest_platform.py codex` 绿(描述符脊柱齐 + adapter 语法通过)。

---

## 1.5 【founder · Ubuntu tailnet 管理】—— ✅ 已解决并 live 验证(2026-06-19)
> **状态**:ACL 已放行 Windows peer → `100.80.85.62:8930`;Codex `codex mcp add brain-mcp --url http://100.80.85.62:8930/mcp` 成功,
> `codex exec` 实测枚举出**恰好 9 个 thin-hand 意图**(work_*/learn_deposit/recall_*,无 team_*/写原语)= MCP 总闸通过 + ADR 0011 手失明在 wire 上由 Codex 客户端证实。
> **Codex 已是 OC 的第二只手(live)。** 以下为历史记录(放行方式备查)。
>
> **实测过的阻塞(已解)**:brain-mcp 绑 `100.80.85.62:8930`(tailnet IP),曾**未经 `tailscale serve` 前置、tailnet ACL 也未放行 Windows peer → :8930**。
> Windows ping 通 `100.80.85.62`(tailnet 活),但 TCP `:8930` 被拒 → Codex 连不上。**这步只有 founder 能做**(Tailscale admin / 以 session-owner 身份跑 tailscale CLI;a-win shell 跑 tailscale 报 401 = 被另一 Windows 用户占用),且属 [core/exposed 安全分区](../) 决策。
> 安全前提:此 Windows = 新加坡 **CORE** 私 tailnet 成员(非北京 EXPOSED 测试机)→ 在核心私网内暴露 brain-mcp 合规。
>
> **推荐(沿用 webui/notebook 的 `tailscale serve` 范式,tailnet-only HTTPS):**
> ```bash
> # 在 Ubuntu(以 tailscale session-owner 身份),给 brain-mcp worker 面开一个 tailnet-only HTTPS 前置:
> tailscale serve --bg --https 9445 http://100.80.85.62:8930
> tailscale serve status          # 应见 :9445 → brain-mcp
> ```
> 之后 Codex 注册用 `https://vm-0-13-ubuntu.tailc5ed2d.ts.net:9445/mcp`(替下面 §2 的 http://100.80.85.62:8930/mcp)。
> 备选:Tailscale admin ACL 显式 grant Windows-peer → `100.80.85.62:8930`(raw HTTP,不如 serve 一致)。

## 2. 【Codex 侧 · Windows】—— 整段贴给 Windows 上操作的 agent/人
> 前置:Windows 已 `codex login`(✓)、在 tailnet 上;**且 §1.5 已放行**(否则 :8930 连不上)。对 repo **只读**(只 pull,不 commit/push)。
> 端点二选一:§1.5 开了 serve → 用 `https://vm-0-13-ubuntu.tailc5ed2d.ts.net:9445/mcp`;ACL 放行 raw → `http://100.80.85.62:8930/mcp`。

```powershell
# (1) 拉最新 OC 设计(只读)
cd <one-creator repo on Windows>
git pull

# (2) 物化 work-mode:生成 AGENTS.md + 打印 MCP 注册命令(git-bash 跑 adapter)
#     OC_TS_IP=brain 的 tailnet IP;OC_BRAIN_PORT=8930(worker 手面)
OC_TS_IP=100.80.85.62 OC_BRAIN_PORT=8930 bash team/bridge/project.sh codex --apply

# (3) 注册 brain-mcp 手面(把上一步打印的命令跑掉;或直接):
codex mcp add brain-mcp --url http://100.80.85.62:8930/mcp

# (4) 验证:brain-mcp 已连 + 列出 9 个意图工具(= 能当 OC 手)
codex mcp list
codex mcp get brain-mcp

# (5) 试领一张卡(worker 闭环):在 codex 交互/exec 里调 work_next → work_context → 干 → work_signal
```

回写给 CC(Ubuntu)：贴 `codex mcp list` / `codex mcp get brain-mcp` 输出,确认 brain-mcp 连通 + 工具数 = 9。

---

## 3. 验证判据(MCP 总闸 = 能不能当手)—— ✅ 已通过(2026-06-19)
- `codex mcp get brain-mcp` 只看静态 config;要看 live 工具表用 `codex exec --skip-git-repo-check --sandbox read-only "List the tool names from MCP server brain-mcp"`。
- **实测枚举出恰好 9 个意图**:work_next/work_context/work_signal/work_alive/work_report + learn_deposit + recall_memory/recall_notebook/recall_board(thin 面;整板/规划/写原语够不到 = ADR 0011 手失明)。
- 列得出 = 12 意图控制面成功注入 Codex = **Codex 已是 OC 的手**。命令/hook(丝滑体验)是后续机会性 UX,不阻塞。

## 3.5 真 work-loop 闭环 —— ✅ 已跑通(2026-06-19)
在 throwaway board `codex-smoke` 上 create→claim(run 1) 一张卡,Codex(Windows,gpt-5.5)端到端走完:
1. `work_next(board='codex-smoke')` → 领到卡 + run_id(**带 board → P.resolve 跳过 roots,无 hang**,确认规避有效);
2. `work_context(task_id, board=…)` → 读到完整原生 worker 上下文;
3. `work_signal(task_id, run_id=1, sig='done', result=…)` → `{ok:true, sig:done}`。
随后 bridge(测试里手动)`complete(expected_run_id=1)` → 卡 done。**hand 侧工作环在 wire 上证实可用。**

⚠️ **`codex exec` 非交互审批细节**:`codex exec` 里 MCP 工具调用会被自动判「user cancelled」(无人批准副作用调用);`approval: never` 和 `default_tools_approval_mode="auto"` 都不放行。
- **自动化(headless exec)**:需 `--dangerously-bypass-approvals-and-sandbox`(冒烟测试用过)或预置信任。
- **真·交互手(人在 Codex TUI / 创始人驱动)**:首次调 brain-mcp 工具弹一次审批,批准(或「always allow brain-mcp」)即可——**不是阻塞**,是正常一次性授信。

## 4. 回滚
- `codex mcp remove brain-mcp` + 删 `$CODEX_HOME/AGENTS.md`(若只为试)。完全可逆。
