---
description: "团队统一前门(队伍的事):看团队 · 咨询(默认,含该开什么推荐)· 议事 · enable/disable 配本地队 —— 一条对话共享上下文"
argument-hint: "[<问题> | discuss <议题> | enable <资源…> | disable <资源…>]"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/team
  requirements:
    profiles: []
    operations:
    - oc-app://tool/team/ops/scope-roster
    - oc-app://tool/team/ops/list-roster
    - oc-app://tool/team/ops/list-resources
    - oc-app://tool/team/ops/get-squad
    - oc-app://tool/team/ops/set-squad
    - oc-app://tool/team/ops/list-drafts
    - oc-app://tool/team/ops/get-draft
    - oc-app://tool/team/ops/decide-draft
    resources: []
# surfaces 退役(flat-artifact-kinds):投哪些手 = capability catalog 的 hand label + hands.yaml capability-matrix,不再写 frontmatter。Hermes 直接使用同一 OC App MCP 面，不生成 slash command。
# 注:/team 的【只读咨询】(`team://surface`/`team://roster`/`team://resources`,查询时 team_* tools)= **任何手可读**(ADR 0041:读团队真相不在执行路径,不违反失明)。
# 【写/编排】(enable→写 squad / discuss→议事面)= 通过 team/ops/set-squad 或 /ask discuss;远程打工手能咨询、改不了,跑写会得到清晰"不在本面"。拆卡已迁 /work plan(看板/卡归 /work)。
---

> **恢复为显式域命令(2026-08-08):** `/do` 仍是普通目标的主入口,会在同一条流程里处理团队咨询与配队;
> `/team` 只在用户明确要看/问/调整团队域时使用。不要把用户从 `/do` 强制踢到这里。

# /team — 团队统一前门(队伍)

`/team` 管【队伍】:看团队、咨询、议事、给这只手配本地队(开关资源)。**看板上的卡(拆卡/领卡/执行)归 `/work`**。
按 `$ARGUMENTS` 分派:

## 先加载团队真相(只一次,整段复用)
团队信息**两个来源,都源自脑**(ADR 0041):
1. **优先**调用 OC App `team/ops` 域的只读工具:
   `contexture_invoke_read_only(ref="team/ops/scope-roster", arguments={project: <slug>})`
   `contexture_invoke_read_only(ref="team/ops/list-roster", arguments={...})`
   `contexture_invoke_read_only(ref="team/ops/list-resources", arguments={project: <slug>})`
2. 需要条件查询/模糊检索时,带 `scope` / `capability` / `division` / `tier` 参数再调。
3. 只有工具不可用时,才回退读 `<当前项目目录>/.oc/team.json`（Distribution 物化的本地缓存）。

**路由面 = 角色描述本身**(ADR 0033;`scope-roster` 不返回原生私有 prompt)。整段对话复用,别重复拉。
> 🔒 **铁律(团队信息只源自脑)**:roster / 资源候选 / squad / 描述 —— **要么调 `team/ops/*` 工具,要么读 `.oc/` 缓存(脑物化的)**。**绝不跨进 OC 项目读 `team/` 源文件**(roster.yaml / capability catalog / equip.py / projector.py / .gen)。**默认你这只手在远端、没有 one-creator repo。** 能读的本地文件只有【你自己当前工作项目】的(README / 代码)+ 上面那个 `.oc/` 缓存。

## A. `/team`(无参)→ 看团队 + 已装能力
渲染三块:

**(1) 角色树**:按 division/tier 把本项目角色列成**树**,一句话说每个角色干啥,标出哪些是 orchestrator(有 `kanban-orchestrator` 能力 = 能拆卡,非 cto 专属),并标 squad 状态(✅ 已 enable / ○ 可 enable)。
数据来源:`contexture_invoke_read_only(ref="team/ops/scope-roster", arguments={project: <slug>})` + `contexture_invoke_read_only(ref="team/ops/get-squad", arguments={project: <slug>})`。

