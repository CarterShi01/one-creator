# Codex onboarding runbook —— 把 Codex(Windows VPS)接成 OC 的第二只手

> 跨机任务,按 [`cc-codex-collab-standard`](cc-codex-collab-standard.md):**Ubuntu = 设计/repo 权威**(CC 出 adapter/spec/commit)·
> **Windows = 执行机**(Codex,只 `pull` 照做,对 repo 只读)· **介质 = git**。下面 CC 侧与 Codex 侧 prompt **物理分开**,各贴各机。
> 真相源:`team/bridge/codex/apply.sh`(materializer)· `team/bridge/engines.yaml` codex 描述符 · `docs/design/platform-projection.md`。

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
- `team/bridge/engines.yaml` codex 描述符(真实事实:skills_dir=CODEX_HOME/skills、mcp=native http、AGENTS.md)。
- `team/bridge/codex/apply.sh`:生成 `$CODEX_HOME/AGENTS.md`(work-mode + 角色 + ambient 降级)+ 打印 `codex mcp add` 注册命令。
- `team/bridge/project.sh codex`(generate 模式):打印 tools.yaml 里 codex-targeted MCP 的 `codex mcp add` 命令。
- conformance:`python3 brain-mcp/selftest_platform.py codex` 绿(描述符脊柱齐 + adapter 语法通过)。

---

## 2. 【Codex 侧 · Windows】—— 整段贴给 Windows 上操作的 agent/人
> 前置:Windows 已 `codex login`(✓)、在 tailnet 上、能 ping 通 `100.80.85.62`。对 repo **只读**(只 pull,不 commit/push)。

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

## 3. 验证判据(MCP 总闸 = 能不能当手)
- `codex mcp get brain-mcp` 列出 work_next/work_context/work_signal/work_alive/work_report + learn_deposit + recall_memory/recall_notebook/recall_board = **9 个意图**(thin 面;整板/规划/写原语够不到 = ADR 0011 手失明)。
- 列得出 = 12 意图控制面成功注入 Codex = **Codex 已是 OC 的手**。命令/hook(丝滑体验)是后续机会性 UX,不阻塞。

## 4. 回滚
- `codex mcp remove brain-mcp` + 删 `$CODEX_HOME/AGENTS.md`(若只为试)。完全可逆。
