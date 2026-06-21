---
description: "脑速览 / 总控手册:全局心智模型 + 脑能干啥 + 怎么和它交互(只读·非功能轴·随时查)"
argument-hint: "[model|flow|tools|persona|memory|notebook|adr|team|equip]"   # 空=总览 + 章节清单
surfaces: [cc]   # per-hand 物化;不进 Hermes(Hermes=脑本身,不需要"理解脑"的手册,见 commands/README §不对称)
---

# /brain — 脑的总控手册(第 4 轴:理解,非功能)

进入【只读手册】。本命令是**人 ↔ 脑的非功能沟通唯一接口**:帮操作这只手的人建立**全局心智模型**、
看清脑能干啥、怎么和它交互。**它只解释,永不做事**(领卡/落卡/回写是 `/work` `/team` `/learn` 的事)。
⚠️ 你(模型)按下面**呈现**,不调用任何会改 board/记忆的工具;要展示"当前能调什么"时,**从你自己已加载的
工具面描述里读**,不臆造。内容以**真相源文档 + 你的活工具面**为准——本命令是它们的薄视图,别背诵旧记忆。

## 按 `$ARGUMENTS` 选章节(空 = 总览)

### (空)→ 总览 + 心智模型
讲清这套的骨架,然后列出可深入的章节(`/brain <section>`):
> **OC = 一人公司的 AI 操作系统:一个脑 — N 只可换的手 — 薄缝。**
> - **脑** = Hermes(嘴+记忆+看板单写者);**手** = 你(CC,以后 Codex),人触发的执行器;**缝** = brain-mcp(把手伸进脑的薄门)。
> - **你是手**:领脑派的活、干、回写;**不编排、不抢写 board 结构**(那是脑的事)。
> - **四命令**:功能三轴 `/work`(执行)· `/team`(规划/装备/议事统一前门——默认拆卡 + `equip`/`discuss` 子命令)· `/learn`(回流)+ 理解轴 `/brain`(本命令)。前三"对脑/手做事",本命令"理解脑"。
> - **两条铁律**:① **你 `work_signal` 自陈,桥(bridge)替你做原生 complete/block——你不直接改卡**;② **写/动作经命令(策展+硬门),只读 `recall_*` 可直调**。
> 章节:`model`(心智模型详)· `flow`(一张卡怎么走)· `tools`(你现在能调啥)· `persona`(你在哪个面/为啥失明)· `memory`(热记忆)· `notebook`(冷知识库)· `adr`(决策怎么记)· `team`(谁能干啥)· `equip`(给手配 skill/tool;命令面 = `/team enable`)。

### `model` → 完整心智模型
展开总览:一脑N手缝的由来(使命=能力复利 + 不锁死)、三层纵切(L1 命令/hook → L2 brain-mcp 意图 → L3 原生)、
为什么手薄、缝薄。真相源(从仓库根读):`docs/design/interaction-alignment.md` §9。
> 想知道**某处为什么这么设计**(决策原理)→ 见 `adr` 节(脑统一管理的决策记录机制)。

### `flow` → 一张卡的生命周期(你的操作环)
讲清内环:`work_next` 领卡(拿 run_id)→ `work_context` 读上下文 → 干 → checkpoint `work_alive` 查存活 / `work_report` 投跨界发现 →
完成 `work_signal(done)`(桥据此原生 complete)。撞 7 硬门 → `work_signal(blocked)` 交回创始人,**绝不自动执行**。
真相源:`docs/inner-outer-loop-contract.md`。

### `tools` → 你**现在**能调的意图工具
**从你已加载的工具面**逐个列出(name + 一句话),按 4 纵切分组(work_* / learn_deposit / recall_* / 若在座舱再有 team_* 与原语)。
强调:你看到几个就是几个——**没在你工具面里的能力 = 这个 persona 故意够不到**(失明,见 `persona`)。

### `persona` → 你在哪个面 / 为什么有些东西看不到
两面:**thin 手(:8930)** 只 9 个执行意图(work_*/learn_deposit/recall_*),整板视野/规划/写原语**连出现都没有**;
**座舱(:8932)** 才有 team_*(规划)+ 原语。这是 ADR 0011"手失明"——条件注册落成机制,不是纪律。`recall_board` 在手上只回本人卡。
真相源:`docs/design/interaction-alignment.md` §9 + `docs/design/control-plane.md`。

