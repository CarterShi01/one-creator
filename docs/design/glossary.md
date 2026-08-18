# 术语表

OC 专有名词的**唯一定义处**。各章节首次用到某个词时链到这里（`glossary.md#<锚点>`），
不在自己正文里重新定义一遍。

每条只答"是什么"，一到两句。展开归对应枝干的章节。

---

### 一级公民

系统里一个自己拥有业务事实、并把这些事实的读写操作公开出来的模块。判据是它向外发布了
一份 [DomainSurface](#domainsurface)；不是"有个目录"就算。当前有九个。详见
[`2-citizens/citizens.md`](2-citizens/citizens.md)。

### DomainSurface

一份从公民代码编译出来的、与调用方无关的公开面：它有哪些对象、哪些操作、哪些读面、谁来管。
编译产物是 `.gen/domain-surfaces.v2.json`，Brain 与 Agent Profile 各自读它。

### Manager

一个公民公开操作的实现类。方法上的装饰器（`@read` / `@write` / `@transition` / `@append` /
`@amend` / `@document`）声明这次操作改什么、怎么改、要不要人确认，编译器据此生成
[DomainSurface](#domainsurface)。

### truth

一个公民的事实存在什么介质里，以及它拥有什么、明确不拥有什么。取值是
`sqlite-store` / `file-tree` / `declaration-yaml` / `adapter-external` / `external-system` 之一。

### operator

负责一个公民的角色。它是系统侧的职责声明，不是执行这次调用的人或 agent。

### approval

一次操作在被执行前需要什么条件：`none`（读）、`authenticated-principal`（认证即可）、
`writer-has-workitem-scope`（写入者须持有该 [WorkItem](#workitem) 的作用域）、
`explicit-human-confirmation`（必须人明确确认）。

### WorkItem

一次完整业务改变的最小持久单元：有目标、有验收、有台账。它是"这件事做完了没有"的答案所在。

### Work Unit

一个 [WorkItem](#workitem) 在存储里对应的目录，装它这一期的上下文、产出与
[Backlog](#backlog)。

### Backlog

一个 [Work Unit](#work-unit) 里的 markdown 文件，装这次工作被拆成的卡片及其依赖关系。

### Project

一条持续的工作线。它给 [WorkItem](#workitem) 提供归属，并划定成员与可见性边界。

### Goal

一个有终点的业务目标。它是 [Project](#project) 的上游——回答"为什么要有这条工作线"。

### Project Intent

一个 [Project](#project) 内部的规范图：由若干节点和带类型的连边组成，表达这个项目内部
"什么该是什么样"。它不新增业务层级。

### Team

角色（Role）与它们的装备（Skill / Resource）的声明。它回答"谁来做"，不回答"做什么"。

### Hand

实际执行工作的 agent 运行时。Claude Code、Codex、Hermes 是平级的三只手，可替换。

### Brain MCP

把各公民的 [DomainSurface](#domainsurface) 绑定成真实可调用工具的控制中心。所有业务写入
都经过它。

### Agent Profile

从同一份 [DomainSurface](#domainsurface) 编译出的 agent 身份面：这个 agent 是谁、会什么、
需要哪些操作与读面。与 [Brain MCP](#brain-mcp) 平级，不经由它。

### Distribution

把 [Brain MCP](#brain-mcp) 与 [Agent Profile](#agent-profile) 的产物装到各个 agent 生态
（Claude Code、Codex、Cursor 等）里去的那一层。

### Cockpit

给人看的座舱：把系统状态压缩成人能一眼决策的摘要，并提供人发起动作的入口。

### Runner

不绑定具体 [Hand](#hand) 的执行器：它领取待办、在隔离的工作区里跑一只手、把结果写回。

### Agent Node

一个执行席位自报的在场，带 TTL 的观测行。缺行或过期都读作 **unknown**——
"没听到它说话"与"它没在干活"是两个不同的断言，只有后者能据以行动。
它不是 [Hand](#hand)：Hand 是声明出来的席位，Agent Node 是那个席位这一刻的观测。

### Candidate

有真实 agent 活动、却还没有 `.oc/project` 锚的工作目录 —— 存量工作进入 OC 的入口。
它是一次**差集**（观测到的目录 − 有锚的 − 人已拒绝的），每次重算，不是一张存起来的清单。

### Provider

常驻的外部能力提供方。Hermes 既是一只 [Hand](#hand)，也是提供 Gateway、cron 与会话延续的
Provider。

### Storage

统一托管所有真相物理位置的底座：谁存在哪、用什么介质、怎么备份与恢复。它不拥有业务语义。

### Storage Catalog

Storage 里的地址簿：每个逻辑存储位（如 `work.unit`、`project.memory`）对应的物理位置、
介质与恢复边界。

### principal

系统里的一个身份主体。数据按它做行级隔离。

### canon

一根枝干的单一真相源章节。每根枝干恰好一篇，值等于所在目录的枝干 id。
