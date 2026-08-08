# OC 手命令 spec(command-spec 单一源,#6)

本目录(`team/core/commands/`)的 `*.md` 是 OC 手命令 prompt 本体的**单一真相源**
(`/ask` `/do` `/next` `/result` `/learn` `/brain` + 显式域入口 `/team` `/work` `/project` `/ocgoal`)。
命令自身作为 **`kind:command` 资源**登记进 `capability/core/catalog.yaml`(name+labels.hand+tier:0+argument_hint);
投哪些手、native 装 slash 还是降级 = `render/hands.yaml` 的 **capability-matrix**(`projection.emit.command`)决定,
不再靠 frontmatter `surfaces`(已退役,flat-artifact-kinds.md §5.1)。

**一张 2×2 + 两个横切(ADR 0093 + 0095):** OC 是上下文编译器,命令按**方向 × 算子**排:

|  | **编译**(保真 · 翻译) | **收敛**(压缩 · 落地) |
|---|---|---|
| **人 → agent** | `/ask` 放大成 agent 吃得下的输入 | `/do` 落成 WorkItem + DAG |
| **agent → 人** | `/result` 翻译成人听得懂的边界 | `/next` 压成可决项 |

横切两个:`/learn`=回流 · `/brain`=问脑/理解。

**封顶法则没变,守的不是个数是判据**:普通目标不要求用户先按系统内部结构分类。
`/team` / `/work` / `/project` / `/ocgoal` 只能作为**显式域/兼容入口**:用户明确要看团队、
开关能力、议事、列 WorkItem、领/指定 Card、按 WorkItem/Card 域操作、管理 Project 声明、
管理 Area/Goal 声明时才走;普通"我要做 X"仍进 `/do`,当前轮到我什么仍进 `/next`。
"问系统/读关于系统"的 meta 需求仍然进 `/brain`,不开解释型命令树。

## 十个命令(六个主入口 + 四个显式域入口)

**机制都一样**(CC 官方对 command 的定义):每个都是一份 markdown prompt 模板,**人敲 `/name` 时把它当一段提示词注入**,
指挥模型怎么用底层的 brain-mcp 意图工具。CC 不区分它们——**区别在功能,不在机制**。

**两个亚种:**
- **过程命令(procedure)= `/do` `/next` `/learn`**:prompt 驱动模型走一段**有副作用、编排工具的流程**(放大一句意图 / 压缩当前轮到人的事 / 判断是否回流)。这是 CC command 的**原型用途**——封装你不想反复手敲、且要一致执行的多步流程。
- **问脑命令(agent-relay)= `/brain`**:默认把自然语言问题经 `agent_run_*` 交给后台 Hermes,体感对齐 oc-cockpit Action bot;本地 guide 与 action 列表只是自然语言意图识别,不是要用户背的二级命令。纪律=临时会话、不保存 chat、Gateway 不可达就明说、需要持久 WorkItem/DAG 时转 `/do`。

| 命令 | 轴 | 亚种 | 敲了它,模型去做什么 | 底层意图工具 |
|---|---|---|---|---|
| `/ask <一个想法>` | 人→agent(编译) | 过程 | 落地**之前**推敲:查主线冲突(配额/horizon/推进次序/撞车,带出处)、列被当成理所当然的前提、按返工代价排 1-3 个分歧点、给天花板;一次只问一个且自带推荐答案、能查的不问。产物 = 一份给 agent 的 prompt + 关注点三件,**零存储** | `team://surface/{project}` · `board://{project}/mine` · `workitem_list`(全只读) |
| `/do <一句话>` | 人→系统 | 过程 | 把一句意图放大成结构:系统判断要不要上板、是否建/续 WorkItem、如何拆图、需要哪些角色/能力、哪些会交还给人;一次摊开、一次点头后落后台,当前 session 立即推进 | `workitem_create`/`get`/`list` · `team://surface/{project}` · `team_commit` · `work_changes` |
| `/next` | 系统→人 | 过程 | 先对账,再用只读 inbox 把“现在需要我处理什么”压缩成几条可决项;用户确认后才领取执行;人工 ready 卡、HITL、验收、接手都在同一注意力队列 | `work_changes` · `board://{project}/mine` · `work_next`/`work_context`/`work_signal`/`work_alive` · `workitem_accept`/`abandon` |
| `/result <card>` | agent→人(编译) | 过程 | 按**人当初写下的关注点**逐条给四态判定(`met`/`shifted`/`broken`/`new`)+ 一句人话 + 证据指针,其余是黑盒;主语必须用用户原词,实现层名词只许进证据指针 | `workitem_get` · `work_context` · `kanban_card`/`kanban_subgraph` · `workitem_ledger` |
| `/learn [提示]` | 回流 | 过程 | 把这次 session 的高价值经验先分流:项目 memory、项目 docs/notes/resources、共享 resource,或 team 资源变更 draft(skill/命令/role/binding 等);team draft 进 `/next`/cockpit 审批 | `learn_deposit` · `team_draft_create` · `team_draft_decide` |
| `/brain <自然语言>` | 问脑/理解 | agent-relay | 默认把问题交给后台 Hermes;用户问“能做什么”时列 cockpit ActionFlow;用户问“OC 怎么用”时渲染本地 guide。临时 run 不保存聊天记录 | `agent_run_start`/`observe`/`cancel` · `agent_run_approve`/`clarify`/`message` |
| `/team ...` | 团队域 | 显式域/兼容 | 看团队、团队咨询、能力开关、议事。不要把普通目标踢到这里;`/do` 会在同一流程里处理团队咨询与配队 | `team://surface/{project}` · `team://roster` · `team://resources/{project}/{hand}` · `team_*` 查询/写面 |
| `/work ...` | 工作域 | 显式域/兼容 | 按 WorkItem/Card 域领卡、列业务项、指定卡或显式拆卡。普通目标转 `/do`;当前待办转 `/next` | `work_*` · `workitem_*` · `team_commit` · `board://{project}/mine` |
| `/project ...` | 项目域 | 显式域/兼容 | 看项目身份/归属/路由面,起草或更新 Project 声明,按需物化到当前手。普通目标转 `/do`;WorkItem/Card 操作转 `/work` | `project://index` · `project://{project}` · `area://index` · `goal://index` · `project_upsert` |
| `/ocgoal ...` | 目标域 | 显式域/兼容 | 看 Area/Goal/Focus,审查 Project→Area→Goal 链,起草或更新 Goal/Area 声明。不要把当前聊天线程 goal 和 OC Goal 混用 | `goal://focus` · `area://index`/`{area}` · `goal://index`/`{goal}` · `project://index` · `goal_upsert`/`area_upsert` |

