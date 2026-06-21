---
description: "团队管理统一前门:看团队 · 咨询团队一切(默认)· 进子profile(cto 才拆卡)· 装备能力 · 议事 —— 一条对话共享上下文"
argument-hint: "[<目标/问题> | <role> | equip <任务> | discuss <议题>]"
surfaces: [cc]   # 物化到哪些手(per-hand;cc 现行,codex 将来)。绝不物化进 Hermes:动词在 Hermes 是原生(见 README)。
# 注:/team 是【座舱命令】——team_surface/team_commit/team_roster/team_discuss 是 cockpit-only 意图(:8932)。
# 远程打工手(:8930)无这些,跑 /team 会得到清晰"不在本面"。
---

# /team — 团队管理统一前门(默认=咨询团队一切;拆卡=进 `/team <profile>`;equip/discuss 场景增强)

进入【团队规划】。**顶层 `/team <目标>` 是纯咨询**——关于团队的一切(谁干、结构、可行性、推荐),
**只在对话里答,不写 board**。**真要拆卡派活 → 进 `/team <profile>`**(任何有 `kanban-orchestrator` 能力的角色,如 `cto`;
能拆卡是能力决定的,cto 只是位置最高/默认那个,非唯一),拆卡是那个 orchestrator profile 里才特化出来的动作;
咨询和拆卡共享同一段对话上下文,你的意见全程不丢。
⚠️ **落卡是对共享 board 的真写,永远等我显式点头才做,绝不因为带了参数就自动落。**

`equip` / `discuss` 是明确场景的增强子命令(和拆卡正交,见下面 E/F)。

## 先加载路由契约(只一次,整段复用)

调 `mcp__brain-mcp__team_surface(project=<当前项目>)` —— 一次拿全:**本项目 roster**(项目作用域:只本项目角色 +
共享 core,不是全 30)+ **原生 `kanban_decompose` 的 `system_prompt`**(和 Hermes 落卡时**同一份**)。整段对话复用,别重复拉。
> 这份 roster + prompt 就是路由面:A 列树,B 用 roster 描述做咨询/推荐,C 进 orchestrator(cto)才套 `system_prompt` 拆卡。
> **大团队两阶段路由(规模化,奔 100+)**:别让 cto 一次在 100 个角色里选(1-of-100 token 贵、选不准)。两阶段:
>   1. **选部门**:先 `team_surface(project=…)`,只看 division 维度(~12 个)→ 判这活归哪个部门(子树根)。
>   2. **部门内路由**:再 `team_surface(project=…, scope="division ~ <选中部门>")`,只在该部门子树(~7 角色)里拆。
>      子树多层时同理(`division ~ engineering/backend` 再下一层)。两次都是 scoped 只读面,纯 OC、零原生侵入。
>      把 1-of-100 降成 1-of-12 + 1-of-7。
> ⚠️ **此收窄只对源头②(本路径:CC/Opus 读 team_surface 自拆)有效**。源头①(webui 纯 Hermes 聊天)走原生
>    `kanban_decompose._build_roster`,它枚举【全部已装 profile】、**无 scope 钩子**(aux slot 只换模型)——
>    奔规模的路由请走本路径(②);别用 webui 原生聊天做 100-way 路由(要在 native 收窄 = 侵入 vendor,违 glue-only)。
> (`team_surface` 不可达时才退到 `team_roster`(role/capability 查询)/ `team_roster(question=…)` 关键词兜底。)

## 按 `$ARGUMENTS` 分派

### A. `/team`(无参)→ 看团队
按 division/tier 把本项目角色列成**树**,一句话说每个角色干啥、标出哪些是 orchestrator(有 `kanban-orchestrator` 能力 = 能拆卡)。

### B. `/team <目标 / 问题>` → 纯咨询(关于 team 的一切,**不拆不落卡**)
**你(Opus)读上面 `team_surface` 给的 roster + 描述,回答我关于团队的任何问题** —— 这个目标该派给谁、
团队结构/能力地图、可行性、缺不缺角色或能力……**含"该派给谁"的推荐**(用 roster 描述判断,和原生路由同源)。
- 这是默认面、安全面:**只在对话里答,绝不写 board、绝不落卡。**
- 想真把活拆下去派出去 → 见 C:进 `/team <profile>`(任何有 `kanban-orchestrator` 能力的角色,如 `cto`),**拆卡是那里的特化动作**。

