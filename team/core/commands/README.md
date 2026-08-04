# OC 手命令 spec(command-spec 单一源,#6)

本目录(`team/core/commands/`)的 `*.md` 是 OC 手命令 prompt 本体的**单一真相源**(`/work` `/team` `/learn` `/brain`)。
命令自身作为 **`kind:command` 资源**登记进 `team/core/resources.yaml`(name+labels.hand+tier:0+argument_hint);
投哪些手、native 装 slash 还是降级 = `render/hands.yaml` 的 **capability-matrix**(`projection.emit.command`)决定,
不再靠 frontmatter `surfaces`(已退役,flat-artifact-kinds.md §5.1)。

**四轴正交基(完整 + 封顶):** `/work`=执行 · `/team`=规划 · `/learn`=回流 · `/brain`=理解(只读·非功能)。
前三"对脑做事",`/brain` "理解脑"。**`/brain` 是第 4 也是最后一个命令**——以后"读关于系统"的 meta 需求进它的 section,不开新命令。

## 四个命令(各是什么 / 什么时候敲)

**机制都一样**(CC 官方对 command 的定义):每个都是一份 markdown prompt 模板,**人敲 `/name` 时把它当一段提示词注入**,
指挥模型怎么用底层的 brain-mcp 意图工具。CC 不区分它们——**区别在功能,不在机制**。

**两个亚种:**
- **过程命令(procedure)= `/work` `/team` `/learn`**:prompt 驱动模型走一段**有副作用、编排工具的流程**(领卡→回写 / 咨询→落卡 / 判断→回流)。这是 CC command 的**原型用途**——封装你不想反复手敲、且要一致执行的多步流程。
- **参考命令(reference)= `/brain`**:prompt 驱动模型**渲染一段知识**(无副作用、几乎不调工具)。是 command 的**合法但非原型**用法,靠"给人的、按需的、可发现的系统讲解"立住;**纪律=只读、薄视图、章节寻址**,防它从参考滑成杂物。

| 命令 | 轴 | 亚种 | 敲了它,模型去做什么 | 底层意图工具 |
|---|---|---|---|---|
| `/work [n] [project] \| new \| items \| plan` | 执行 | 过程 | 领我被派的卡(bridge 已代持,**跨板**:项目板 + 各活自己的 `wi_*` 板)→ 按 assignee 起收窄 subagent 干 → 自陈回写;真干不下去才 blocked。另有 `new`(建 WorkItem)/ `items`(看业务项)/ `plan`(拆卡落板) | `work_next`/`work_context`/`work_signal`/`work_alive`/`work_report` · `workitem_create`/`get`/`list`/`accept` · `team_commit` · `kanban_cancel`/`comment` |
| `/team [<问题>\|discuss <议题>\|enable <资源…>\|disable <资源…>]` | 团队(咨询+议事+配队) | 过程 | 默认(无子)= **只读咨询**:读 roster 回答"谁来干 / 团队结构 / 缺不缺角色",**含"这项目该装什么 skill/mcp"的装备推荐**;`enable`/`disable` 配本项目 squad;`discuss` 召集议事 | `team_surface`/`team_roster`/`team_resources`(手面也有,ADR 0041)· `squad_get`/`squad_set` · `team_discuss`(座舱面 :8932) |
| `/learn <结论> [role]` | 回流 | 过程 | 把"会改变未来跨任务决策"的高价值学习回流进可移植项目记忆 + 排周回放(只上浮高价值) | `learn_deposit` |
| `/brain [section]` | 理解 | 参考 | 给操作的人讲全局心智模型 + 脑能干啥 + 怎么交互(8 节:model/flow/tools/persona/memory/notebook/adr/team);**只解释不做事** | (不调用;读活 tools/list + 真相源文档) |

> **谁触发 = 选 command 还是 skill 的判据**:command 是**人**决定何时敲(prompt 只在敲时进上下文);skill 是**模型**按 description 自动加载。
> 四个都是**人触发**才成立的(我要做活 / 我要规划 / 我要回流 / 我要理解);模型自己冷启动要懂系统,那是 session-start hook 注入的事,不是命令。

> **两处已迁走的去向**(本表曾经陈了一版,**写清去哪了,不只删**):
> · **拆卡**从 `/team` 默认迁到 **`/work plan`** —— 看板与卡整体归 `/work`(`team.md` frontmatter 已声明),
>   `/team` 只留"队伍"这一根轴。
> · **`equip` 子命令已取消**,并入 **`/team <问题>` 的默认咨询**(装备推荐是"回答关于团队的问题"的一种,
>   不值一个子命令);讲解性的"装备是什么"在 **`/brain equip`** 那一节。顶层 `/equip` 更早已并入。

## per-hand 物化(一份源 → N 只手)

| capability-matrix `emit.command` | 物化到 | 状态 |
|---|---|---|
| CC `native` | `~/.claude/commands/<name>.md`(CC slash 命令) | 现行 |
| Codex `degrade` | `$CODEX_HOME/oc-commands/<name>.md` + AGENTS.md 指针(无 slash) | 现行(降级) |
| Hermes `skip` | 不物化(动词在 Hermes 原生) | 现行 |

**加命令 = 放个 `core/commands/<name>.md`(本体)+ `resources.yaml` 登记一条 `kind:command`(hand+tier:0+argument_hint);不改 adapter。**
清单/策略由 `render/emit.py`(hand-global 解析)+ `hands.yaml` capability-matrix 统一给出(flat-artifact-kinds.md §5)。

## ⚠️ 绝不物化进 Hermes —— 这些动词在 Hermes 是【原生】

这些命令是**外部手够到 Hermes 原生能力的假肢**(见 `docs/design/interaction-alignment.md` §4),**不对称**:

| 命令 | Hermes 那边对应的(原生) | 所以 |
|---|---|---|
| `/team` | 跟 orchestrator profile 对话本身就是拆+派 | Hermes 不需要 /team skill |
| `/work` | dispatcher 自动派 native worker(push) | Hermes 不需要 /work skill |
| `/learn` | Hermes 原生学习闭环(直接写自己记忆) | reflux 纯手侧,Hermes 不需要 |
| `/brain` | Hermes **是脑本身**,不需要"理解脑"的手册 | handbook 纯手侧,Hermes 不需要 |

**三处一致焊在哪**:不是"把命令物化进 Hermes",而是 **命令底层都打 brain-mcp,而 brain-mcp 薄复用原生**
(`team_surface` = 同一份 roster 描述;`work_signal`/`team_commit` reuse 原生公开 `decompose_task`/`kanban_db`)。
ADR 0033:去掉了对 `kanban_decompose` 私有 prompt 的复刻(路由面=描述,ADR 0016);CI `brain-mcp/selftest_hermes_contract.py`
守残留 kanban_db 契约面(漂了即红)。Hermes chat = Hermes CLI(同脑),一致免费。