> **谁触发 = 选 command 还是 skill 的判据**:command 是**人**决定何时敲(prompt 只在敲时进上下文);skill 是**模型**按 description 自动加载。
> 这些命令都是**人触发**才成立的(我要推敲 / 我要推进一件事 / 我要知道现在轮到我什么 / 我要翻译结果 / 我要回流 / 我要理解 / 我要显式操作团队/工作/项目/目标域);模型自己冷启动要懂系统,那是 session-start hook 注入的事,不是命令。

> **恢复后的边界**:0093 的核心判据不是“不能有显式域入口”,而是**不能要求用户先给自己做内部分类**。
> 所以 `/do`/`/next` 仍是默认入口;`/team`/`/work`/`/project`/`/ocgoal` 只服务明确点名的域操作和旧习惯兼容。

## per-hand 物化(一份源 → N 只手)

| capability-matrix `emit.command` | 物化到 | 状态 |
|---|---|---|
| CC `native` | `~/.claude/commands/<name>.md`(CC slash 命令) | 现行 |
| Codex `degrade` | `$CODEX_HOME/oc-commands/<name>.md` + AGENTS.md 指针(无 slash) | 现行(降级) |
| Hermes `skip` | 不物化(动词在 Hermes 原生) | 现行 |

**加命令 = 放个 `core/commands/<name>.md`(本体)+ `capability/core/catalog.yaml` 登记一条 `kind:command`(hand+tier:0+argument_hint);不改 adapter。**
清单/策略由 `render/emit.py`(hand-global 解析)+ `hands.yaml` capability-matrix 统一给出(flat-artifact-kinds.md §5)。

## ⚠️ 绝不物化进 Hermes —— 这些动词在 Hermes 是【原生】

这些命令是**外部手够到 Hermes 原生能力的假肢**(见 `docs/design/interaction-alignment.md` §4),**不对称**:

| 命令 | Hermes 那边对应的(原生) | 所以 |
|---|---|---|
| `/ask` | Hermes 就是被推敲的对象本身,它不需要先问自己"这要求合理吗" | 不物化 |
| `/next` | Hermes 自己就知道“现在轮到谁什么” | Hermes 不需要 /next skill |
| `/result` | Hermes 不需要把自己干的事翻译给自己听 | 不物化 |
| `/do` | Hermes 原生编排/执行本来就在脑内 | Hermes 不需要 /do skill |
| `/learn` | Hermes 原生学习闭环(直接写自己记忆) | reflux 纯手侧,Hermes 不需要 |
| `/brain` | Hermes **是被问的脑本身**;命令只是外部手到 Hermes Gateway 的薄通天窗 | 不物化进 Hermes;Hermes 原生就是回答方 |
| `/team` `/work` `/project` `/ocgoal` | Hermes 原生就有团队/工作/项目/目标治理能力 | 外部手显式域入口;Hermes 不需要 |

**三处一致焊在哪**:不是"把命令物化进 Hermes",而是 **命令底层都打 brain-mcp,而 brain-mcp 薄复用原生**
(`team://surface/{project}` = 同一份 roster 描述;`project://` / `goal://` 读同一份声明派生视图;
`work_signal`/`team_commit` reuse 原生公开 `decompose_task`/`kanban_db`)。
ADR 0033:去掉了对 `kanban_decompose` 私有 prompt 的复刻(路由面=描述,ADR 0016);CI `brain-mcp/selftest_hermes_contract.py`
守残留 kanban_db 契约面(漂了即红)。Hermes chat = Hermes CLI(同脑),一致免费。
