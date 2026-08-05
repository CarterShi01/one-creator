---
description: "把这次 session 踩的坑/摸出的流程,蒸馏成 team 资源变更 draft,经 /next 或 cockpit 审批后晋级"
argument-hint: "(无需参数;可选:一句话提示这次想沉淀什么)"
# surfaces 退役(flat-artifact-kinds):投哪些手 = resources.yaml hand label + capability-matrix。codex 无 slash → adapter 降级成 AGENTS.md 指令(读本 spec 照做)
---

# /learn — 把这次 session 学到的,蒸馏成 team 资源 draft

这是**人工策展**入口:由你主动触发,我(手)读这次 session + 项目记忆,蒸馏出一个
**team_resource_draft**。它可能是一条 skill,也可能是命令、MCP/plugin 注册、role 边界、binding/scope
调整、hook/ambient 规则或下线建议。默认只进**候选/晋级队列**,不直接改 team 真相源。

> 跟"自动学习"分工:Line-B hook 只 `learn_deposit` 一句话,每周 Hermes 炼候选;
> 本命令是高质量人工策展入口,但同样先进入 draft。晋级由 `/next` 或 `oc-cockpit` 审批触发。

## 做法(必须停下来等我确认)

1. **读料**:回顾**这次整个 session**——踩过的坑、摸出来的可复用流程/做法;需要时 `recall_memory` 看项目记忆补充。
	   (`$ARGUMENTS` 若给了提示,就聚焦它。)
2. **先判断资源层级,不要默认 skill**:
	   - `skill_candidate`:可复用方法论/流程/坑,未来同类活会触发。
	   - `command_candidate`:用户操作入口或命令 prompt 需要变。
	   - `mcp_candidate` / `plugin_candidate`:团队需要新工具或外部能力。
	   - `role_candidate`:角色边界、职责描述、SOUL 需要调整。
	   - `binding_change` / `scope_change`:只需要给某角色/项目/hand 调整资源绑定或 labels。
	   - `hook_candidate`:ambient 提醒或手侧自动化规则需要变。
	   - `retirement_candidate`:该合并、下线、收窄。
3. **生成最小必要 draft**:
	   - 默认只产 1 条;如果必须多文件同生共死,才产一个包含多 target 的 draft。
	   - 若是 skill,用官方 skill-creator 最佳实践写成型 `SKILL.md`:description 主动、只写 agent 不知道的、讲 why、渐进披露、name 小写连字符。
	   - 若是 resource/role 变更,写 `team_upsert` 可接受的 YAML body,不含 `name`。
	   - 必须写清 `reason`、`effect`、`targets`,让 `/next`/cockpit 上的人不用读聊天上下文也能判断。
4. **★停下来★**,把 draft 摆给我看,并问:
	   - **放入候选?**(推荐默认)。
	   - **立即晋级?**(只有我明确要马上生效时才走)。
	   - **驳回/让你改?**
	   没等到明确回复之前,不写 draft ledger,更不写真相源。
5. 我确认“放入候选”后,调用 `team_draft_create`:
	   - skill:传 `kind=skill_candidate`、`name`、`skill_content`、`description`、`division`、`hand`、`project_scope`。
	   - resource/role/binding/scope 等:传 `kind`、`name`、`target_scope=resource|role`、`body`。
	   - `source=learn_session`, `created_by=<当前手>`, `project=one-creator`。
	   成功后告诉我 draft_id,并说它会出现在 `/next` 与 `oc-cockpit` Team「候选/晋级」。
6. 我明确要求“立即晋级”时,仍先创建 draft,再调用 `team_draft_decide(draft_id, decision=approve)`。
	   晋级写盘只能由后端 apply 完成:
	   - skill → `learn-skill.py`。
	   - 旧 Line-B candidate → `promote-learned.py`。
	   - role/resource/binding → `team_upsert` + `validate_roster.py`。
	   绝不直接 Edit/Write `resources.yaml`、`roster.yaml`、`team/core/skills/`。
7. 回答我:创建/晋级了哪条 draft、影响谁、下一步在哪里审批或验证。

## 边界(别乱塞)

- 只沉淀**会改变未来做法**的可复用流程/坑;一次性的调试、已在代码/历史里的,别记。
- 跨项目的**全局事实/用户偏好**(不属于某个项目)→ 不走这条,归全局记忆层(`MEMORY.md`/`USER.md`)。
- 不确定给谁用 / 该不该收 → **问我**,别自己拍板写真相源。
- `learn_deposit` 仍是低摩擦记忆回流,不是晋级请求;不要把两者混成一个。
