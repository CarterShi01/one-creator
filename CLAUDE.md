# One-Creator — 工作原则(每次会话第一道门)

One-creator 是**超级个体的上下文操作系统**(一人公司只是它的一个场景):自己不造轮子、不具体执行,
只在协议三角(AG-UI/MCP/A2A)上做一层薄 glue,把接入与手(Cockpit/CLI/Hermes/Claude Code/Codex)、
Brain MCP 控制中心、业务一级公民与 Storage Custody 缝成一个可替换的整体。

Hermes 只有两个系统身份:① 与 Claude Code/Codex 平级的执行 Hand；② 承接 Gateway、外部事件、
cron 与临时 Agent Run 的常驻 Provider。它不是 Brain、Card/DAG/Kanban authority 或 OC 数据之家。
Card/DAG 归 Backlog，lease/run event 归 `oc.db`；所有业务写经 Brain MCP 与领域公开面。

## 使命
One-Creator 是**超级个体的上下文操作系统**。

第一性:AI 会把单点问题、专精人才**完全稀释**——任何"专精"都能被 agent 按需复现,当专家不再是护城河。
唯一没被稀释的轴,是**在人与 agent 协作的每一道边界上管理上下文**的能力。故本质一句话:
**一切最终落在上下文管理。**

超级个体的上下文无界膨胀,而它必须同时喂给两个吸收力有限的接收者,**两种分辨率**:
- **人**:带宽固定,要"少"——压到 exception-first、一眼可决。
- **agent**:给太多会在海量信息里**捞不到最核心的意图、被淹没**,给太少会跑偏——要**意图保真**,
  裁到核心意图最显著、恰好不失真。

同一个操作(把上下文裁到匹配接收者的吸收上限、且意图最显著),两种目标分辨率。整个 OC = 一台
**上下文编译器**:给定接收者(人 or agent)+ 任务,编译出恰好保真、恰好不淹的上下文;
cockpit / gate / projection / 记忆分层都是它的部件。

**放大的新定义 = 降低边界熵。** 算力/agent 廉价充裕后,瓶颈从"能不能做完"移到"人机边界上的熵";
压住这道熵,有效带宽才在别人溺水时还涨。故放大 ⊂ 上下文管理,不再是"多开手";复利仍在,
但复利的是**被管理好的上下文**。

**不锁死** 不变:思维资产可移植、执行层随时可换。

**创业只是一个输入场景**(原 OPC):按"一切皆项目"(ADR-0065),它与个人成长、笔记、日常平级,
都是同一台编译器的不同输入。顶层是超级个体本身,OPC 降为子项。

## 总纲:glue-only
能用开源就极大限度复用,自己只写让流程跑通的 glue;任何"自研一个模块"的冲动,
先停下来找开源件,万不得已才造轮子。

## Contexture —— 通用层的去处

