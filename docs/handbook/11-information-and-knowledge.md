# 信息、Project Resource 与 Notebook

OC 现在只有一套长期项目目录：Project Resource。原 Knowledge、Memory、Desk 和 Project Documents 的能力被合并到这棵树中，而不是被删除。Notebook 本次保持独立，因为它连接 Obsidian，强调用户主动阅读、思考和写下的原始材料。

## 先判断唯一落点

| 你手里的东西 | 唯一落点 |
| --- | --- |
| 外部消息、链接、事件 | Information Inbox，分诊后再决定 |
| 用户主动阅读和思考形成的笔记 | Notebook |
| 属于某个 Project 的资料、短结论、约定或附件 | `project://<slug>/context/resources/...` |
| 产品、设计、ADR、调研、runbook、reference | Project Resource 或 Project Git（按文种策略二选一） |
| Task 输入、续做、发现和验收 | `project://<slug>/work/tasks/<id>/context/...` |
| 从 Task 提炼的长期结论 | Project 提升候选，审核后进入长期文档 |
| 跨 Project 的方法或能力改进 | Team Resource draft |

同一正文只写一个 Authority；其他位置保存稳定引用或摘要。

## Project Resource

进入“空间 → 项目 → 资源”。根目录同时展示 notes、resources 和长期文档分类，像一套嵌套笔记目录：

- 新建目录；
- 写入或编辑文本；
- 上传并原样读取二进制；
- 语义搜索；
- 使用 etag 安全移动或更新；
- 回收并凭本次 receipt 恢复；
- 从 Task Context 按只读稳定引用进入。

原长期记忆会迁入 `resources/memory/`；原全局记忆与个人资料会进入专门的 `memory` Project。功能仍在，但不再出现独立 Memory/Desk 页面和 ref 体系。

## Notebook

Notebook 继续通过 Obsidian Vault 管理，Cockpit 提供两种入口：

- **笔记速览**：按需浏览索引和原始正文；
- **笔记管理**：由已授权外部 Agent 经公开 Notebook Role 整理，不在浏览器或 Core 中伪造第二个编辑器。

Notebook 与 Project Resource 的区分是来源和使用方式，不是文件后缀。需要让 Notebook 结论影响一个 Project 时，应带来源引用创建 Project 提升候选。

## Information 分诊

Information Officer 负责接收、富化、判断、行动与出站 receipt。个人“稍后处理、已读、恢复”只改变个人分诊状态，不冒充源事件已经解决。

需要长期保存时，明确选择 Notebook、某个 Project Resource 或 Team draft；不要复制到多个面。

## Task Context 与长期提升

Task 完成时先保存执行发现和验收。只有未来确实会复用、来源可追溯且与现有材料不冲突的内容，才进入 Project 提升审核。Task Context 物理上属于 Project 树，但普通 Resource 写入不能绕过 Task 的协作规则。

## `/learn`

`/learn` 是人工策展快捷方式。它回顾当前 Session，提出一个最小落点并等待确认；Project 结论追加到 Project Resource，Notebook 保持来源型材料，跨项目能力进入 Team Resource draft。

## 完成标准

- 原记忆中心的追加、检索、Task 记录、二进制、目录和恢复能力没有丢失；
- Project 与 Resource 使用同一套树形界面和稳定 `project://` 引用；
- Notebook 的 Obsidian 接线和主动阅读体验不变；
- 来源不可达显示为不可达，不显示成空；
- 同一正文没有平行副本。

## 下一步

- **推荐**：沉淀完成后回到[每天从“今天”开始](06-daily-loop.md)。
- 要改变跨项目能力：进入[团队能力与治理](12-team.md)。
