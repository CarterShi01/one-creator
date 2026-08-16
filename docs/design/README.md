---
doc: design-index
title: "OC 设计文档 — 系统现状的单一真相源"
status: current
last_reconciled: "2026-08-16"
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

## 七问

系统按**问题**切成七根枝干，不按抽象名词切。判据是：一个事实回答下面哪个问题。
如果它同时回答两个，说明这个事实被切碎了，回去看代码归属。

| 枝干 | 回答的问题 | 主要代码 |
|---|---|---|
| [`1-citizens/`](1-citizens/) | 系统里有哪些一级公民，各自是什么、怎么活 | `domain/` `workitem/` `project/` `goal/` `team/` … |
| [`2-interfaces/`](2-interfaces/) | 业务语义怎么编译成机器可调用面与 agent 身份 | `brain-mcp/` `agent-profile/` |
| [`3-surfaces/`](3-surfaces/) | 人与 agent 怎么触达系统 | `cockpit/` `runner/` |
| [`4-distribution/`](4-distribution/) | 这些面怎么装到各个 agent 生态里去 | `distribution/` `external/` |
| [`5-storage/`](5-storage/) | 真相住在哪、由谁保管、怎么恢复 | `storage/` |
| [`6-infra/`](6-infra/) | 系统跑在什么之上 | `infra/` |
| [`7-selfcheck/`](7-selfcheck/) | 系统怎么知道自己没坏、谁来管它 | `e2e/` 各 `*-ops/` |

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
### 1-citizens/ — 系统里有哪些一级公民,各自是什么、怎么活

| 文件 | 摘要 |
|---|---|
| [`1-citizens/citizens.md`](1-citizens/citizens.md) | 九个一级公民各自拥有一类业务事实。每个公民用两种方式之一声明自己：typed Manager 或 domain.yaml；两者都编译成同一份 DomainSurface，成为系统里唯一的对外面。 |
| &nbsp;&nbsp;↳ [`1-citizens/bodies.md`](1-citizens/bodies.md) | 三个公民拥有的是无界正文而非结构化字段，所以用 domain.yaml 声明而非 typed Manager。Memory 管系统的长期事实，Notebook 管个人知识库，Desk 管 principal 私有文件树。 |
| &nbsp;&nbsp;↳ [`1-citizens/project-goal-intent.md`](1-citizens/project-goal-intent.md) | 三个公民回答工作之前的三个问题。Goal 持注意力配额与终点，Project 持工作线与成员边界，Project Intent 持项目内部的规范图；三者都不持完成态。 |
| &nbsp;&nbsp;↳ [`1-citizens/team.md`](1-citizens/team.md) | Team 声明角色与它们的装备，用带优先级的 selector 把资源匹配给角色。它回答谁来做，不拥有任何工作事实，也不知道自己会被装到哪只手上。 |
| &nbsp;&nbsp;↳ [`1-citizens/workitem.md`](1-citizens/workitem.md) | WorkItem 是「这件事做完了没有」的唯一答案所在：它持目标与验收，用只增不改的台账记过程，用卡片图拆执行，由不绑定具体手的 Runner 领租约执行。 |

### 2-interfaces/ — 业务语义怎么编译成机器可调用面与 Agent 身份

| 文件 | 摘要 |
|---|---|
| [`2-interfaces/interfaces.md`](2-interfaces/interfaces.md) | 同一份 DomainSurface 被两个模块平级地编译成两样东西：Brain MCP 出机器可调用的工具面，Agent Profile 出 agent 的身份面。两者互不经过对方，都不许把执行细节掺进来。 |
| &nbsp;&nbsp;↳ [`2-interfaces/boundaries.md`](2-interfaces/boundaries.md) | 七道横切闸各守一个问题，每道恰好一个实现。「一条规则一份实现」不是洁癖：同一条规则抄两遍，抄错的那次代价是跨租户泄漏。 |
| &nbsp;&nbsp;↳ [`2-interfaces/context.md`](2-interfaces/context.md) | 每个宿主声明自己的 ContextProtocol，编译器按接收者与预算把它编成一份有界的 ContextPack。上下文没有全局表，也没有第二份正文——它永远是即时编译的产物。 |

