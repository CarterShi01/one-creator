---
doc: design
title: "多手平台投影 — L2 引擎抽象与 open-closed 物化(加一只手的代价)"
status: current
adrs: ["0007", "0011", "0013", "0016", "0024", "0029", "0034", "0036"]
last_reconciled: "2026-08-08"
---

> 📌 **命名换算(ADR 0099,2026-08-08)**:本章旧称的统一资源注册表 `resources.yaml` 已从 team 搬出、升级为**全局能力目录** `team/core/catalog.yaml`(122 条);schema 同步为 `team/core/catalog.schema.json`。语义一字未改 —— Team 从此只留 role/profile/binding。

# 多手平台投影 · L2 引擎抽象

> **ADR 0036 部分落地:投影器成形为 `project(manifest, engine)` 单入口(projector: ruler 已接 claude-code/codex equip 线;`team/core/hands.yaml` 整体仍标 DRAFT/未启用,单引擎期实际走 choose-engine)。** 把"选谁(substrate selector)"与"怎么落地(projector)"切开:两条线(profile/scope)产同一个 **Manifest IR**(`team/materialize/model/manifest.py`),`team/materialize/compile/projector.py` 按 `hands.yaml projection.projector` 分流——**ruler 前置**(equip/scope 线:emit 真 `.ruler/` = AGENTS.md 规则 + `ruler.toml [mcp_servers]` + 本地 `skills/<n>/SKILL.md`,`ruler apply --agents <id> --skills` 投到平台原生位)、**self 兜底**(profile/worker 线 = gen-profiles/cc-apply,缺 ruler→guard 降级)。CC 的 `projector` 已 self→ruler(equip 线);worker 失明面仍 self(cc-apply 出收窄 subagent)。conformance 已实测:scope manifest 经 ruler 投到 dest → CLAUDE.md+.mcp.json+.claude/skills 到达。决策史 ADR 0036;IR/底座对称见 [`team-meta-model.md`](team-meta-model.md) §8。

> **ADR 0034 + 0112 现状**:team/ 是平台中立顶点，Hermes 是 `hands.yaml`
> 里与 Claude Code/Codex 平级的 adapter(`hermes` 引擎，投影器=gen-profiles)；
> 它额外具有 Resident Agent Provider 生命周期，但不是 Brain 或业务单写者。
> 能力面用 A2A-native 描述符单源 → 渲染 Hermes string + A2A Agent Card(导出=恒等)。
> 加一只手仍 = 加一条 engine 描述符；骨架见 [`team-meta-model.md`](team-meta-model.md) §4-5。

> **本章评估:OC 的"一脑 N 手"里,加一个新 L2 平台(第二只手,如 Codex)是否 open-closed** ——
> 清晰、不损害已有手、增量小。结论:**brain-mcp 的平台抽象本就 0 改动;§4 三刀重构(目录提层 + dispatch.sh
> 派发器/adapter + ambient 意图抽象)已落地(Phase 1–3,2026-06-19)——加一路 L2 现在 = 写一个 `team/materialize/compile/<platform>/apply.sh`,
> 不碰派发器、不碰别的平台。** 余下(§4.5 描述符化 + conformance 自测 + 真 Codex adapter)待续。
> 关联:三层纵切见 [`interaction-alignment.md`](interaction-alignment.md) §9;运行时协作见 §10;总览见 [`system-model.md`](system-model.md);
> 落地执行方案见 [`../bridge-platform-refactor-plan.md`](../bridge-platform-refactor-plan.md)。

## 1. 问题:加一只手要动多少、伤不伤别人?

OC = Brain 控制中心 + N 只可换的 Hand(Hermes/Claude Code/Codex/其他)。
Hand = 执行平台；Hermes 的常驻 Provider 身份是横切生命周期，不改变平级性。
判一个多平台抽象好不好,就三条:**① 加平台清晰(填已知扩展点)· ② 不损害已有手(各走各的)· ③ 增量小(不复制不重写)。**
本章逐缝拿这三条量。真相源 = 代码,带 `file:line`。

## 2. 逐缝判断(加平台是否 open-closed)