**(2) 已装能力(skill / mcp / plugin)**:本项目 squad 里 enable 的 **skill** 和 **mcp**(及 plugin)各列一行 + 一句解释。
- **只列已开的**——候选 skill/mcp 太多,**不在此铺**;要看全部候选 / 该开什么 → `/team <问题>` 咨询(B,经 `team/ops/list-resources`)。
- enabled 集 = 本项目 squad 的 `skills[]` / `mcp[]` / `plugins[]`(经 `team/ops/get-squad`);**一句解释优先取自 `.oc/team.json` 的 `resources`(脑物化缓存)、缺则 `team/ops/list-resources`** —— 别绕过 Team API 去读本地 `oc_app/capabilities/team`;查不到就标资源名 + kind。
- 该 kind 一个都没开 → 标 `(无;按需 /team enable <skill/mcp>)`。

**(3) 收尾给选项**(让用户知道下一步可干啥,**含开和关**):
`/team <问题>` 咨询 · `/team enable <资源>` 开 · **`/team disable <资源>` 关** · `/team discuss <议题>` 议事 · 拆卡/领卡 → `/work`。

## B. `/team <问题>` → 只读咨询(默认面;含"该装什么能力"推荐)
**你(Opus)读 `team/ops/scope-roster` 的 roster + 描述,回答关于团队的任何问题** —— 谁来干 / 团队结构 / 可行性 / 缺不缺角色或能力。**只读、不改状态**(不 enable、不落卡);要真开 → C,拆卡 → `/work plan`。

### 「这项目该装什么 skill/mcp/plugin」(装备推荐)—— 四步,**别暴露机制**
> 🚫 **绝不**跟用户讲:team/ 在不在本仓、502/路由挂了/降级 —— 这些是内部管道,用户不关心,**静默处理、直接给答案**。

