---
doc: design
title: "多手平台投影 — L2 引擎抽象与 open-closed 物化(加一只手的代价)"
adrs: ["0007", "0011", "0013", "0016", "0024", "0029"]
last_reconciled: "2026-06-19"
---

# 多手平台投影 · L2 引擎抽象

> **本章评估:OC 的"一脑 N 手"里,加一个新 L2 平台(第二只手,如 Codex)是否 open-closed** ——
> 清晰、不损害已有手、增量小。结论:**brain-mcp 的平台抽象是对的(加一只手 = 0 改动);team 一半对 ——
> 声明层(引擎/能力/工具投影)参数化干净,但命令/hook 的"物化层"是 CC 硬编码、目录错层、hook 无跨平台抽象。**
> 这不是抽象错了,是第二只手的 **物化 adapter 还没写**;先做 §4 的三刀重构,加平台才到"填一个 adapter 文件"级别。
> 关联:三层纵切见 [`interaction-alignment.md`](interaction-alignment.md) §9;运行时协作见 §10;总览见 [`system-model.md`](system-model.md)。

## 1. 问题:加一只手要动多少、伤不伤别人?

OC = 一个脑(Hermes)+ N 只可换的手(CC 现行,Codex/其它将来)。手 = L2 执行平台。
判一个多平台抽象好不好,就三条:**① 加平台清晰(填已知扩展点)· ② 不损害已有手(各走各的)· ③ 增量小(不复制不重写)。**
本章逐缝拿这三条量。真相源 = 代码,带 `file:line`。

## 2. 逐缝判断(加平台是否 open-closed)

| 缝 | 抽象方式 | open-closed? | 证据 |
|---|---|---|---|
| **brain-mcp 意图工具(L2 核心)** | MCP server + **env-persona**,与客户端无关 | ✅✅ **0 文件** | `persona.py` 按 `OC_MCP_PERSONA`;Codex=MCP 客户端直连 :8930/:8932 |
| **引擎注册** | 声明式 `bridge/engines.yaml`(claude-code active / codex slot) | ✅ 加一条 entry | `engines.yaml:26,47` |
| **tools.yaml → MCP 端点投影** | `wants()` **参数化** cc/codex/brain | ✅ 已认 codex | `project.sh` 投影段 `if ex in ("cc","codex")` |
| **能力投影(skill/tool,1.5 公民)** | 读 `engines.yaml` 取平台 + `PLATFORM_TARGETS` 取原生位,codex 目标已写死,缺则 guard 降级 | ✅ 基本干净(软耦合) | `capability_projector.py:31-32,43,59`(`codex→.agents/skills+AGENTS.md`) |
| **命令 spec** | 单一源 + `surfaces:` 字段(一源 → N 手) | ✅ 想法对 | spec frontmatter `surfaces:` |
| **命令/hook 物化** | `project.sh cc --apply` 是 **CC 专属单体块**(写 `~/.claude/commands`+`settings.json`+hooks) | ❌ **不 open-closed** | 物化块只对 `cc` 跑;`codex` 走不到 |
| **hooks 机制** | `hooks.yaml` 绑 **CC hook 事件**(SessionStart/UserPromptSubmit/PreToolUse)+ `additionalContext` 注入 | ❌ **无跨平台抽象** | Codex 无 1:1 等价,需从零造 |
| **目录结构** | 命令 spec(多 surface)与 hook(CC 机制)都塞 `team/bridge/cc/` | ❌ **错层** | `bridge/cc/{commands,hooks}`,无 `bridge/commands/` 中立层 |
| **always-on 上下文** | CC 读 `CLAUDE.md`;Codex 读 `AGENTS.md` | ⚠️ 部分 | 能力投影器投了 rules→AGENTS.md,但根 `CLAUDE.md` 的 OC 总纲未镜像 |

**一句话:声明层(引擎/能力/工具/surfaces)参数化;物化层(命令/hook)CC 硬编码。**

## 3. 加 Codex 主要改哪些文件 —— 改动分布暴露抽象质量

- **brain-mcp:`0` 文件** ← L2 核心真平台无关(铁证)。
- `bridge/engines.yaml`:激活 codex(1 行,干净)。
- `bridge/cc/commands/*.md`:`surfaces: [cc, codex]`(单源加 target,干净)。
- `capability_projector.py`:codex 已在 `PLATFORM_TARGETS`(几乎不动,干净)。
- **`scripts/project.sh`**:新写 codex 命令/hook 物化块(commands→Codex 格式、hooks→Codex 等价、生成 AGENTS.md)← **暴露:物化器没按平台抽象,是 CC 单体**。
- **新增 `bridge/codex/hooks/`(或 hook 抽象)** ← **暴露:hook 层零跨平台抽象(最硬)**。
- 根 `AGENTS.md` 生成 ← **暴露:always-on 上下文未抽象**。

> 改动集中在 `project.sh` + 一个新 hook 目录 = "声明层参数化、物化层硬编码"的典型信号:**加平台不损害 CC(各走各的块),但"非常容易"还没到** —— 命令/hook 那半是复制改,不是填 adapter。

## 4. 让它真正 open-closed 的三刀重构(不大,先做不碰 Codex 实现)