### C. `/team <profile>` → 进子 profile(能干什么由该 profile 的能力决定;`/team cto` 是其一例)
起 `@<role>` subagent(它 roster 定义的窄身份 / 最小工具)。
- **若它是 orchestrator(有 `kanban-orchestrator` 能力,如 `cto`)→ 这里才特化出【拆卡】**:
  你套 `team_surface` 给的原生 `system_prompt`(和 Hermes 落卡**同一份**,只是用更聪明的 Opus 读、白嫖 flat 订阅)
  对目标做拆解草案 → 讲给我 → 我给意见(换角色 / 合并 / 拆分 / 删某块),你在**同一段对话**里改(我的意见全在,别丢重说)→
  反复到我满意 → **我显式点头**才调 `mcp__brain-mcp__team_commit(subtasks=[…])` 落卡(大脑单写者,ADR 0009),
  assignee 用对话里定的;落完报我:哪几张卡(id)+ 哪个板;之后走 dispatcher → bridge → `/work`。
  可再 `/team <子role>` 递归往下、深度无限(= Hermes 看板 orchestrator 链),子树落同一块 board。
  **角色多(奔 100+)→ 走上面【大团队两阶段路由】:先选部门、再 `scope="division ~ <部门>"` 在部门内拆,别一次在全表里选。**
  ⚠️ **落卡是对共享 board 的真写,永远等我显式点头,绝不因为带了参数就自动落。**
- **若它是 leaf 执行角色(无 `kanban-orchestrator`)→ 干活 / 以该角色视角咨询,不能拆。**

### E. `/team equip [<任务/需求>]` → 装备面(按需给本地手配 skill/tool)
**和 C 的拆卡/编排面正交** —— 编排面走脑写看板;**装备面只动本地这只手的能力配置,不进看板/profile/拆卡推理**。
背景:CC 默认上下文是轻的(roster 里 27 角色的全部 skill/mcp 不预装),`/team equip` 让你按当前任务真实需要 opt-in 装。
顶层 `/equip` 已并入到这里。

1. **推荐**(限本项目作用域,挑最小子集):
   `python3 team/scripts/equip.py <当前project> <role|-> "<任务>"`
   候选 = roster v2 selector 解析的本 project 资源并集(**全局共享角色 + 本项目独占角色**的 skill/tool 并集,
   见 `roster_v2.project_resources`)。LLM 从候选里挑做这件事真正需要的最小子集,每个带理由 + 一句"不必装别的因为…"。
   **宁少勿多**(装多了拖累推理)。
2. **把推荐讲给我**,我点头/调整(去掉某个 / 加某个,但只能从候选里加)。
3. **我确认后才装**(默认建议、**绝不静默装**):
   `python3 team/scripts/projector.py --apply <project> [role]`
   投影器按 manifest 把选定的 skill/tool 投到当前平台原生位(CC=`.claude/skills/`+`.mcp`;Codex=`CODEX_HOME/skills/`+`AGENTS.md`);
   ruler 在场则经 ruler,否则 guard 降级(生成草案 + 提示)。

**无参** `/team equip` → 按当前项目作用域列起始推荐供我挑。
**时机**:任务初始化(SessionStart hook `oc-equip-init` 提示)· 过程中缺能力时(per-message hook `oc-equip-suggest` 提示)。

### F. `/team discuss <议题> [--panel a,b,c] [--rounds N]` → 议事面(council 多角色讨论)
**和 B 正交** —— B 是"对目标拆出执行计划";F 是"对一个开放问题让若干角色辩论",**不必产出可执行卡**。
默认 chair = team-discuss(议事面对齐的 neutral hand=none council-chair profile),默认 panel 由 chair 现场挑(可显式 `--panel architect,security`);
默认 rounds=4。

底层调:
`mcp__brain-mcp__team_discuss(question=<议题>, panel=[…], chair="team-discuss", rounds=N)`
异步起一张议事卡(skills=[discuss]),后台跑完后 memo 落 notebook 或回贴到该卡。本命令是 chat 侧的薄包装
(参数解析 + 起卡 → 把卡 id 报给我,我之后看 memo)。

## 规则
- **规划在对话里(共享上下文)· 执行才下放 subagent**:落卡(C)后由 `/work` 起角色 subagent 干,**不在本对话里执行**。
- 路由/拆解**永远复用原生契约**(`team_surface` 给原生 prompt+roster)——你只是用更聪明的 Opus 读**同一份**;
  编排单写者仍是脑(ADR 0009)。**改 roster 描述/原生 prompt → Hermes 和这里同时变(定义即一致)。**
- 撞 7 硬门的活,落卡时标清;执行时 `/work` 会停等我 YES。
- **E 装备 / F 议事 vs C 编排/拆卡**:三组**正交场景**,场景不同选不同;有歧义就问我。
- 这是源头②的统一入口;`/track` 已并入(轻量 park 一张卡 = 进 `/team cto` 拆一张直接确认落);
  顶层 `/equip` 已并入(= `/team equip`)。
