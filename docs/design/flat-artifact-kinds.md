# flat-artifact-kinds —— command/hook 升为一等 kind + capability-matrix 统一投影(提案)

> **状态:提案 / 探索(2026-07-01),未决 —— 非现状。** 现状见 §3 与 [`team-layout.md`](team-layout.md)。
> 本文由 reference 挖矿引出:`wshobson-agents`(转译器 capability-matrix)+ `mattpocock-skills`(invocation 分类学)。
> **待创始人拍两个决策(§7)后转 ADR + 实施。** 下一会话处理。
> provenance:derived_from `wshobson-agents` + `mattpocock-skills`(见 `team/reference/sources.yaml`)。

## 1. 诉求

把所有 artifact 类型**打平成一等平行 kind**(wshobson 式):`team/core/skills/` 目录已有,`command`/`hook` 也应有对等的家 + 对等的声明/物化,而不是像现在被特判在 resource 管线之外。

## 2. Reframe:"打平" ≠ 每 kind 语义相同

打平 = **同一条 `resolve → Manifest IR → projector → degrade` 管线,每个 kind 声明自己的 payload + 每手 emit/降级规则**(= wshobson 的 capability matrix)。**不是**"command/hook 要和 skill 行为一样"。

关键洞察:**现在 command/hook 被特判在管线之外**(`render/cc/apply.sh` 手写读 `render/commands/` + `render/hooks.yaml`)。**打平反而更一致**——把它们收进同一条管线、用声明式规则替掉特判代码。诉求不是"制造不一致",是"消除现有的特判不一致"。

> 记录:早先曾判"command/hook 不是 resource"——那是在旧的分层前提(它们=脚手架)下成立;目标换成 wshobson 式统一后,打平才对。目标变,结论变。

## 3. 现状(读码,手 2 勘察)

**允许的 kind(定义处)**:`team/core/labels.yaml:16` `kind.values: [skill, mcp, cc-plugin]`(闭集)· `roster_resolver.py:29` `RESOURCE_KINDS = ("skill","mcp","cc-plugin")`。toolset/cli 已删(引擎原生工具面/底座二进制,非可分发资源)。

**resource 声明**:`resources.yaml` + `resources.schema.json`,必填 `name`+`labels.kind`;label 有 `kind/hand/project/division/tier/tags`;kind-specific 字段(mcp: transport/endpoint/identity · cc-plugin: license)。

**绑定**:`roster.yaml` 硬轴 `[hand, project]`;selector(`==/!=/~/in/and/or/not`)+ 个体 `bind`;`resolve_resources(role)` 返回 `{kind: [name...]}`(roster_resolver.py:236)。`tier:0` = 基础共享货架/装手全局/孤儿豁免(labels.yaml:32,如 a-browser/a-cu/a-win)。

**skill/mcp/cc-plugin 物化**:`resources.yaml → resolve → Manifest IR(manifest.py:44 resources block: skills/plugins/toolsets/mcp)→ projector(hands.yaml projection.content: skills_dir/rules_file/mcp)→ 每手`。Hermes=self(gen-profiles)、CC/Codex=ruler + self_supplement。

**command/hook —— 为何在系统外**:
- command 源 = `render/commands/*.md`(frontmatter `surfaces:[cc,codex]`),**不在 resources.yaml、不进 IR、全局不可绑**;cc/apply.sh:108 直接 copy 到 `~/.claude/commands/`。
- hook 源 = `render/hooks.yaml`(平台中立 intent 注册表:session-start/periodic-nudge/post-turn/pre-tool),**不在 resources.yaml、全局**;cc/apply.sh:130 `INTENT_TO_CC_EVENT` 映射 + 复制脚本 + 合并 settings.json;codex 无 hook → 降级 AGENTS.md standing。

## 4. command / hook / skill 的本质(两个 reference 的相反抽象)

