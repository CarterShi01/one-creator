---
doc: design-index
title: "OC 设计文档 — 系统现状的单一真相源"
status: current
last_reconciled: "2026-08-17"
---

# OC 设计文档

**这里是系统现在怎么设计、怎么实现的唯一真相源。** 想知道系统某一面现在什么样，读这里。

写给一个**完全不懂 OC 的人**：读本页 + 任意一根枝干，你应当能说出那一枝解决什么问题、
由哪些代码实现。读不懂是文档的缺陷，不是你的。

不认识的词查 [`glossary.md`](glossary.md)。

## OC 是什么

一台**上下文编译器**。

超级个体手上的上下文会无界膨胀，而它必须同时喂给两个吸收力有限的接收者：**人**的带宽固定，
要少到能一眼决策；**agent** 给多了会在信息里捞不到真正的意图、给少了会跑偏，要恰好保真。
同一个动作——把上下文裁到匹配接收者、且意图最显著——两种目标分辨率。

系统本身是一层薄胶水：把可替换的执行手、控制中心、业务公民和存储托管缝成一个整体，
任何一层都能换掉。

## 数据流

系统按**数据实际流过的顺序**切成八根枝干，不按抽象名词切：创始人的物理世界是系统之外的
输入，真相从存储起，经公民持有事实，经接口编译成可调用面，经分发装进各 agent 生态，
最终在触达面被人与 agent 用到；基础设施与自省横切全程。目录编号就是这条流的顺序，
从 0（源头）到 5（最上层）。

一个事实归哪一枝，看**实现它的代码住哪个目录**——枝干与仓根一级目录一一对应，归属因此是
可核验的事实，不是主观判断。

```text
5-surfaces    触达面    人与 agent 从这进来           cockpit · runner · distribution/entrypoints
     ▲
4-distribution 分发     面被装进各 agent 生态         distribution · external
     ▲
3-control     控制      语义 → 可调用面 + agent 身份   brain-mcp · agent-profile · architecture
     ▲
2-citizens    公民      谁拥有业务事实                domain · workitem · project · goal
     ▲                                              project-intent · team · memory · notebook · desk
1-storage     存储      真相住在哪                    storage
     ▲
0-founder     源头      创始人物理世界的声明，系统只读它  founder-ambient

横切：6-infra（跑在什么之上）· 7-selfcheck（怎么知道自己没坏）
```

| 枝干 | 回答的问题 | 主要代码 |
|---|---|---|
| [`0-founder/`](0-founder/) | 创始人物理世界的信息与状态，系统只记录不推理 | `founder-ambient/` |
| [`1-storage/`](1-storage/) | 真相住在哪、由谁保管、怎么恢复 | `storage/` |
| [`2-citizens/`](2-citizens/) | 系统里有哪些一级公民，各自是什么、怎么活 | `domain/` `workitem/` `project/` `goal/` `team/` … |
| [`3-control/`](3-control/) | 业务语义怎么编译成机器可调用面与 agent 身份 | `brain-mcp/` `agent-profile/` `architecture/` |
| [`4-distribution/`](4-distribution/) | 这些面怎么装到各个 agent 生态里去 | `distribution/` `external/` |
| [`5-surfaces/`](5-surfaces/) | 人与 agent 怎么触达系统 | `cockpit/` `runner/` |
| [`6-infra/`](6-infra/) | 系统跑在什么之上 | `infra/` |
| [`7-selfcheck/`](7-selfcheck/) | 系统怎么知道自己没坏、谁来管它 | `e2e/` `tools/` |

**怎么读：** 本页 → 认一根枝 → 读那一枝的 canon 篇 → 需要细节再下钻。
不需要读完全部——树的存在就是为了让你不必。

## 三份工件，别混

| 工件 | 答什么 | 生命周期 |
|---|---|---|
| **代码** | 系统**实际**怎么跑 | 运行态 |
| **设计文档**（本目录） | 系统**现在**怎么设计的、由哪些代码实现 | 持续编辑，永远最新 |
| **ADR**（[`../adr/`](../adr/)） | **当时**为什么这么决定 | 定稿不改，按需考古 |

