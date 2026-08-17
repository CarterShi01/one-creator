---
doc: design
title: "founder-ambient — 创始人的数字孪生"
status: current
canon: founder
owns: [founder-ambient]
summary: "founder-ambient/ 是创始人物理世界的纯记录，不判断、不推理、不下结论；数据层没有写口、没有 schema、没有采集管线，推理只允许发生在消费它的角色那一层。"
acceptance_questions:
  - "founder-ambient 记录什么，不记录什么？"
  - "ambient 和 notebook 的边界在哪，为什么不能混？"
  - "谁读这份记录、在哪一层做判断？"
  - "为什么它不归属存储、公民、控制、分发、触达任何一层？"
  - "它为什么故意做得这么简单，没有 schema 和采集管线？"
last_reconciled: "2026-08-17"
---

# founder-ambient

## 它是什么

创始人的**数字孪生**——忠实记录创始人物理世界的信息与状态。**它只记录，不判断、
不推理、不下结论。** 像一面镜子或一份档案，不是分析师。

## 在数据流里的位置

它不归属任何一层。[Storage](../glossary.md#storage)、[一级公民](../glossary.md#一级公民)、
[Brain MCP](../glossary.md#brain-mcp)（见 [`brain-mcp.md`](../3-control/brain-mcp.md)）、
[Distribution](../glossary.md#distribution)、[Cockpit](../glossary.md#cockpit)
回答的都是"系统怎么处理业务事实"；founder-ambient
回答的是完全不同的问题——**创始人本人是谁、有什么、身处什么环境**，这是系统之外的输入，
不是系统运转产生的事实。编号 `0` 表达这一点：它在数据流的起点之下，是被读的源头，
不是被编译的一层。

## 它拥有什么

五类创始人信息：人设、工作/系统构建环境、人际关系、投资/财务、其它。字段见
[`ambient.md`](../../../founder-ambient/ambient.md) 模板——全是"填事实"，没有
"下结论"的位置。同一套声明式机制还记录 OC 系统本身的物理世界（机器、角色、安全区、
服务落点），孪生主体不同、消费者也不同，但同样只记录不推理。

**它不拥有**：任何判断、推理、结论或建议。任何"基于 ambient 的分析/规划/建议"都是
**消费者**（读 ambient 的角色）的职能，不写回 ambient——类比体检报告上的原始数值，
诊断是医生的事，不会被写回数值表。

## ambient ≠ notebook，别混

[Notebook](../2-citizens/notebook.md) = **思想**：主观、判断、推理过程、结论（人*怎么想*）。
ambient = **事实记录**：客观、纯数据、镜像现实（世界*是什么*）。两者都是"正文"，
但一个装判断、一个装事实，混在一起会让下游分不清哪句是可信的原始记录、
哪句是某次推理的产物。

## 对外接口

**进**：创始人直接编辑 `founder-ambient/ambient.local.md`，跟项目一起维护、版本化，
结构照 `ambient.md` 模板。

**出**：`ambient-officer` 角色读这份记录去做判断/规划——推理发生在消费层，不在数据层。
这条边界靠只读挂载在文件系统上兑现：数据层没有写口，就不会有人在数据层顺手下结论。

## 关键不变量

**永远只有"记录"，没有一行"判断/结论"。** 没有 schema、没有采集管线、没有 MCP 端点——
消费者是 LLM，读结构化 markdown 就够了。越简单越像一份忠实的档案，而不是一个会
自作主张的系统。

`ambient.local.md` 已 track 进仓库（创始人决定跟项目一起维护），含人设/人脉/财务，
**仅在仓库私有的前提下提交**；若仓库改为公开，必须先把它移出。

## 失败模式

如果 ambient 里出现了判断性语句（"应该"、"建议"、"看起来"），这条边界就已经被违反——
下一次读它的角色会把某次推理的残留当成事实来源。发现方式目前只有人工审阅，
没有机器闸；这是与其它设计章节不同的一处已知缺口（其余章节都要求可核验的活代码锚点，
而 ambient 本身没有代码，只有它的两个消费者）。

## 代码地图

`founder-ambient/ambient.md`（模板）、`founder-ambient/ambient.local.md`（真实记录，
gitignore 排除 `system.local.md` 与另一份孪生 `system.md`）。消费者：
`e2e/cases/ambient.sh`（自检存在性）、`team/core/roster.yaml`（声明 `ambient-officer` 角色）、
`cockpit/web/src/fixture.team.ts`（座舱侧 fixture）。