| 缝 | 抽象方式 | open-closed? | 证据 |
|---|---|---|---|
| **brain-mcp 意图工具(L2 核心)** | MCP server + **env-persona**,与客户端无关 | ✅✅ **0 文件** | `persona.py` 按 `OC_MCP_PERSONA`;Codex=MCP 客户端直连 :8930/:8932 |
| **引擎注册** | 声明式 `team/core/hands.yaml`(实况:hermes+claude-code active / codex 为 slot;文件头自述 DRAFT/未启用,单引擎期实际走 choose-engine) | ✅ 加一条 entry | `team/core/hands.yaml` |
| **team/core/catalog.yaml → MCP 端点投影** | `wants()` **参数化** cc/codex/brain | ✅ 已认 codex | `team/materialize/compile/dispatch.sh` generate 段 `wants()` |
| **能力投影(skill/tool,1.5 公民)** | 读 `hands.yaml.projection.content` 取原生位(Phase 0 消第二张表),缺则 guard 降级 | ✅✅ 单一真相源 | `team/materialize/compile/projector.py:58` `platform_targets()` · `hands.yaml` projection 块 |
| **命令 spec** | 单一源 + `surfaces:` 字段(一源 → N 手) | ✅ 想法对 | spec frontmatter `surfaces:` |
| **命令/hook 物化** | `dispatch.sh` = 派发器 → `team/materialize/compile/<platform>/apply.sh`(per-platform adapter);CC 单体已抽成 `team/materialize/compile/cc/apply.sh` | ✅✅ **open-closed(Phase 2)** | `team/materialize/compile/dispatch.sh` 派发;`codex --apply`→清晰报"缺 adapter" |
| **hooks 机制** | **平台中立意图点**(session-start/periodic-nudge/post-turn/pre-tool)声明在 `team/core/catalog.yaml`(kind:hook 条目;原 hooks.yaml 已退役);intent→机制映射在 adapter | ✅ **跨平台抽象(Phase 3)** | `team/core/catalog.yaml` kind:hook 条目 `intent:`;CC adapter `INTENT_TO_CC_EVENT` |
| **目录结构** | 命令 spec 提层 `team/core/commands/`(中立);平台机制(hooks/adapter)留 `team/materialize/compile/<platform>/` | ✅ **已分层(Phase 1)** | `team/core/commands/` · `team/materialize/compile/cc/{apply.sh,hooks/}` |
| **always-on 上下文** | CC 读 `CLAUDE.md`;Codex 读 `AGENTS.md` | ⚠️ 部分 | 能力投影器投了 rules→AGENTS.md,但根 `CLAUDE.md` 的 OC 总纲未镜像 |

**一句话:声明层(引擎/能力/工具/surfaces)参数化;物化层经 Phase 1–3 重构成派发器 + per-platform adapter + 中立 ambient 意图——加一路 = 一个 adapter 文件。**

## 3. 加 Codex 主要改哪些文件 —— 重构后的代价(Phase 1–3 落地)

- **brain-mcp:`0` 文件** ← L2 核心真平台无关(铁证)。
- `team/core/hands.yaml`:激活 codex + 填 `projection` 描述符(landing/content/ambient/projector;Phase 0 已起头)。
- `team/core/commands/*.md`:`surfaces: [cc, codex]`(单源加 target,干净;Phase 1 已提到中立层)。
- `projector.py`:codex 原生位已在 `hands.yaml.projection.content`(几乎不动)。
- **新写 `team/materialize/compile/codex/apply.sh`**(materialize_codex):生成 AGENTS.md + MCP 注册 + ambient 意图按 Codex 机制实现或降级成 standing 指令 ← **现在是"填一个 adapter 文件",不碰派发器/不碰 CC**。
- hook intent 声明(`team/core/catalog.yaml` kind:hook 条目):无需改(意图点平台中立);codex adapter 自己映射 intent→机制(或降级)。

> 改动 = hands.yaml 一条 + 各 spec `surfaces:` 加 target + **一个 `team/materialize/compile/codex/apply.sh`**;brain-mcp 仍 0 改动。
> 物化层不再是"复制改 CC 单体",而是"加一个平台 adapter"——`dispatch.sh codex --apply` 在 adapter 缺位时已会清晰报错指路。

## 4. 让它真正 open-closed 的三刀重构 ✅ 已落地(Phase 1–3,2026-06-19)

1. ✅ **目录提层(spec 与平台物化分家)**:`bridge/cc/commands/` → 平台中立 spec 层(现 `team/core/commands/`,靠 `surfaces:` 声明目标);
   平台机制相关的(hooks、materializer)留 `team/materialize/compile/<platform>/`(`cc/`)。**多 surface 的东西不再挂在某个平台名目录下。**
2. ✅ **派发器 + 平台 adapter**:`team/materialize/compile/dispatch.sh` 是薄派发器,`--apply` → `team/materialize/compile/<platform>/apply.sh`;
   CC 单体已抽成 `team/materialize/compile/cc/apply.sh`(materialize_cc)。加平台 = **加一个 adapter 文件,不碰别人**(真 open-closed)。
   ~~旧路径 `team/materialize/compile/dispatch.sh`(原 `team/scripts/project.sh`,改名免撞"项目") = 指向新位置的 softlink(过渡;一版后删)。~~ **已删(ADR 0034 减法)**:所有活引用已统一到派发器(现 `team/materialize/compile/dispatch.sh`)。