**不要从 ADR 推理现状。** 一堆决策增量拼不出连贯的当前状态，还会拽着你去捍卫已经不成立的
旧结论。现状只在本目录。被取代的 ADR 住 [`../adr/archive/`](../adr/archive/)。

**设计文档只写终态。** 不写决策史、不写某个部件什么时候被拿掉、不写日期与 ADR 编号——
当作系统一直就是现在这样。同一条规矩早已适用于代码注释。

**提案不住这里。** 还没落地的形态住 [`../briefs/`](../briefs/)。本目录里的每一句都是现状。

## 章节

<!-- DOC-INDEX:START (auto, gen-design-index.py) -->
### 0-founder/ — 创始人物理世界的信息与状态,系统只记录、不推理

| 文件 | 摘要 |
|---|---|
| [`0-founder/founder-ambient.md`](0-founder/founder-ambient.md) | founder-ambient/ 是创始人物理世界的纯记录，不判断、不推理、不下结论；数据层没有写口、没有 schema、没有采集管线，推理只允许发生在消费它的角色那一层。 |

### 1-storage/ — 真相住在哪、由谁保管、怎么恢复

| 文件 | 摘要 |
|---|---|
| [`1-storage/storage.md`](1-storage/storage.md) | 一份 29 条的地址簿把每一份真相的物理位置、介质、托管角色与恢复策略统一声明出来。Storage 只管字节住哪，不懂任何业务语义；哪些位在正常运行时根本不该被读，也在同一份声明里。 |
| &nbsp;&nbsp;↳ [`1-storage/repos-and-homes.md`](1-storage/repos-and-homes.md) | 同一个项目的东西散落在四个物理落点，分法不是随意的：按分发面、敏感度、写入模型与恢复故障域切。只有前两个是真相，后两个随时可丢。 |

### 2-citizens/ — 系统里有哪些一级公民,各自是什么、怎么活

| 文件 | 摘要 |
|---|---|
| [`2-citizens/citizens.md`](2-citizens/citizens.md) | 九个一级公民各自拥有一类业务事实。每个公民用两种方式之一声明自己：typed Manager 或 domain.yaml；两者都编译成同一份 DomainSurface，成为系统里唯一的对外面。 |
| &nbsp;&nbsp;↳ [`2-citizens/desk.md`](2-citizens/desk.md) | Desk 是每个 principal 私有的文件树，五个操作全部只要求认证身份，删除做成 trash/restore 两段式，是三个正文所有者里唯一不需要额外确认的一个。 |
| &nbsp;&nbsp;↳ [`2-citizens/domain-surface.md`](2-citizens/domain-surface.md) | domain/compiler/ 四步把每个公民的声明编译成同一份 DomainSurfaceCatalog：discover 找声明不导入消费者模块，reflect 把 Manager 装饰器或 domain.yaml 反射成结构，catalog 做跨公民闭包检查（比如每个 storage:// 引用必须是真实声明的存储位），serialize 出确定性字节。 |
| &nbsp;&nbsp;↳ [`2-citizens/goal.md`](2-citizens/goal.md) | Goal 是两张形态相反的表：永不结束的领域持配额与健康标准，有终点的目标持期限与成功判据；配额和状态字段只有人手改，因为诊断这条线的 agent 不能同时是被考核的对象。 |
| &nbsp;&nbsp;↳ [`2-citizens/memory.md`](2-citizens/memory.md) | Memory 拥有系统的长期事实，横跨项目记忆、全局记忆、单期正文与学习回流台账四个存储位；写口按影响范围分两档 approval，只有写进长期记忆的那两个需要人确认。 |
| &nbsp;&nbsp;↳ [`2-citizens/notebook.md`](2-citizens/notebook.md) | Notebook 是唯一一个 truth 在系统之外的公民：系统只投递和按地址读取，不备份、不管它住哪、不管编辑器的会话状态。 |
| &nbsp;&nbsp;↳ [`2-citizens/project-intent.md`](2-citizens/project-intent.md) | Project Intent 是一个项目内部的规范图，不新增业务层级；12 个操作里 dream 和 ask-context 共用同一个纯推理核，只提议不落盘，把提议和写入分开让 agent 能放开想、写入仍须人确认。 |
| &nbsp;&nbsp;↳ [`2-citizens/project.md`](2-citizens/project.md) | Project 是一条持续工作线，给 WorkItem 提供归属并划定成员边界，并声明这条线带哪些项目维度的能力；归属单值必填、exposure 只能单向放开、组件名是闭集，都是为了不让配额、可见性与能力被一次顺手的写坏掉。 |
| &nbsp;&nbsp;↳ [`2-citizens/team.md`](2-citizens/team.md) | Team 声明角色与它们的装备，用带优先级的 selector 把资源匹配给角色。它回答谁来做，不拥有任何工作事实，也不知道自己会被装到哪只手上。 |
| &nbsp;&nbsp;↳ [`2-citizens/workitem.md`](2-citizens/workitem.md) | WorkItem 是「这件事做完了没有」的唯一答案所在：它持目标与验收，用只增不改的台账记过程，用卡片图拆执行，由不绑定具体手的 Runner 领租约执行。 |