glue-only 的推论:**通用的那层 glue 不留在 OC。**
[Contexture](https://github.com/CarterShi01/Contexture) 是正在长的底层框架——声明 → IR →
按接收者投影;role 是类,context 是类成员,渐进披露与分发是编译步骤。
**OC 是它的第一个应用方,依赖方向单向,而今天这个依赖是 0** ——不要 import,也不要为它改造现状。

日常只有两条纪律:

- 做完一件事,若某个机制**与业务无关**(它不认识 workitem/project/hermes 这些词),
  把**规范沉淀过去,不搬代码**:写进 Contexture 仓,OC 这边照旧跑。
- **两个调用方规则**:只有一个调用方需要的东西,留在那个调用方里,不进 Contexture——
  只服务过一个应用的框架,会把这个应用的偶然选择固化成 API。

真依赖要等迁移标准:内核 v0.1 + 一致性测试 + 被第二个形态验证过。
到那天第一条迁的缝是 `team/resolver.py`(stdlib-only,业务无关性肉眼可验),不是 `domain/`。
设计与调研见 [`docs/briefs/context-kernel-framework.md`](docs/briefs/context-kernel-framework.md)。


## 项目里有哪些文档,各是什么(exposure: documented)

这几个目录**不会自动进你的上下文**——知道它们存在、要用时自己去读:

| 目录 | 装什么 | 什么时候读 |
|---|---|---|
| `docs/design/` | **系统现在怎么设计的**(当前状态唯一真相源) | 想知道某一面现在什么样 → 先读这里,别去翻 ADR |
| `docs/adr/` | 一次决策的不可变增量(append-only);被取代的在 `archive/` | 只在明确问"当年为什么这么定"时翻 |
| `docs/briefs/` | **提案与实施计划**(还没落地的形态住这里) | 想知道某件事打算怎么做 |
| `docs/research/` | 调研快照与设计深挖(**无权威**,带去锚定 banner) | 想看怎么调研出来的 |
| `docs/product/` | PRD(产品真相的根) | 想知道"为谁解决什么问题" |
| `docs/handoff/` | 跨机交接单 | 见 [`team/core/skills/oc-cross-machine.md`](team/core/skills/oc-cross-machine.md) |

**ADR 是 diff,设计文档是积分。** 推理现状从 `docs/design/` 出发,不从 ADR 堆出发——
把几十篇 ADR 当 live 约束会锚定你去捍卫旧架构。

`docs/design/` 是一棵**按数据流分层的树**,一级目录对应一根枝干,不按抽象名词切,读法是
**[`README.md`](docs/design/README.md) → 认一层 → 读那一枝的 canon 篇 → 需要才下钻**;
常驻成本 O(层数) 而非 O(章节数)。不认识的词查 [`glossary.md`](docs/design/glossary.md)。

| 枝干 | 回答什么 |
|---|---|
| `0-founder/` | 创始人物理世界的信息与状态,系统只记录不推理 |
| `1-storage/` | 真相住在哪、由谁保管、怎么恢复 |
| `2-citizens/` | 有哪些一级公民,各自是什么、怎么活 |
| `3-control/` | 业务语义怎么编译成机器可调用面与 agent 身份 |
| `4-distribution/` | 这些面怎么装到各 agent 生态里 |
| `5-surfaces/` | 人与 agent 怎么触达系统 |
| `6-infra/` | 系统跑在什么之上 |
| `7-selfcheck/` | 系统怎么知道自己没坏、谁来管它 |

**写设计文档三条硬约束**(CI 守,`project/documents/ops/validate-adr.py`):
① **只写终态** —— 不写决策史、不写某个部件什么时候被拿掉、不写日期与 ADR 编号;
② **挂活代码锚点** —— 每篇 ≥3 个仓根相对 `path:line`,挂不住的章节没有地面真相,该删;
③ **预算只降不升** —— 新增一篇必须合并或删除一篇。
**不是现状的东西一律进 `docs/briefs/`。**

## 详情按需读(2026-08-11:退出 skill 机制,降为普通文档)

本文件只留**每个会话都为真**的内容(使命/glue-only)。以下四段原是常驻段,2026-08-07 曾搬成
tier:0 skill 自动注入每只手;因触发条件近乎恒为真(「按需」是幻觉,正文照样全量进上下文,
还多付一次 tool call),**2026-08-11 从 `team/core/catalog.yaml` 摘除,不再注入任何手**。
正文原样留在仓里,当普通文档按需 Read(设计见 [`docs/design/5-surfaces/progressive-disclosure.md`](docs/design/5-surfaces/progressive-disclosure.md)):

- 碰 WorkItem / Card / Hermes Task / Brain MCP / Cockpit / 执行层架构 → 读 [`team/core/skills/oc-execution-model.md`](team/core/skills/oc-execution-model.md)(原 §WorkItem × Hermes 执行,ADR 0081/0097)
- 要往 memory 写东西、或 auto memory 提醒"要不要记住" → 读 [`team/core/skills/oc-memory-tiering.md`](team/core/skills/oc-memory-tiering.md)(原 §记忆分层)
- 碰多用户 / 身份隔离 / profile vs workspace / team infra 归属 → 读 [`team/core/skills/oc-user-dimension.md`](team/core/skills/oc-user-dimension.md)(原 §多项目组织 + §用户维度)
- 设计在一台机、执行在另一台机,或要读写 `docs/handoff/` → 读 [`team/core/skills/oc-cross-machine.md`](team/core/skills/oc-cross-machine.md)(原 §跨机协作 + §交接槽)
