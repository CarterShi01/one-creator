# team/harness/cc — OC 对 Claude Code 这个 harness 的「工作模式」声明层

> **一句话**:CC 端要长成 OC 想要的样子(per-卡收窄的 subagent + `/work` 一键拉卡 + 自动回写 + 接 brain-mcp 手面),
> 这些**不在 CC 本地手写**——按 one-creator 定位(ADR 0005/0007:声明全在大脑 OC),**声明在这里**,projector **一条命令**物化进 CC。
>
> 决策见 **ADR 0013**(subagent=per-卡收窄单元 + 操作路径 + 计费边界)、**ADR 0007**(声明→发现→物化三层)、**ADR 0012**(owns/does_not)。

## 为什么是新建目录、为什么叫 harness
- **harness** = agent 的运行时/CLI(Claude Code、Codex 都是 harness)。本目录 = OC 对**某个 harness 的工作模式适配**,与已有概念正交:
  - `roster.yaml` = 角色 + 能力(owns/does_not/skills) · `engines.yaml` = 模型引擎 · `toolhands.yaml` = 工具端点 · `profiles/` = 角色身份。
  - 这些都不是"CC 该怎么操作"。**"CC 的工作模式(命令/hook/subagent 装配)"是新关注点 → 新目录 `team/harness/<executor>/`**(`cc` 现在,`codex` 将来)。
- 这是 ADR 0007 **③物化层**的 CC 目标声明源(物理 `.claude/` 永不手写,从这里 + roster 派生)。

## 目录内容(声明,不是运行实例)
```
team/harness/cc/
├── README.md                 # 本文 = 设计
├── commands/
│   └── work.md               # /work slash 命令(my_work→按 assignee spawn @<role>→并行→回写)
├── hooks/
│   ├── session-start.sh      # SessionStart:开 CC 自动 surface 我的队列 + 待审硬门(pull)
│   └── report-back.sh        # PostToolUse(Task)/Stop:subagent 完成 → 写状态回 board(经 brain-mcp 手面)
└── settings.fragment.json    # 要并进 ~/.claude/settings.json 的 hooks + brain-mcp(手面)mcp 注册
```
> ⚠️ **subagent 角色文件不在此手写**——从 `roster.yaml` 的 `owns/does_not`(→ `tools:` 白名单,ADR 0012/0013)
> + `skills`(→ `skills:`)+ `mcp`/toolhands(→ `mcpServers:`)**派生**。projector 生成 `~/.claude/agents/<role>.md`。

## 一条命令安装(扩展现有 projector)
```bash
team/scripts/project.sh cc --apply
```
它做四件,把 OC work-mode 物化进 **用户级 `~/.claude/`**(装一次,所有 project 的 CC 都有):
1. **subagents**:遍历 roster → 生成 `~/.claude/agents/<role>.md`(`tools` 从 owns/does_not 最小授权;只读角色锁 Read/Grep/Glob,写角色给最小写集;`skills`/`mcpServers` 从 roster/toolhands)。
2. **commands**:`commands/work.md` → `~/.claude/commands/work.md`(于是有 `/work`)。
3. **hooks**:`hooks/*.sh` → `~/.claude/hooks/`,并把 `settings.fragment.json` 的 hooks 段**合并**进 `~/.claude/settings.json`。
4. **brain-mcp 手面**:注册 `claude mcp add --scope user brain-mcp …`(默认 hand persona,ADR 0011 失明)。

→ 之后任意 `cd <project> && claude`:自动带 `/work`、角色 subagent、surface/回写 hook、连 brain-mcp 手面。

## 计费安全(ADR 0013)
本工作模式**全程交互式 ②(flat Max)+ shell hook(非 Claude)+ Hermes ①**,**不含任何 `claude -p`/Agent-SDK/headless** →
**不掉 6-15 的 API 计量池**。审批走 **Hermes chat(① LKEAP,pull)**,不强制飞书。详见 ADR 0013「计费安全边界」「审批面」。

## 现状 / 待落地
- ✅ 本目录 = 声明 + 命令/hook 模板 + `tool-policy.yaml`(role→CC tools 最小授权)。
- ✅ **`project.sh cc --apply` 已实现**:生成 `agents/<role>.md`(tools 从 tool-policy 最小授权、skills/mcp 从 roster;
  只读角色锁 Read/Grep/Glob、写角色最小写集、hand=none 跳过)+ 装 `/work` + hooks + 合并 settings(幂等)+ 打印
  brain-mcp 手面注册命令。验证:`python3 brain-mcp/selftest_projector.py`(14/14)。subagent **不带看板工具**(board I/O 归 driver,失明最大化)。
- ⬇ **装好后你还需手动跑一次**输出里的 `claude mcp add --scope user brain-mcp …`(注册手面),并设 `OC_TS_IP`。
- Codex 对等 = 未来 `team/harness/codex/`(其隔离/工具收窄机制另核,ADR 0013)。
