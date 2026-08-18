---
doc: report
title: "<整体验收结论>"
status: draft
owner: qa
workitem_ref: ""
report_kind: acceptance
summary: ""
# harvest: []           # done/integrated 必填。每条 '<去向>: <内容>';
#                        去向闭集由 project/workitem/core/documents.yaml 持有。
#                        这是关单汇总的载体,不是门 —— 不拦 accept(ADR 0085 ④)
---
<!-- 用法:cp 为 docs/work/<workitem-id>-<slug>/context/acceptance.md。root Card done 后，对照 WorkItem 成功判据和 Artifact Index 写最终证据；WorkItem 的 accepted 状态仍由 workitem_accept 原子提交。 -->

# Acceptance:[名称]

## 1. 判定

**结论**:[通过 / 不通过]

## 2. 成功判据与证据

<!-- OC:GEN criteria-table — 判据列生成自 manifest.success_criteria;判定与证据两列由人填。 -->
| 成功判据 | 判定 | 证据 refs |
|---|---|---|
| [WorkItem criterion] | [pass/fail] | [`repo://` / `kanban://` / `records://`] |
<!-- OC:END criteria-table -->

## 3. Artifact Index 核对

- 索引:`../artifact-index.yaml`
- 每个正式 Artifact 均有 producer Card、Role、refs 和验证证据。
- 无正式 Artifact 时不得创建空 Index，也不得接受 WorkItem。

## 4. 未覆盖与遗留

- [没有则写 none；不要把未知写成通过]