- **species**:skill 与 command = **模型面 prompt 内容**(模型读);hook = **harness 面事件自动化**(确定性,harness 跑,非模型内容)。
- **触发轴**:user-pull(command / user-invoked skill)· model-reach(model-invoked skill)· event-push(hook)。
- skill 与 command **同 species**,差在**触发 + 丰满度**:command = 薄的 user-invoked skill(内容一多变 skill)。hook 是真正不同的那个。
- **wshobson**:agent/skill/command/hook **4 类平级一等**,capability-flag 逐类型转译 + 降级(= 诉求的"都是 resource")。
- **mattpocock**:相反,**收敛**——command = `disable-model-invocation:true` 的 skill(invocation facet),不单列。
- 本提案取 wshobson 方向(创始人明确要分开的一等 kind),但用 mattpocock 的 invocation 角色做 skill↔command 消歧(§7 决策 A)。

## 5. wshobson 机制(手 1 勘察,可复用蓝图)

- **capability matrix**(`tools/adapters/capabilities.py`)= 每手一行 struct:`skills_native/agents_native/commands_native/hooks/...` + 格式字段 `skill_body_max_bytes / tool_name_case / bare_model_aliases / context_file_name` + `MODEL_ALIASES` + `TOOL_NAME_MAPS`。**= 降级逻辑的单一真相源。**
- **逐类型 emit + 降级**:adapter 查 capability → 原生 emit 或降级。例:command 在 Codex 不原生 → **降级成 skill**(collision 检测);skill body >8KB → 切分溢出 `references/`;tool 名/model 别名按手重映射;权限块生成(CC `tools:` → OpenCode `permission:` deny)。
- **IR-less**(adapter 直读 PluginSource dataclass)——⚠️**OC 更强:已有 Manifest IR(ADR 0036)**,不退回 IR-less。
- 加一手 = 填一行 capability + 一个 adapter;加一类型 = 一个 source dataclass + 各 adapter 一条规则。单一真相源 plugins/,生成物 gitignore。

## 6. 目标架构:5 个平级 kind,一条管线,capability-matrix 驱动

| kind | 有本地文件体? | core/ 家 | 默认 scope | 每手投影面 |
|---|---|---|---|---|
| **skill** | ✅ | `core/skills/`(已有) | 角色可绑 / tier:0 | skills_dir |
| **command** | ✅ | `core/commands/`(**新**) | 能力型可绑 / 控制面 tier:0 | slash 命令面(降级 skill/指针) |
| **hook** | ✅ | `core/hooks/`(**新**) | 多为 tier:0 全局 | 原生 hook(降级 standing 指令) |
| **cc-plugin** | ❌(外部 marketplace 引用) | 无(注册表项) | 角色可绑 | marketplace 装 |
| **mcp** | ❌(endpoint) | 无(注册表项) | 角色可绑 / tier:0 | mcp 端点注册 |

打平 = **统一注册进 resources.yaml(kind + labels)+ 统一走 Manifest IR + projector**。有文件体的(skill/command/hook)给 `core/<type>/` 目录;endpoint/外部引用的(mcp/cc-plugin)本就注册表项、无需目录。**"cc-plugin 也该有"——它已是平级 kind,只是无本地文件体故无目录;真正要补目录的是 command + hook。**

**心脏 = 把 wshobson capability matrix 吸进 `hands.yaml`**(替掉 apply.sh 特判):

| 每手声明 | CC | Codex | Hermes |
|---|---|---|---|
| `command_native` | ✅ `.claude/commands/` | ❌→降级 skill / AGENTS 指针 | ❌(动词原生,不投) |
| `hook_native` | ✅ settings.json(26 事件) | ❌→降级 AGENTS standing | ✅ 原生 cron/background |
| `skill_body_max` | 0 | 8192(切分溢出) | 0 |
| `tool_name_case` / `model_alias` | CamelCase / bare | none / gpt-5 映射 | (脑侧原生) |

projector 读 matrix → 每 kind 按规则 emit 或降级。**apply.sh 里现有的降级(command→AGENTS 指针、hook→standing)本就在做,打平只是从手写代码提成 matrix 声明。**

## 7. 待拍的 2 个决策

**决策 A(crux):command = 独立 kind,还是 skill + `invocation:user` facet?**
- 创始人明确要 wshobson 式分开目录 → **推荐:独立 `kind:command`**(`core/commands/`)。
- 代价:command 与 skill 同 species,需**消歧规则**:用 mattpocock 的 invocation 角色切——**command = 用户打的编排入口(薄,可调 skill);skill = 模型可达的复用纪律**。两者都想要 → 它是 command,内部指向 skill(user→model 组合律)。
- 落点:grill-me → `kind:command`(能力型,可绑角色);`/work //team //learn //brain` → `kind:command`+`tier:0`(控制面全局)。