### 3-control/ — 业务语义怎么编译成机器可调用面与 Agent 身份

| 文件 | 摘要 |
|---|---|
| [`3-control/brain-mcp.md`](3-control/brain-mcp.md) | Brain MCP 把 DomainSurface 编译成机器可调用面，按域组织不按技术分层，usecases/ 承担跨域写的次序，让各域仍然只懂自己的事。 |
| &nbsp;&nbsp;↳ [`3-control/agent-profile.md`](3-control/agent-profile.md) | Agent Profile 把 DomainSurface 的 operator 与 Team 的公开 API 编译成同一份与目标无关的发布物；System Profile 管公民本身，Business Role 管一条业务线上的活，两者不是一回事。 |
| &nbsp;&nbsp;↳ [`3-control/architecture.md`](3-control/architecture.md) | architecture/ 把六根功能轴与四类既有声明(轴本身、DomainSurface、语义卡、设计章 frontmatter)join 成一张只读图，只声明轴和分类边，其余全部推导；零写口是硬约束，写口会让它变成第二个真相源。 |
| &nbsp;&nbsp;↳ [`3-control/boundaries.md`](3-control/boundaries.md) | 七道横切闸各守一个问题，每道恰好一个实现。「一条规则一份实现」不是洁癖：同一条规则抄两遍，抄错的那次代价是跨租户泄漏。 |
| &nbsp;&nbsp;↳ [`3-control/context.md`](3-control/context.md) | 每个宿主声明自己的 ContextProtocol，编译器按接收者与预算把它编成一份有界的 ContextPack。上下文没有全局表，也没有第二份正文——它永远是即时编译的产物。 |

### 4-distribution/ — 这些面怎么装到各个 Agent 生态里去

| 文件 | 摘要 |
|---|---|
| [`4-distribution/distribution.md`](4-distribution/distribution.md) | 六段流水线把两份与目标无关的发布物装到 Claude Code、Codex、Hermes 上。目标能力被逐项声明为原生、模拟或不支持，安装是带回滚的文件事务，未知文件永不触碰，卸载读同一本账。 |
| &nbsp;&nbsp;↳ [`4-distribution/external.md`](4-distribution/external.md) | external/ 装预构建、只配置、不自己 build 的三方件，六个功能区按角色分（手·工具端点·推理路由·出站枢纽·入站连接器·知识库壳），分区判据是跟谁同生共死，不是谁写的——同一角色永远同一个区，具体实现随时可换。 |

### 5-surfaces/ — 人与 agent 怎么触达系统