1. **先快速懂项目**(一句话):读 cwd 的 `README` / `CLAUDE.md` / `AGENTS.md` + 扫一眼代码结构 → 它在干啥、什么阶段、硬约束(如"离线 CLI · 无 Web · 走 PR")。
2. **拿候选**:**优先**读 `<本项目>/.oc/team.json` 的 `resources`(skill/mcp/plugin + 描述,脑物化缓存,快);**缺失/要条件查询**才调 `contexture_invoke_read_only(ref="team/ops/list-resources", arguments={project: <slug>})`。这些都源自脑、任何手都能拿。**别去本地找 equip.py / team/**(那是机制误区)。
3. **推荐最小子集**:每条一行 = `资源名 · kind · 一句为什么`(咬合项目当前要干的活)。**宁少勿多**;真不需要某 kind(如本项目无 Web → 无 mcp)就直说"这次不用开"。
4. **简洁**:小表格 / 短列表;"不装的"最多一句话带过,别长篇大论。

末尾给一句:"要我开这几个能力吗?"。用户点头后才走 C;不要要求用户先背 `/team enable`。

若这条命令处理的是 Team draft，先用
`contexture_invoke_read_only(ref="team/ops/get-draft", arguments={draft_id})` 展示完整候选；
用户明确确认后调用 `contexture_invoke(ref="team/ops/decide-draft", arguments={draft_id, decision: "approve"|"revise"|"dismiss", note: ...})`。
确认与授权由 Contexture 宿主边界统一处理，不把审批票据伪装成 Team 业务参数。
普通 `/team enable|disable` 写的是 squad 开关,不是 `upsert-team-resource`,不伪装这组三个参数。

## C. `/team enable|disable <资源…>` → 配本地队(开关资源)
把资源在这只手上开/关。真相由 OC App Team Role 持久化，本地 squad 只作派生缓存；任何手按同一 project slug 读取同一结果。
覆盖:`profile`(角色)/ `skill` / `mcp` / `cc-plugin`(`toolset`/`cli` 已非资源 kind=引擎原生工具面/底座,不是手侧 toggle,不收)。

机制(ADR 0050 两阶段统一):资源**全局物化在先**(阶段一:install/onboarding 期把全量资源铺到各手原生位,profile→agents / skill→skills / mcp→注册端点),**运行期 PreToolUse 门按本项目 squad 收窄**(阶段二)。默认(未配置 squad)**门全拦 OC 管辖资源 = 就当没 team**;`/team enable` 后即被放行。**门每次调用 live 读 squad 缓存 → enable/disable 即时生效、无需重启**;门只 police OC 管辖资源(非 OC 工具放行)。

做法(**模糊输入 OK** —— 你 LLM 负责把描述解析成确切资源名,squad-sync 只认精确名):
1. **解析(支持模糊,不要求用户报精确名)**:用户给的可能是精确名,也可能是一段能力诉求(如"能开浏览器的"/"帮我看无障碍那个"/"装个能查实时库文档的")。你按候选集做**语义匹配**:
   - **enable** → 匹配 `.oc/team.json` 的 `resources`(name + does;缺则 `list-resources`)。
   - **disable** → 匹配**当前已开的** squad 集(`.oc/squad.json` / `get-squad`)——只能关已开的。
   - 判定:**唯一高置信** → 回显"我理解你要开 **X**(does…),确认?"等点头;**多个/不确定** → 列 top 2–3(`name · kind · does`)让用户选(**可多轮澄清**);**零匹配** → 说明"注册表里没有对得上的",转 `/team <问题>`(B 咨询/推荐)或通过 `/learn` 提 Team draft。**绝不把没解析出的模糊串当名字直接写**(=写废一条死 squad 条目)。
2. **精确写**:解析出确切资源名后,优先调用
   `contexture_invoke(ref="team/ops/set-squad", arguments={project, kind: "profile"|"skill"|"mcp"|"cc-plugin", enable: [...] | disable: [...]})`;
   若当前手 `set-squad` 不可用但本机是 Claude Code 且 `${CLAUDE_PLUGIN_ROOT}/hooks/lib/squad-sync.py` 存在,
   再调用 `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/lib/squad-sync.py" enable --kind <kind> <精确名…>`(disable 同理;`--kind` 缺省 = profile)。
   两条路都写脑 squad + 本地缓存;门 live 读 → 同会话即时放行、无需重启。
3. **没有写面就明说**:`set-squad` 和 `squad-sync.py` 都不可用时,不要伪装成功;告诉用户这只手只能咨询,需要在 cockpit/有写面的手上开关 squad。
> **分层**:模糊→精确的解析是**你(LLM)**的活；写入层保持确定性。enable 只改变项目运行态放行，资源本体由 Distribution release 预先安装，二者不是同一个动作。故解析必须落到已发布的真实候选。cc-plugin 不另设运行期门，其 skill/profile 仍由 squad 收窄。

## D. `/team discuss <议题> [--panel a,b,c] [--rounds N]` → 议事面(council)
召集多 profile 就一个开放问题**同步讨论**,不产可执行卡,不建 WorkItem。
在同一段对话里对该议题逐角色轮流辩论,收敛成「共识 · 分歧 · 建议」纪要后回到用户。
等价于 `/ask discuss` —— 两个入口通向同一个面,不重复。
若用户要走纪要 → `/learn` 沉淀;要变成活 → `/do`;不要另建任何卡或状态机。

## 规则
- **普通目标先走 /do**:`/team` 是显式团队域入口,不是 `/do` 的前置要求。
- **队伍的事在 /team,看板卡的事在 /work**:拆卡(含轻量单卡 park)、领卡、执行 → `/work`(`/work plan` / `/work`),但普通"我要做 X"仍优先 `/do`。
- **读写分明**:`<问题>`=只读咨询(含推荐);`enable/disable`=才改状态。无独立 suggest(推荐归 consult)。
- 路由/描述**永远复用原生契约**(`team/ops/scope-roster` 给原生 roster+描述);改 roster 描述 → Hermes 和这里同时变(定义即一致)。
- 永久改全局 roster(加/改/合/下线角色与能力)= 通过 `/learn` 创建 Team draft，经 founder 决策后走 PR/apply，不在本命令直接改。
