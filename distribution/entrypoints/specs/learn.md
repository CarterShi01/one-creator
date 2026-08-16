---
description: "把这次 session 值得复利的东西分流到项目记忆、项目资料、共享 resource 或 team 资源 draft"
argument-hint: "(无需参数;可选:一句话提示这次想沉淀什么;或 `workflow [提示]` = 明说这次沉淀一套跨角色流程)"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/learn
  requirements:
    profiles: []
    operations:
    - domain://memory/operation/learn-deposit
    - application://team-draft/operation/team-draft-create
    - application://team-draft/operation/team-draft-decide
    resources: []
# surfaces 退役(flat-artifact-kinds):投哪些手 = capability catalog hand label + capability-matrix。codex 无 slash → adapter 降级成 AGENTS.md 指令(读本 spec 照做)
---

# /learn — 统一沉淀入口:先分流,再落点

这是**人工策展**入口:由你主动触发,我(手)读这次 session + 项目记忆,先判断学到的东西属于哪种形态,
再放到对应落点。**skill/team 只是其中一种落点**,不要把 `/learn` 默认理解成“炼 skill”。

> 跟低摩擦回流分工:Line-B 不再装 OC 提醒 hook;平台原生 memory 管本地学习,
> OC 的 `learn_deposit` 只在明确调用时写 project-memory 一句话,每周 Hermes 只把 procedural 部分炼成 draft 候选;
> 本命令是高质量人工策展入口,可以显式分流到 project-doc/resource/team-draft 等落点。

## 做法(必须停下来等我确认)

1. **读料**:回顾**这次整个 session**——踩过的坑、摸出来的可复用流程/做法;需要时 `recall_memory` 看项目记忆补充。
	   (`$ARGUMENTS` 若给了提示,就聚焦它。)
2. **先判断落点,不要默认 skill**:
	   > ★**`workflow` 旁路**:`$ARGUMENTS` 以 `workflow` 开头时**跳过本步的分流**,落点直接锁定
	   > `skill_candidate` —— 你已经明说了这次沉淀的是一套流程。**其余步骤一步不跳**,
	   > 第 4 步的确认门照样停。剩下的 `$ARGUMENTS` 当聚焦提示用。
	   - `project-memory`:短项目结论/坑/约定/当前状态;未来同项目会用到。
	   - `project-doc`:项目学习整理、复盘、背景包、长文说明。
	   - `project-note`:半结构化项目笔记。
	   - `project-resource`:项目内 runbook/资料/API 摘要。
	   - `resource`:跨项目工具/API/会议/第三方资料;经 Brain 写 Storage `resource.common/<domain>/...`,不放 team。
	   - `skill_candidate`:可复用方法论/流程/坑,未来同类活会触发。
	   - `command_candidate`:用户操作入口或命令 prompt 需要变。
	   - `mcp_candidate` / `plugin_candidate`:团队需要新工具或外部能力。
	   - `role_candidate`:角色边界、职责描述、SOUL 需要调整。
	   - `binding_change` / `scope_change`:只需要给某角色/项目/hand 调整资源绑定或 labels。
	   - `hook_candidate`:ambient 提醒或手侧自动化规则需要变。
	   - `retirement_candidate`:该合并、下线、收窄。
3. **生成最小必要沉淀项**:
	   - 默认只产 1 条;如果同一件学习必须拆为 memory + resource + skill draft,逐项说明原因。
	   - project-memory → 调 `learn_deposit(destination=project-memory, title=...)`。
	   - project-doc/note/resource → 调 `learn_deposit(destination=project-doc|project-note|project-resource, path=..., title=...)`。
	   - resource → 调 `learn_deposit(destination=resource, domain=tools|domains|meetings|references|..., path=..., title=...)`。
	   - 若是 skill,用官方 skill-creator 最佳实践写成型 `SKILL.md`:description 主动、只写 agent 不知道的、讲 why、渐进披露、name 小写连字符。
	   - **若这套经验要跨多个 Role**(`workflow` 旁路必然如此):在 SKILL.md 正文里带一个**编排块**,
	     照 [`team/governance/methodology/orchestration-schema.md`](../../../team/governance/methodology/orchestration-schema.md) 写
	     —— ` ```yaml ` 块,只含 `tasks[]`(`id`/`role`/`prompt`/`parents`/`skills`)与可选 `inputs`,一个 skill 至多一个。
	     ⚠️ **单角色的流程不要写编排块** —— coordinator 会照着拆成多张卡,把一次连贯思考切碎、
	     每段接缝丢上下文(ADR 0116 退役 workflow 的直接证据之一)。步骤多不是理由,角色多才是。
	     ⚠️ 需要人参与的步骤,在该步 `prompt` 里写明**用 `work_ask` 提问**(能带选项、能跨面回答);
	     **不要自造人闸字段** —— 待人项的唯一格式在 `pending.py`。
	   - 若是 resource/role 变更,写 `team_upsert` 可接受的 YAML body,不含 `name`。
	   - 必须写清 `reason`、`effect`、`targets`,让 `/next`/cockpit 上的人不用读聊天上下文也能判断。
4. **★停下来★**,把分流方案摆给我看,并问:
	   - **写入这个落点?**(memory/resource/project-doc 经 Brain 写对应 Storage store)。
	   - **放入 team 候选?**(team skill/resource/role/binding 走 draft)。
	   - **立即晋级 team draft?**(只有我明确要马上生效时才走)。
	   - **驳回/让你改?**
	   没等到明确回复之前,不写高影响真相源。
5. 我确认“写入 memory/resource/project-doc”后,调用 `learn_deposit` 的对应 destination。
6. 我确认“放入 team 候选”后,调用 `team_draft_create`:
	   - skill:传 `kind=skill_candidate`、`name`、`skill_content`、`description`、`division`、`hand`、`project_scope`。
	   - resource/role/binding/scope 等:传 `kind`、`name`、`target_scope=resource|role`、`body`。
	   - `source=learn_session`, `created_by=<当前手>`, `project=one-creator`。
	   成功后告诉我 draft_id,并说它会出现在 `/next` 与 `oc-cockpit` Team「候选/晋级」。
7. 我明确要求“立即晋级”时,仍先创建 draft,再调用 `team_draft_decide(draft_id, decision=approve)`。
	   晋级写盘只能由后端 apply 完成:
	   - skill → `learn-skill.py`。
	   - 旧 Line-B candidate → `promote-learned.py`。
	   - role/resource/binding → `team_upsert` + `validate_roster.py`。
	   绝不直接 Edit/Write `team/core/catalog.yaml`、`roster.yaml`、`team/core/skills/`。
8. 回答我:写入/创建/晋级了哪条,影响谁,下一步在哪里审批或验证。

## 边界(别乱塞)

- 只沉淀**会改变未来做法**的可复用流程/坑;一次性的调试、已在代码/历史里的,别记。
- 跨项目的**全局事实/用户偏好** → 不默认写;确需写也只建议,别把项目经验塞进 `USER.md`。
- 工具文档、会议讨论、第三方资料 → 默认 `resource`,不是 `team`、不是 `notebook`。
- 不确定给谁用 / 该不该收 → **问我**,别自己拍板写真相源。
- `learn_deposit` 默认仍是低摩擦项目记忆回流;只有显式 destination 才写 project-doc/resource。
- `team_draft_create` 是能力变更的人审队列;不要用 resource 文档冒充 skill。