| 文件 | 摘要 |
|---|---|
| [`5-surfaces/cockpit.md`](5-surfaces/cockpit.md) | 同一份业务真相有三个入口：座舱给人，命令面给交互中的手，Runner 给自动执行。三者共用同一个控制中心与同一套边界闸，各自只做自己那种接收者需要的裁剪；座舱本身是四个按受众分开的进程。 |
| &nbsp;&nbsp;↳ [`5-surfaces/brain-command.md`](5-surfaces/brain-command.md) | /brain 持有关于系统本身的只读知识,回答定位/导航/落位三类问题并给出判断,永不改变系统状态;人专用。知识分拓扑判据(人写)、名词表(join 投影)、活读面(实时)三层,分界线是会不会漂。不新造真相源:结构事实由 brain-mcp join 现有制品成唯一一份只读投影,本机现实复用 distribution release manifest,活状态实时读 Brain。落点为 entrypoint requirements + application://self resource。 |
| &nbsp;&nbsp;↳ [`5-surfaces/hand-agent.md`](5-surfaces/hand-agent.md) | 一只手在会话里的入口是十个命令，按方向切分：/ask /result 编译，/do /next 收敛；换一只手只需要加一个 Runner 驱动，因为手的痕迹在上游全被挡住了。 |
| &nbsp;&nbsp;↳ [`5-surfaces/progressive-disclosure.md`](5-surfaces/progressive-disclosure.md) | 一只手每次会话常驻的只有「能问什么」，不含任何答案。常驻成本随入口数增长而不是随能力数增长；给人看的状态走状态栏，一个字都不进 agent 的上下文。 |
| &nbsp;&nbsp;↳ [`5-surfaces/runner.md`](5-surfaces/runner.md) | Runner 是不绑定具体手、装完默认关闭的执行器；四条纪律各对应一类真实故障——只有 supervisor 领租约、每张卡一个隔离工作区、工具策略按卡下发、需要人点头时挂起可冷恢复。 |

### 6-infra/ — 系统跑在什么之上

| 文件 | 摘要 |
|---|---|
| [`6-infra/infra.md`](6-infra/infra.md) | 机器、组件、手三张声明表描述系统跑在什么之上；断言与规程是独立的一级对象，所以一个东西可以挂多条检查，而「没人看着」的表达是没有断言。关系全部从声明派生，一处也不手抄。 |
| &nbsp;&nbsp;↳ [`6-infra/activity.md`](6-infra/activity.md) | Infra 声明期望的席位，Activity 记录实测：谁在哪儿、在做什么，以及哪些目录有真实 agent 活动却还不是 OC 项目。陈旧一律读作 unknown，观测永不成为任何东西的权威。 |

### 7-selfcheck/ — 系统怎么知道自己没坏、谁来管它

| 文件 | 摘要 |
|---|---|
| [`7-selfcheck/selfcheck.md`](7-selfcheck/selfcheck.md) | 一条主线贯穿五档验证：声明与现实一旦对不上就编译失败。生成物带漂移门、每个模块带离线红绿例、端到端分三层、文档标准与注释纪律同样由机器守。默认档位不花钱。 |
| &nbsp;&nbsp;↳ [`7-selfcheck/e2e.md`](7-selfcheck/e2e.md) | e2e/ 从真实入口跑五个面，dry 模式全程免费、live 才调计量模型；三重成本门保证 claude -p 只在显式打开时才被调起，且高危动作在结构上够不到——mock 跑在无 remote 的一次性 demo repo 里。 |
| &nbsp;&nbsp;↳ [`7-selfcheck/learning.md`](7-selfcheck/learning.md) | 一次工作结束时学到的东西经同一个入口分流：项目记忆、项目资料或团队候选。用量是中性事件写进台账，只统一读面、不复制真相。两者都要求显式，不做自动沉淀。 |
| &nbsp;&nbsp;↳ [`7-selfcheck/tools.md`](7-selfcheck/tools.md) | tools/ 不是分类学，是生命周期的抽屉：CI 闸与它守的规则同寿，发布脚本与目标环境同寿，一次性迁移脚本在迁移完成后必须删除；这条退休规则现在没有任何机器守着，是本章能贡献的真东西。 |
<!-- DOC-INDEX:END -->

## 命根子

- **活代码锚点**：每篇挂 ≥3 个仓根相对的 `路径:行号`，CI 解析。挂不住锚点的章节没有地面真相。
- **一篇 canon 一根枝**：枝干归属由目录决定，章节不能自称属于别处。
- **预算只降不升**：新增一篇必须合并或删除一篇。

漂移的设计文档比没有更糟——它给的是假信心。以上三条由 `project/documents/ops/validate-adr.py` 守。
