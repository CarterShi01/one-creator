---
doc: design
title: "设计文档治理"
status: current
summary: "设计文档只写当前系统，按九个读者分区组织；schema、canon、owns、活锚点、术语与生成索引共同防止遗漏、重复和漂移。"
canon_ref: verification
last_reconciled: "2026-08-26"
owns: [documentation-governance]
---

# 设计文档治理

术语索引：[Contexture](../glossary.md#contexture)、[Capability](../glossary.md#capability)、[canon](../glossary.md#canon)。

## 1. 工件职责

代码回答“实际怎样运行”；`docs/design` 连贯解释“当前怎样设计”；ADR 保存决策增量；brief 保存尚未落地
方案；research 保存去锚定调查。设计章节只写终态，不叙述迁移过程、决策编号或时间线。

## 2. 信息架构

九个分区按读者路径排列：系统、应用、模块、接口、运行时、交付、数据、运维、验证。每区恰有一篇
canon 负责总述，其余章节下钻；`owns` 将该区责任闭集恰好分配一次。新增章节必须拥有清晰的独立问题，
与现有章节大量重复时优先合并。文档不设固定篇数或行数上限，质量判断关注责任边界、重复度和读取成本。

## 3. 机器治理

`design-doc.schema.json` 校验 frontmatter；`design-branches.yaml` 声明分区与责任闭集；validator 检查归区、
canon 唯一、owns 完整、至少三个活代码锚点、术语首次链接和终态语言；index generator 根据 frontmatter
重建 README。生成后必须 diff clean。

## 4. 写作标准

每章先回答目的和边界，再给运行模型、关键合同、失败语义与代码证据。结论使用可核验名词和实际路径；
不把目录罗列当架构，不把测试绿色当设计理由，不复制其他章节的大段正文。零上下文新人只读总览和
一个分区，应能回答 canon 的五个验收问题。

## 5. 维护流程

改业务结构时同一提交更新 owner 章节、相关交叉引用和生成系统图；改 Contexture Capability 时还要
重编 capability manifest；改分区时同步 schema enum 和索引。Architecture/Brain 暂停期间不得用生成图
替代尚未稳定的抽象。发现文档与代码
冲突，以代码核实事实后就地修正文档。

代码锚点：`docs/adr/design-branches.yaml:1`、`docs/adr/design-doc.schema.json:1`、
`docs/adr/scripts/validate-adr.py:1`、`docs/adr/scripts/gen-design-index.py:1`、
`docs/adr/scripts/check_newcomer_acceptance.py:1`。
