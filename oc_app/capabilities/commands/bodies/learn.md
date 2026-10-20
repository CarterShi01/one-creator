---
description: "把这次 session 值得复利的东西分流到项目记忆、项目资料、共享 resource 或 team 资源 draft"
argument-hint: "(无需参数;可选:一句话提示这次想沉淀什么;或 `workflow [提示]` = 明说这次沉淀一套跨角色流程)"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/learn
  requirements:
    profiles: []
    operations:
    - oc-app://tool/project/resource/append
    - oc-app://tool/team/ops/govern/create-draft
    - oc-app://tool/team/ops/govern/decide-draft
    resources: []
---

# /learn — 统一沉淀入口:先分流,再落点

这是**人工策展**入口:由你主动触发,我(手)读这次 session + 项目记忆,先判断学到的东西属于哪种形态,
再放到对应落点。**skill/team 只是其中一种落点**,不要把 `/learn` 默认理解成"炼 skill"。

> 跟低摩擦回流分工:平台原生 memory 管 Agent 本地学习;
> 本命令是高质量人工策展入口,统一写入 Project Resource 或 Team draft。

## 做法(必须停下来等我确认)

1. **读料**:回顾**这次整个 session**——踩过的坑、摸出来的可复用流程/做法;需要时读项目记忆补充。
   (`$ARGUMENTS` 若给了提示,就聚焦它。)

2. **先判断落点,不要默认 skill**:
   > ★**`workflow` 旁路**:`$ARGUMENTS` 以 `workflow` 开头时**跳过本步的分流**,落点直接锁定
   > `skill_candidate` —— 你已经明说了这次沉淀的是一套流程。**其余步骤一步不跳**,
   > 第 4 步的确认门照样停。剩下的 `$ARGUMENTS` 当聚焦提示用。
   - `project-memory`:短项目结论/坑/约定/当前状态;未来同项目会用到。
   - `project-doc`:项目学习整理、复盘、背景包、长文说明。
   - `project-note`:半结构化项目笔记。
   - `project-resource`:项目内 runbook/资料/API 摘要。
   - `resource`:跨项目工具/API/会议/第三方资料。
   - `skill_candidate`:可复用方法论/流程/坑,未来同类活会触发。
   - `command_candidate`:用户操作入口或命令 prompt 需要变。
   - `mcp_candidate` / `plugin_candidate`:团队需要新工具或外部能力。
   - `role_candidate`:角色边界、职责描述需要调整。
   - `binding_change` / `scope_change`:只需要给某角色/项目/hand 调整资源绑定或 labels。
   - `hook_candidate`:ambient 提醒或手侧自动化规则需要变。
   - `retirement_candidate`:该合并、下线、收窄。

3. **生成最小必要沉淀项**:
   - 默认只产 1 条;如果同一件学习必须拆为 memory + resource + skill draft,逐项说明原因。
   - `project-memory` / `project-doc` / `project-note` / `project-resource` / `resource` →
     调 `contexture_invoke(ref="project/resource/append", arguments={project, destination: "resources/<明确路径>.md", title, body: content})`。
   - 若是 skill,用官方 skill-creator 最佳实践写成型 `SKILL.md`:description 主动、只写 agent 不知道的、讲 why、渐进披露、name 小写连字符。
   - 若这套经验跨多个 Role，在 SKILL.md 正文中把参与职责、先后关系和交接条件写清；当前 Team
     没有独立 workflow schema 或运行时，不引用已退役的 `team/governance` 路径。
   - Team 变更统一写成 `team/ops/govern/create-draft` 可接受的 YAML mapping。`target_scope=resource`
     用于 skill/resource/tool，`target_scope=role` 用于 Profile；`body` 内带完整候选声明正文。
   - 必须写清 `reason`、`effect`、`targets`,让 `/next`/cockpit 上的人不用读聊天上下文也能判断。

4. **★停下来★**,把分流方案摆给我看,并问:
   - **写入这个落点?**(写入所选 Project 的普通 Resource)。
   - **放入 team 候选?**(team skill/resource/role/binding 走 draft)。
   - **立即晋级 team draft?**(只有我明确要马上生效时才走)。
   - **驳回/让你改?**
   没等到明确回复之前,不写高影响真相源。

5. 我确认"写入 Project Resource"后,调用
   `contexture_invoke(ref="project/resource/append", arguments={project, destination: "resources/<明确路径>.md", title, body: content})`。

6. 我确认"放入 team 候选"后,严格按当前 Tool schema 调用
   `contexture_invoke(ref="team/ops/govern/create-draft", arguments={kind, title, reason, name, target_scope, body, effect, project})`。
   skill 使用 `kind="skill_candidate"`、`target_scope="resource"`；`body` 必须是可被 YAML 解析的
   mapping，并在其中保存完整 SKILL.md 候选、适用角色和来源 `learn_session`。
   成功后告诉我 draft_id,并说它会出现在 `/next` 与 `oc-cockpit` Team「候选/晋级」。

7. 我明确要求"立即晋级"时,仍先创建 draft,再调用
   `contexture_invoke(ref="team/ops/govern/decide-draft", arguments={draft_id, decision: "approve"})`。
   approve 只产生“允许开 PR”的 Decision receipt；声明真正生效仍由后续 PR/apply 完成。
   绝不直接 Edit/Write `oc_app/capabilities/team` 下的 Profile、Skill、Tool 声明。

8. 回答我:写入/创建/晋级了哪条,影响谁,下一步在哪里审批或验证。

## 边界(别乱塞)

- 只沉淀**会改变未来做法**的可复用流程/坑;一次性的调试、已在代码/历史里的,别记。
- 跨项目的**全局事实/用户偏好** → 不默认写;确需写也只建议,别把项目经验塞进全局。
- 工具文档、会议讨论、第三方资料 → 默认 `resource`,不是 `team`、不是 `notebook`。
- 不确定给谁用 / 该不该收 → **问我**,别自己拍板写真相源。