3. ✅ **抽象"ambient 注入点"**:hook 从"CC 事件名"抽象成平台中立**意图点**(`session-start` / `periodic-nudge` /
   `post-turn` / `pre-tool`),声明在 `team/core/catalog.yaml`(kind:hook 条目;原 hooks.yaml 已退役);intent→机制映射在 adapter(CC `INTENT_TO_CC_EVENT`;
   不支持 ambient 的平台降级成 `AGENTS.md` standing 指令)。
   - ✅ 顺手(Phase 0):`PLATFORM_TARGETS` 折进 `hands.yaml.projection.content`,平台清单单一真相源(消软耦合)。

> 行为保持验证:三刀全程 `brain-mcp/tests/selftest_projector.py` 全绿 + 旧/新物化 `~/.claude` 归一化逐字节一致。
> **余下(§4.5)**:hands.yaml 描述符脊柱化 + 每平台 conformance 自测 + 真 Codex adapter 实现。

### 4.5 扩展到 N 个平台(~10 个 ruler 手)— 与 [`l2-platforms.md`](l2-platforms.md) 对齐的目标抽象

> **状态(2026-06-19):四刀已落地 ①②③④。** ① 描述符脊柱 = `hands.yaml` 的 `projection`(landing 两轴 +
> content + ambient + projector + adapter),`selftest_platform` 强制每引擎填齐(漂即红);② 后端可插拔 =
> `projection.projector: ruler|self`,`projector.apply()` 按引擎分流(self 经 adapter / ruler 经外部工具,缺则 guard 降级);
> ③ MCP onboarding 硬门 + ④ conformance 自测 = `selftest_platform`(红线 + MCP 总闸 + 可投影 + 物化路径)。
> **余下:真 Codex 接入**(登录态 / `.agents/skills` 格式 / 原生 MCP 配置核实——骨架已就位,属外部依赖)。

§4 三刀对 **2 只手**(CC+Codex)够;但"每平台一个 adapter 文件"在 **10 只手**时又是一堆代码。结合 `l2-platforms`
的平台模型(两轴 profile×project · 内容 1.5 公民 · 自动化悬崖 · MCP 总闸),把目标抽象再收四刀,使"加一路"≈ **填声明**:

1. **描述符脊柱 = profile×project 落点,不是扁平 capability flag**。`l2-platforms` §2 证明真正跨平台不变的只有两轴。
   `hands.yaml` 的平台 entry 以**两轴落点**为主干(subagent 配置位 = profile 落点;repo 级 vs 全局 = project 落点),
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
① hands.yaml 一条描述符(两轴落点 + 内容支持标志 + ruler_id|self)
② 一个 conformance 自测(实测 MCP 可达 = 能当手)
③ [可选·延后] 命令/hook adapter —— 不阻塞接入
brain-mcp 仍 0 改动。
```
adapter 代码降级为"ruler+两轴表达不了的真·异类"的逃生舱,不再是默认路径。

## 5. 结论 / 后续

- **骨对**:单源 spec + `surfaces:` + `hands.yaml` 注册 + 能力投影器参数化 + brain-mcp 全无关 → 加平台**不会损害 CC**。
- **肉已补(Phase 1–5,2026-06-19)**:命令 spec 提层中立(现 `team/core/commands/`)、`dispatch.sh` 成派发器、CC 单体抽成 `team/materialize/compile/cc/apply.sh` adapter、hook 抽象成平台中立意图点(声明现于 `team/core/catalog.yaml` kind:hook 条目,原 hooks.yaml 已退役)、每平台 conformance 自测(`selftest_platform`)、Codex adapter 骨架(`team/materialize/compile/codex/apply.sh`:AGENTS.md + ambient 降级成 standing 指令 + MCP 注册)→ **加一路 L2 已验证 = 写一个 adapter 文件**(brain-mcp/派发器/别的平台 0 改动)。
- **§4.5 四刀已落地(2026-06-19)**:描述符脊柱(`selftest_platform` 强制填齐)+ 后端可插拔(`projector: ruler|self`,`projector` 按引擎分流)+ MCP 硬门 + conformance 自测。
- **余下(外部依赖,非抽象问题)**:真 Codex 接入 = 登录态(OpenAI 账号,跨机在 Windows VPS)+ `.agents/skills` 格式投影 + Codex 原生 MCP 配置核实。adapter 骨架 + 描述符已就位,接入是"填实现",不再是"改抽象"。
- **不变量提醒**:任何"加平台"动作**绝不准在 brain-mcp 里加 if-platform 分支**(那会把 L2 核心从平台无关退化成平台耦合)——平台差异只准落在 team 的 adapter 层。这是本章要守的红线。

> 注:这是**现状设计评估**,不是历史档。§4.5 落地后回来更新本章 + `last_reconciled`。
