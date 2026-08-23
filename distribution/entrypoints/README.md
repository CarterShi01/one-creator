# OC 用户入口规范

本目录 `distribution/entrypoints/specs/*.md` 是 OC 十个用户入口的唯一正文与逻辑依赖声明：
`/ask` `/do` `/next` `/result` `/learn` `/brain` 与显式域入口
`/team` `/work` `/project` `/ocgoal`。入口属于 Distribution，不是 Team resource，也不参与
Business Role selector。Distribution adapter 把同一份规范翻译成目标原生形态。

每份 spec 的原生 `description`/`argument-hint` 旁有 `oc.entrypoint/1` frontmatter，声明稳定
`EntrypointRef` 及所需 Profile/Operation/Resource refs。`resolve` 先把这些 refs 与
`McpClientManifest` join 成 `ResolvedEntrypoint`；renderer 只向目标文件写该目标认识的原生
frontmatter，不把 OC 编译元数据塞进用户 prompt。新增入口必须通过
[`entrypoint.schema.json`](entrypoint.schema.json) 与跨 target logical golden。

**一张 2×2 + 两个横切(ADR 0093 + 0095):** OC 是上下文编译器,命令按**方向 × 算子**排:

|  | **编译**(保真 · 翻译) | **收敛**(压缩 · 落地) |
|---|---|---|
| **人 → agent** | `/ask` 放大成 agent 吃得下的输入 | `/do` 落成 WorkItem + DAG |
| **agent → 人** | `/result` 翻译成人听得懂的边界 | `/next` 压成可决项 |

横切两个:`/learn`=回流 · `/brain`=调用常驻 Agent/理解。

**封顶法则没变,守的不是个数是判据**:普通目标不要求用户先按系统内部结构分类。
`/team` / `/work` / `/project` / `/ocgoal` 只能作为**显式域/兼容入口**:用户明确要看团队、
开关能力、议事、列 WorkItem、领/指定 Card、按 WorkItem/Card 域操作、管理 Project 声明、
管理 Area/Goal 声明时才走;普通"我要做 X"仍进 `/do`,当前轮到我什么仍进 `/next`。
"问系统/读关于系统"的 meta 需求仍然进 `/brain`,不开解释型命令树。

## 十个命令(六个主入口 + 四个显式域入口)

**机制都一样**(CC 官方对 command 的定义):每个都是一份 markdown prompt 模板,**人敲 `/name` 时把它当一段提示词注入**,
指挥模型怎么用底层的 OC App Contexture 工具。CC 不区分它们——**区别在功能,不在机制**。

**两个亚种:**
- **过程命令(procedure)= `/do` `/next` `/learn`**:prompt 驱动模型走一段**有副作用、编排工具的流程**(放大一句意图 / 压缩当前轮到人的事 / 判断是否回流)。这是 CC command 的**原型用途**——封装你不想反复手敲、且要一致执行的多步流程。
- **常驻 Agent 中继命令(agent-relay)= `/brain`**:默认把自然语言问题经 `agent_run_*` 交给常驻 Hermes Provider,体感对齐 oc-cockpit Action bot;本地 guide 与 action 列表只是自然语言意图识别,不是要用户背的二级命令。纪律=临时会话、不保存 chat、Gateway 不可达就明说、需要持久 WorkItem/DAG 时转 `/do`。