1. **目录提层(spec 与平台物化分家)**:`bridge/cc/commands/` → `bridge/commands/`(平台中立 spec,靠 `surfaces:` 声明目标);
   平台机制相关的(hooks、materializer)留 `bridge/<platform>/`(`cc/`、`codex/`)。**多 surface 的东西不再挂在某个平台名目录下。**
2. **`project.sh` → 派发器 + 平台 adapter 接口**:定义 `materialize(platform)` 一套接口 ——
   `{commands, ambient-hooks, context-file, mcp-register}`;CC、Codex 各是一个 adapter 实现。
   现有 CC 单体块 = 第一个 adapter。加平台 = **加一个 adapter 文件,不碰别人**(真 open-closed)。
3. **抽象"ambient 注入点"**:把 hook 从"CC 事件名"抽象成平台中立的**意图点**(`session-start` / `periodic-nudge` /
   `post-turn` / `pre-tool`);每个 adapter 映射到自家机制(CC hooks / Codex 等价 / 退化成 `AGENTS.md` standing 指令)。
   `hooks.yaml` 变"ambient 意图声明",不再绑 CC 事件。
   - 顺手:`PLATFORM_TARGETS` 折进 `engines.yaml`,平台清单单一真相源(消软耦合)。

**重构后加第三只手的代价** = engines.yaml 一条 + 各 spec `surfaces:` 加 target + **一个 `bridge/<platform>/adapter`**;brain-mcp 仍 0 改动。

### 4.5 扩展到 N 个平台(~10 个 ruler 手)— 与 [`l2-platforms.md`](l2-platforms.md) 对齐的目标抽象

§4 三刀对 **2 只手**(CC+Codex)够;但"每平台一个 adapter 文件"在 **10 只手**时又是一堆代码。结合 `l2-platforms`
的平台模型(两轴 profile×project · 内容 1.5 公民 · 自动化悬崖 · MCP 总闸),把目标抽象再收四刀,使"加一路"≈ **填声明**:

1. **描述符脊柱 = profile×project 落点,不是扁平 capability flag**。`l2-platforms` §2 证明真正跨平台不变的只有两轴。
   `engines.yaml` 的平台 entry 以**两轴落点**为主干(subagent 配置位 = profile 落点;repo 级 vs 全局 = project 落点),
   内容/自动化支持是挂在上面的可变标志 —— 描述符稳定、可变项隔离。

2. **成本判据 = 平台原生能力,不是 ruler 表覆盖**。`l2-platforms` §6 铁律:**ruler 表是下界 ≠ 平台真实能力**
   (Cline 原生 MCP 但 ruler 表 MCP 列"—")。所以:平台原生支持某内容 → 能投;**ruler 在场则免写,缺则 OC 自投那一格**。
   `materialize()` 后端**可插拔**(ruler 投 30 编码手 · `gen-profiles` 投 Hermes · OC 自投 ruler 漏格),ruler 是一个后端非唯一脊柱。

3. **MCP = onboarding 硬门,不是一个可选层**。`l2-platforms` §6 两问:"当不当得了手"看 MCP(总闸,二元)·
   "复刻丝滑体验"看 hooks+命令(梯度)。落地:**最小可用平台 = MCP + 两轴落点 + rules 即成手;命令/hook 延后、绝不阻塞接入**。
   降级阶梯:`富命令/hook → standing-rules(AGENTS.md 散文)→ 纯 MCP 工具`,最差也能干活,无平台因缺自动化而"坏"。

4. **每平台 conformance 自测 = 实测 12 意图可达,不信 ruler 表**。加平台必带一个 `platform_selftest <platform>`:真去
   调 work_*/recall_* 验"能当手"(正因 §6:ruler 说支持 ≠ 真支持)+ 断言 brain-mcp 内**无 if-platform 分支**(漂即红)。

**收四刀后加第 N 路的代价** =
```
① engines.yaml 一条描述符(两轴落点 + 内容支持标志 + ruler_id|self)
② 一个 conformance 自测(实测 MCP 可达 = 能当手)
③ [可选·延后] 命令/hook adapter —— 不阻塞接入
brain-mcp 仍 0 改动。
```
adapter 代码降级为"ruler+两轴表达不了的真·异类"的逃生舱,不再是默认路径。

## 5. 结论 / 后续

- **骨对**:单源 spec + `surfaces:` + `engines.yaml` 注册 + 能力投影器参数化 + brain-mcp 全无关 → 加平台**不会损害 CC**。
- **肉欠工**:命令/hook 物化是 CC 单体、目录错层、hook 无跨平台抽象 → 现在加 Codex 是"能加、不伤别人、但要复制改 `project.sh` + 从零造 hook 等价"。
- **决定(2026-06-18,记录非执行)**:先认这版评估;§4 三刀重构**待排期**(可先做第 1、2 刀的目录提层 + adapter 接口,不碰 Codex 实现);真接 Codex 时照 §3 文件清单走。
- **不变量提醒**:任何"加平台"动作**绝不准在 brain-mcp 里加 if-platform 分支**(那会把 L2 核心从平台无关退化成平台耦合)——平台差异只准落在 team 的 adapter 层。这是本章要守的红线。

> 注:这是**现状设计评估**,不是历史档。物化层重构落地后回来更新本章 + `last_reconciled`。