**决策 B:hook 的默认 scope。** hook 多是全局 plumbing、不该逐角色绑。推荐 **hook 默认 `tier:0`(全局货架)**,role/project scope 作范式预留(hooks.yaml 本有 role-scope 预留字段)。结构上支持"角色绑 hook"但不默认发生。

## 8. 张力化解(手 2 列的 8 条,逐条声明式处理)

| 张力 | 化解 |
|---|---|
| command 是平台特定入口非统一能力 | 接受:kind 带 payload 差异 + `surfaces` label;projector 按手投不同面(schema 本就 kind-specific)|
| hook 是 harness 自动化非可委派工作 | 默认 `tier:0` 全局(决策 B);不强制角色绑 |
| 4 控制面命令是全局 glue | `kind:command`+`tier:0`;flat 不等于强制角色绑 |
| mcp endpoint vs command/hook 文件体 | kind 允许不同 payload;mcp/cc-plugin 注册表项无目录、skill/command/hook 有目录 |
| Codex 无 hook 事件 | capability matrix `hook_native:false` → 降级 AGENTS standing(现已如此)|
| 角色可绑命令破坏"命令全局"假设 | 控制面命令 tier:0、能力命令才可绑;label/tier 同时支持两者 |
| tier:0 语义对 hook 不贴 | 备注 `nature: capability\|plumbing`;tier:0 取"全局 scope"义,不取"能力"义 |
| 降级路径不对称 | 正是 capability matrix 的职责:每 kind 一条 emit+degrade 规则 |

> **唯一要守住的纪律**:kind 语义分清「能力 kind(skill/mcp/cc-plugin/command)」vs「plumbing kind(hook)」,别让"模型能干什么"和"harness 自动做什么"糊在一起。用 kind 字段 + `nature: capability\|plumbing` 备注即可。

## 9. 迁移波次(手 2 已定位文件)

1. **enum**:`labels.yaml` kind 加 `command, hook`;`roster_resolver.py:29` `RESOURCE_KINDS` 加两项(resolve 自动覆盖 roster_resolver.py:227)。
2. **迁移**:`render/commands/*.md` → `core/commands/` + resources.yaml(kind:command,`surfaces`→label);`render/hooks.yaml` → `core/hooks/` + resources.yaml(kind:hook,`intent`→label)。CC 实现脚本 `render/cc/hooks/*.sh` 留原地(per-hand 实现件)。
3. **IR**:`manifest.py:44` resources block 加 commands/hooks。
4. **capability matrix**:`hands.yaml` 每手加 `command_native/hook_native/skill_body_max/tool_name_case/model_alias`;`projector.py`(platform_targets + emit_ruler + self_supplement)按 matrix emit+降级,吸收 `cc/apply.sh:108-174` + `codex/apply.sh` 的特判。
5. **校验**:`validate_roster` `_known_*` 认新 kind + hand-fused(cc-command→hand==claude-code)+ tier:0 孤儿豁免。

## 10. 关联

- **学习源**:`wshobson-agents`(capability-matrix,via learn-from-wshobson-agents)· `mattpocock-skills`(invocation 分类学,via learn-from-mattpocock-skills)。
- **ADR**:0045(kind 收敛=本提案的边界起点,加 kind 需论证不撞收敛精神)· 0036(Manifest IR)· 0007(projector/adapter)· 0051(tier:0 全局货架)· 0047(顶层信封 vs metadata)。
- **代码锚点**:`team/core/labels.yaml` · `resources.schema.json` · `roster_resolver.py` · `assemble/manifest.py` · `render/hands.yaml` · `render/projector.py` · `render/commands/` · `render/hooks.yaml` · `render/cc/apply.sh` · `render/codex/apply.sh` · `check/validate_roster.py`。

## 11. 下一步

拍决策 A+B → 起草 ADR「command/hook 升一等 kind + capability-matrix 驱动的统一投影(吸收 apply.sh 特判)」→ 按 §9 波次实施 + 更新 `team-layout.md` §3 目录 & §4 render 流水线。
