# 信息、文件、记忆与知识

OC 中“材料”有多个去处，因为它们承担不同生命周期。最重要的规则是：**先判断归属和成熟度，再选择唯一写入位置；不要把同一正文复制到多个面。**

## 先用这张表

| 你手里的东西 | 应去哪里 | 为什么 |
| --- | --- | --- |
| 外部消息、链接、事件 | 信息 Inbox | 还需要富化、分诊和决定 |
| 随手保存的原始资料 | Notebook Source | 保留来源正文，尚未成为结论 |
| 个人未分类文件 | 知识 → 记忆 → 资料库 | 不属于具体 Project 的个人暂存 |
| 某个 Project 的短结论、约定、状态 | Project Memory | 后续同 Project Session 会复用 |
| 某个 Project 的正式产品/设计/决策/runbook | Project Documents 或 Project Git | 长期、可评审、用途明确 |
| 一张 Task 的输入、续做、发现、验收 | Task Context | 只服务该执行边界和下游交接 |
| 从 Task/资料中提炼的项目长期结论 | Project Knowledge candidate | 先候选、审核后晋级 |
| 跨项目可复用的方法、Role、Skill 或 Tool 改进 | Team draft | 需要治理与版本化，不直接改声明 |

## 信息分诊

“今天”或“消息”展示 Founder Communication 的持久 Signal/Inbox，而不是页面临时扫描其他模块猜消息。每条信息应显示来源、模式、关联对象和需要的动作。

个人操作“稍后处理、已读、恢复”只改变自己的 triage，不冒充源事件已解决。必须回源处理的 Signal 会带 source ref；处理后由 source resolution 更新状态。

Information Officer 的标准链路是：

1. 接收外部事件并建立 run identity；
2. 富化来源信息；
3. 判断是否需要动作、保存或丢弃；
4. 经受限 gateway 执行出站；
5. 形成 Outbox delivery receipt；
6. 需要长期保存时进入 Notebook/Memory/Knowledge 的明确落点。

## Notebook

Notebook 保存来源材料和可按需阅读的正文。索引只显示元数据，选择条目后才读取 body。来源暂不可达时显示 unavailable，不用旧 snapshot 冒充当前正文。

把 Notebook 内容变成 Project 结论时，创建带来源引用的 Knowledge candidate；不要直接复制一份没有 provenance 的正文。

## 记忆的三个工作视角

“知识 → 记忆”不是把三种材料变成一种语义，而是把同一 OpenViking 正文底座上的三个生命周期收进一个入口：

- **资料库**：原 Desk 文件树。用户可新建目录、上传、移动和回收，适合自由管理的个人材料。
- **长期记忆**：经过筛选、会影响以后做法的全局或 Project 材料，支持名称与语义检索。
- **任务记录**：按 Project → Root Task → Task → 文档下钻的执行证据；归档后仍可读，但不会自动成为长期事实。

共用 provider 只消除了重复存储接线，不会消除三者的 owner、授权、可信度和写入规则。

## 资料库（Desk）

资料库是 principal 级个人文件空间，不是 Project 仓库。支持目录、上传、按需读取、移动、回收和本次会话内恢复 receipt；稳定业务 ref 仍使用 `desk://`。

- 路径始终相对 Desk root，拒绝 `..` 或越界路径。
- 删除先进入可恢复回收流程，并用当前 etag 做并发保护。
- Project 文件夹名称不会自动获得 Project 语义。
- 二进制预览、大小和正文按需加载，目录列表不递归读取所有内容。

## Project Memory、Documents 与 Git

- **Memory**：简短、会改变以后做法的事实；不是文件柜。
- **Documents**：按产品、设计、决策、调研、runbook、reference 分类的长期材料。
- **Project Git**：与代码一起评审、分支、发布的文档。OC 只展示已确认 Workspace 和相对路径，不复制远端正文。

每个文种在策略中选择 `project-git` 或 OC-managed storage 之一。变更写入位置是治理动作，应展示迁移影响，不能只改一个前端开关。

## Task Context 与知识晋级

Task 完成时先保存执行发现和验收，不自动把所有输出污染长期记忆。只有经过判断、未来同项目确实会复用的结论才成为 Project Knowledge candidate。审核时检查：

- 结论是否仍成立；
- 来源 Task/Notebook 是否可追溯；
- 是否与现有知识重复或冲突；
- 应进入 Memory、Document、Resource 还是 Team draft。

## `/learn` 的正确定位

`/learn` 是人工策展快捷方式，不是“默认炼 Skill”。它先回顾当前 Session，再提出一个最小分流方案，等待确认后写入。一次性调试、已存在于代码的事实和不确定的全局偏好不应沉淀。

## 完成标准

- 同一事实只有一个正文 authority，其他位置只存引用或摘要。
- 用户能根据归属、成熟度和复用范围选择落点。
- 外部来源、处理动作和出站结果有完整 provenance/receipt。
- 刷新后正文与索引一致，来源不可达不显示为“没有内容”。

## 下一步

- **推荐**：沉淀完成后回到[“今天”](06-daily-loop.md)，确认原工作已收尾且没有遗留阻塞。
- 结论只影响当前 Project：留在 Memory/Document/Knowledge 生命周期，不创建 Team draft。
- 有跨 Project 复用证据且确实需要改变 Role、Skill 或 Tool：进入[团队能力与治理](12-team.md)。