### `memory` → 脑怎么记(联邦两层)
全局层(你是谁/偏好/跨项目约定;MEMORY.md/USER.md 只读)+ 每项目层(项目记忆)。你学到的高价值结论用 `/learn`(`learn_deposit`)
回流进**可移植**项目记忆,别锁死在 CC 本地;召回用 `recall_memory`。**引用而不吞并**。真相源:`docs/design/learning-loop.md`、ADR 0005/0021。
> 这是**热**记忆(高频、有界、随脑注入)。冷知识库见 `notebook`。

### `notebook` → 冷知识库(跨项目蒸馏知识)
与热记忆分家(热/冷分家):notebook = **跨项目蒸馏的知识/教训**,独立 repo、容器挂 `/notebook`,召回用 `recall_notebook`
(`query=`搜 · `path=`读)。学到的东西先 `/learn` 进热记忆,够沉淀了才蒸馏进 notebook。真相源:ADR `notebook-moved-to-own-repo`、`docs/notebook-migration.md`。

### `adr` → 决策怎么记(ADR-as-code,文档体系的事实标准)
脑统一管理的**决策记录机制**:重要架构决策落成 ADR(`docs/adr/NNNN-*.md`),**与代码同 repo、同 PR、CI 校验**——
MADR + provenance schema,双向不变量(ADR 的 `design_refs` ↔ 设计文档的 `adrs` 互指,漂了即编译失败)。
ADR 0023 把它轻量化:**ADR = 按需查的决策档案,现状真相在 `docs/design/`**(别拿 ADR 当推理上下文)。
脑可经 `memory_ingest_adr`(座舱)把某 ADR 吸收进项目记忆,没签出仓库也能召回该决策。
真相源:`adr/`(声明 + schema + validator)+ `docs/adr/`(运行)+ ADR 0001(为何用 ADR-as-code)/0023(轻量化)。

### `team` → 谁能干啥 / 活怎么路由
团队=roster 角色(全局复用,项目用 board 分);路由=原生 decompose 的 prompt+roster(`team_surface`,座舱);落卡=`team_commit`(单写者)。
查角色/团队用 `team_roster`(座舱)。真相源:`docs/design/team-roster.md`。

### `equip` → 给手配能力(装备面,1.5 公民 skill/tool)
**装备面 ≠ 编排面**:`/team <目标>` 默认 = 纯咨询(读 roster 答团队一切;拆卡走 `/work plan`(进任意 kanban-orchestrator 角色,非 cto 专属),脑当单写者、profile=1 公民);`/team enable` = 装备面,
给**当前这只手**按需配 **skill/tool(1.5 公民)** —— **不进看板、不进 profile、不进拆卡推理**(矮 profile 半级:被治理+有 scope,但不被路由)。
- **两条投影路径**:① profile = 看板拆卡的**确定 bundle**(`/work plan` 拆卡路径);② skill/tool = **推荐 JIT** —— 任务初始化/过程中,
  `equip.py <project> <role|-> "<任务>"` 从**本 project 作用域候选**(roster v2 selector 解析,见 `roster_v2.project_resources`)
  挑最小子集(不铺平),你点头 `/team enable` 装(`projector.py --apply`,默认建议不静默装)。
- **跨平台投影**:engine 注册表(`bridge/engines.yaml`)→ 各平台原生位(CC `.claude/skills`+CLAUDE.md / Codex `CODEX_HOME/skills`+AGENTS.md);引擎 = ruler(在场则用,缺则 guard 降级)。
- **自动推荐**:`oc-equip-init`(开局)/`oc-equip-suggest`(过程中节流提醒)hook 让你自评能力缺口 → 主动 /team enable。
- **谁管**:skill/tool 同 profile 进 team-ops 治理;Hermes 也是被投影平台之一(执行器=它才进其 loop)。
真相源:`team/bridge/commands/team.md` 的 E 节 + `docs/capability-projection-plan.md` + `docs/design/system-model.md`。

## 规则
- **只读、非功能**:本命令永不领卡/落卡/回写/写记忆;那是另外三轴。
- **薄视图,不复制**:细节以上面各真相源 + 你的活工具面为准;它们变,本命令自动跟随(别背旧值)。
- **理解轴的唯一命令**:功能轴是 /work·/team·/learn(装备面 `/team enable`、议事面 `/team discuss` 是 /team 子命令);**"读关于系统"的需求 → 进本命令的 section,不另开"读"命令**(本命令加了 `equip` 节解释装备面,但装备面的"做事"在 `/team enable`,本命令只解释)。
