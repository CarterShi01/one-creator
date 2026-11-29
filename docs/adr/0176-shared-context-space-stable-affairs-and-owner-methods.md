---
id: "0176"
title: "共享上下文空间以主题、方法、稳定事项组合，归属与前置分离"
status: accepted
date: "2026-11-27"
decision: "Project 组织通用主题材料，Team 在同一原生 Role/Skill 图上组织职责与方法，Work 以同类 Task 的显式归属保存稳定事项；前置不再决定归属。按授权、精确版本和预算组合共享输入，成果分别回各 owner。"
why: "所有者确认共享上下文空间的核心定位，并授权按已完成设计自主实施。旧唯一汇点规则会让新增依赖吞并事项、禁止共用前置；固定文种路径和先绑定 Hand 也不再符合主题、方法与行动各自独立且可组合的定位。"
deciders: [founder, architect]
tags: [context, project, team, work, ownership, migration]
project: "one-creator"
prd_ref: ["P-0001"]
depends_on: ["0175"]
related_to: ["0157", "0174"]
supersedes: ["0139"]
superseded_by: null
design_refs: ["20-modules/work", "20-modules/knowledge", "20-modules/collaboration", "10-application/context"]
---

# 0176. 主题、方法、稳定事项共同组成共享上下文空间

## 决策

1. **三个简单职责，分别可用。** Project 是主题上下文目录，子 Topic 仍是递归 Project；
   普通材料目录不自动升格。Team 积累职责与方法，Work 推进可接力的事项；
   不要求先配齐三个模块，也不要求所有对话都创建 Task。
2. **一类 Task，稳定事项。** Root 保留 ID、URL、评论和最终集成责任。
   `affair_root_id` 表示自身/成员归属；`task/affair` 前置表示执行约束。
   两事项可共用前置，关系增加不吞并归属。Root 隐含等待成员的约束计入环检测。
   保留一套 Task 状态；整体进展是只读投影，不恢复 WorkItem、Workflow 或第二状态机。
3. **通用材料，不以路径充当类型或信任。** Project 接受合法相对路径与附件，
   `doc_type/tags` 独立于路径；原 `documents/<genre>` 只由 owner 做唯一兼容映射。
   来源、本地认可和正文 ETag 分开，外来认可不升级成本地认可。
4. **通用方法，不以执行适配为存在前提。** 同一原生 Role/Skill 图允许无 Hand 的业务职责；
   Profile 仍是可分配的执行子集。管理节点不成为业务成员，不建立另一份 Skill 数据库。
5. **先精选，再读取。** Work 只保存有权的来源引用、精确版本、必需性和用途；
   候选不带正文，读取遵守 UTF-8 字节预算。必需缺口显式阻断，不全树拼接，不静默换最新版。
6. **成果各归其主。** 项目资料提升、Team 草稿和后续 Work 各有确认与回执；
   完成任务不等于内容正确、本地认可或已分享，不引入通用 CurationRun。

## 实现选择与不变边界

- Project metadata 随同一 Content Store 保管在 owner 私有 JSON 索引，
  复用已有锁、CAS、Operation、FileHistory 与中断对账，不复制正文。
  原设计推荐 SQL 资源元数据；本次采用同 Store 索引，避免为文件事实另开跨域写事务，
  仍以公开 owner API 暴露独立 metadata revision。
- 业务模块继续按 api/application/domain/adapters 分层，Contexture managed graph 与 MCP 不变；
  Bootstrap 仅接线，Space 仅组合，各模块不跨写私有 SQL/文件。
- 保留一级导航、数据＋动作、ResourcePage/Ribbon/Review/Activity、URL 恢复、类型管理、
  专家市场、用户中心、私有分享与人工最终 Send。轻量 Web 不恢复完整桌面管理页。
- 不新增服务端模型调用、外部工具托管或 Agent Runtime。

## 兼容、迁移与代价

- `work.affairs.v1` 只追加结构，旧空归属必须离线预演并明确接受映射；
  正常请求不能自动猜测。开放租约、源变化和歧义阻止应用，Task ID/正文/评论/事件保留。
- 文件布局变换须原摘要清单，历史不重写，不同时保留两套可写正文。
  新 Project/Team 包明确版本；Space v2 用根标记与专有载荷前缀，使旧接收端零业务写入，
  不能仅添一个旧解码器会忽略的版本字段。
- 不承诺跨 SQL、文件、原生图和外部 Agent 的全局原子事务或 exactly-once；
  已写入但证据不全须保留 committed 事实与恢复线索。
- 已使用共享前置、新布局或新 Role 后，不能仅覆盖旧二进制回退；
  需经批准的前向修复或配套数据库/内容/原生图备份恢复。
- 本 ADR 接受实现合同，不代表生产转换、真实双 Agent 接力、跨机分享或正式发布已验收。

## 证据入口

- [产品意图](../briefs/shared-context-space-product-intent.md)。
- [详细设计](../work/wi_20261127-shared-context-space/context/spec.md)与[实施计划](../work/wi_20261127-shared-context-space/context/plan.md)。
- [实施记录与验证边界](../work/wi_20261127-shared-context-space/reports/report-implementation.md)。
- [Work](../design/20-modules/work.md)、[共享上下文](../design/10-application/context.md)和[资料](../design/20-modules/knowledge.md)。