| 命令 | 轴 | 亚种 | 敲了它,模型去做什么 | 底层意图工具 |
|---|---|---|---|---|
| `/ask <一个想法>` | 人→agent(编译) | 过程 | 落地**之前**推敲:查主线冲突(配额/horizon/推进次序/撞车,带出处)、列被当成理所当然的前提、按返工代价排 1-3 个分歧点、给天花板;一次只问一个且自带推荐答案、能查的不问。产物 = 一份给 agent 的 prompt + 关注点三件,**零存储** | `team://surface/{project}` · `board://{project}/mine` · `workitem_list`(全只读) |
| `/do <一句话>` | 人→系统 | 过程 | 把一句意图放大成结构:系统判断要不要上板、是否建/续 WorkItem、如何拆图、需要哪些角色/能力、哪些会交还给人;一次摊开、一次点头后落后台,当前 session 立即推进 | `workitem_create`/`get`/`list` · `team://surface/{project}` · `team_commit` · `work_changes` |
| `/next` | 系统→人 | 过程 | 先对账,再用只读 inbox 把“现在需要我处理什么”压缩成几条可决项;用户确认后才行动;人工 ready 卡、HITL、team resource draft、验收、接手都在同一注意力队列 | `work_changes` · `work_pending` · `workitem_list` · `team_draft_list`/`get` · `board://{project}/mine` · `approval_prepare` · `team_draft_decide` · `work_next`/`work_context`/`work_signal`/`work_alive` |
| `/result <card>` | agent→人(编译) | 过程 | 按**人当初写下的关注点**逐条给四态判定(`met`/`shifted`/`broken`/`new`)+ 一句人话 + 证据指针,其余是黑盒;主语必须用用户原词,实现层名词只许进证据指针 | `workitem_get` · `work_context` · `kanban_card`/`kanban_subgraph` · `workitem_ledger` |
| `/learn [提示]` | 回流 | 过程 | 把这次 session 的高价值经验先分流:项目 memory、项目 docs/notes/resources、共享 resource,或 team 资源变更 draft(skill/命令/role/binding 等);team draft 进 `/next`/cockpit 审批 | `learn_deposit` · `team_draft_create` · `team_draft_decide` |
| `/brain <自然语言>` | 常驻 Agent/理解 | agent-relay | 默认把问题交给常驻 Hermes Provider;用户问“能做什么”时列 cockpit ActionFlow;用户问“OC 怎么用”时渲染本地 guide。临时 run 不保存聊天记录 | `agent_run_start`/`observe`/`cancel` · `agent_run_approve`/`clarify`/`message` |
| `/team ...` | 团队域 | 显式域/兼容 | 看团队、团队咨询、能力开关、议事。不要把普通目标踢到这里;`/do` 会在同一流程里处理团队咨询与配队 | `team://surface/{project}` · `team://roster` · `team://resources/{project}/{hand}` · `team_*` 查询/写面 |
| `/work ...` | 工作域 | 显式域/兼容 | 按 WorkItem/Card 域领卡、列业务项、指定卡或显式拆卡。普通目标转 `/do`;当前待办转 `/next` | `work_*` · `workitem_*` · `team_commit` · `board://{project}/mine` |
| `/project ...` | 项目域 | 显式域/兼容 | 看项目身份/归属/路由面,起草或更新 Project 声明,按需物化到当前手。普通目标转 `/do`;WorkItem/Card 操作转 `/work` | `project://index` · `project://{project}` · `area://index` · `goal://index` · `project_upsert` |
| `/ocgoal ...` | 目标域 | 显式域/兼容 | 看 Area/Goal/Focus,审查 Project→Area→Goal 链,起草或更新 Goal/Area 声明。不要把当前聊天线程 goal 和 OC Goal 混用 | `goal://focus` · `area://index`/`{area}` · `goal://index`/`{goal}` · `project://index` · `goal_upsert`/`area_upsert` |

> **谁触发 = 选 command 还是 skill 的判据**:command 是**人**决定何时敲(prompt 只在敲时进上下文);skill 是**模型**按 description 自动加载。
> 这些命令都是**人触发**才成立的(我要推敲 / 我要推进一件事 / 我要知道现在轮到我什么 / 我要翻译结果 / 我要回流 / 我要理解 / 我要显式操作团队/工作/项目/目标域);模型自己冷启动要懂系统,那是 session-start hook 注入的事,不是命令。

> **恢复后的边界**:0093 的核心判据不是“不能有显式域入口”,而是**不能要求用户先给自己做内部分类**。
> 所以 `/do`/`/next` 仍是默认入口;`/team`/`/work`/`/project`/`/ocgoal` 只服务明确点名的域操作和旧习惯兼容。

## per-target 发布(一份源 → N 种原生形态)

| target adapter | 发布形态 | 状态 |
|---|---|---|
| Claude Code | plugin `commands/<name>.md`，由 skills-dir 原生发现 | 现行 |
| Codex | plugin `skills/oc-command-<name>/SKILL.md` | 现行(命令语义降级为 skill) |
| Hermes | 不复制 slash command；profile 直接使用同一 OC App MCP 面 | 现行 |

**加入口 = 在 `specs/` 增加正文并更新入口测试；不修改 Team roster/catalog。**
target 差异只改 `distribution/targets/*.yaml` 与 renderer。

## Hermes 为什么不生成 slash command

`skip` 是**交互形态差异**，不是能力或 authority 差异。CC 有原生 slash command，Codex 用降级指针；
Hermes profile 在常驻 Agent loop 内直接获得 OC App 的 Contexture MCP 工具，所以不再复制一层文本命令。

三只 Hand 的一致性焊在同一个 OC App 领域公开面：`/do` 最终写 WorkItem + Backlog，`/next` 最终
走 lease + `work_*`，`/learn` 最终写 OC Memory/Team draft。Hermes 不得用 Provider 私有 memory、cron、
session 或上游 Kanban 代替这些业务 authority。

`/brain` 只是入口名：它经 Gateway 请求常驻 Hermes Agent 完成临时 run；OC 的业务 authority
仍在 OC App，Hermes 仍是可替换 Provider/Hand。