### 3-surfaces/ — 人与 agent 怎么触达系统

| 文件 | 摘要 |
|---|---|
| [`3-surfaces/surfaces.md`](3-surfaces/surfaces.md) | 同一份业务真相有三个入口：座舱给人，命令面给交互中的手，Runner 给自动执行。三者共用同一个控制中心与同一套边界闸，各自只做自己那种接收者需要的裁剪。 |
| &nbsp;&nbsp;↳ [`3-surfaces/brain-command.md`](3-surfaces/brain-command.md) | /brain 持有关于系统本身的只读知识,回答定位/导航/落位三类问题并给出判断,永不改变系统状态;人专用。知识分拓扑判据(人写)、名词表(join 投影)、活读面(实时)三层,分界线是会不会漂。不新造真相源:结构事实由 brain-mcp join 现有制品成唯一一份只读投影,本机现实复用 distribution release manifest,活状态实时读 Brain。落点为 entrypoint requirements + application://self resource。 |
| &nbsp;&nbsp;↳ [`3-surfaces/progressive-disclosure.md`](3-surfaces/progressive-disclosure.md) | 一只手每次会话常驻的只有「能问什么」，不含任何答案。常驻成本随入口数增长而不是随能力数增长；给人看的状态走状态栏，一个字都不进 agent 的上下文。 |

### 4-distribution/ — 这些面怎么装到各个 Agent 生态里去

| 文件 | 摘要 |
|---|---|
| [`4-distribution/distribution.md`](4-distribution/distribution.md) | 六段流水线把两份与目标无关的发布物装到 Claude Code、Codex、Hermes 上。目标能力被逐项声明为原生、模拟或不支持，安装是带回滚的文件事务，未知文件永不触碰。 |

### 5-storage/ — 真相住在哪、由谁保管、怎么恢复

| 文件 | 摘要 |
|---|---|
| [`5-storage/storage.md`](5-storage/storage.md) | 一份 29 条的地址簿把每一份真相的物理位置、介质、托管角色与恢复策略统一声明出来。Storage 只管字节住哪，不懂任何业务语义；哪些位在正常运行时根本不该被读，也在同一份声明里。 |
| &nbsp;&nbsp;↳ [`5-storage/repos-and-homes.md`](5-storage/repos-and-homes.md) | 同一个项目的东西散落在四个物理落点，分法不是随意的：按分发面、敏感度、写入模型与恢复故障域切。只有前两个是真相，后两个随时可丢。 |

### 6-infra/ — 系统跑在什么之上

| 文件 | 摘要 |
|---|---|
| [`6-infra/infra.md`](6-infra/infra.md) | 机器、组件、手三张声明表描述系统跑在什么之上；断言与规程是独立的一级对象，所以一个东西可以挂多条检查，而「没人看着」的表达是没有断言。关系全部从声明派生，一处也不手抄。 |

### 7-selfcheck/ — 系统怎么知道自己没坏、谁来管它

| 文件 | 摘要 |
|---|---|
| [`7-selfcheck/selfcheck.md`](7-selfcheck/selfcheck.md) | 一条主线贯穿五档验证：声明与现实一旦对不上就编译失败。生成物带漂移门、每个模块带离线红绿例、端到端分三层、文档标准与注释纪律同样由机器守。默认档位不花钱。 |
| &nbsp;&nbsp;↳ [`7-selfcheck/learning.md`](7-selfcheck/learning.md) | 一次工作结束时学到的东西经同一个入口分流：项目记忆、项目资料或团队候选。用量是中性事件写进台账，只统一读面、不复制真相。两者都要求显式，不做自动沉淀。 |
<!-- DOC-INDEX:END -->

## 命根子

- **活代码锚点**：每篇挂 ≥3 个仓根相对的 `路径:行号`，CI 解析。挂不住锚点的章节没有地面真相。
- **一篇 canon 一根枝**：枝干归属由目录决定，章节不能自称属于别处。
- **预算只降不升**：新增一篇必须合并或删除一篇。

漂移的设计文档比没有更糟——它给的是假信心。以上三条由 `project/documents/ops/validate-adr.py` 守。
