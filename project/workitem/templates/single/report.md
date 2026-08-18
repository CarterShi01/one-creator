---
doc: report
title: "<报告结论(一句话)>"
status: draft            # draft|approved|in-progress|done|integrated
owner: qa                # 本文档的写者(谁溢出谁写):qa(测试)/ code-reviewer(评审)/ 交接方(handoff)
workitem_ref: ""         # 同单元 context/spec.md 的 workitem:// 引用
report_kind: qa          # 闭集:qa|review|handoff(住 <unit>/reports/report-<kind>.md)|acceptance(住 <unit>/context/)
summary: ""              # 一句话,供 gen-work-index
# harvest: []           # done/integrated 必填。每条 '<去向>: <内容>';
#                        去向闭集由 project/workitem/core/documents.yaml 持有。
#                        这是关单汇总的载体,不是门 —— 不拦 accept(ADR 0085 ④)
---
<!-- source: 通用骨架,结构参考 bmad@ce65425 各阶段 checklist.md(按维度逐条勾+每条给证据)+ spec-kit@bba473c:templates/checklist-template.md;
     方法沉淀见 team/core/skills/learn-from-bmad.md -->
<!-- 用法:cp 为 docs/work/<workitem-id>-<slug>/reports/<role>/report-<kind>.md。一次评审/测试/交接 = 一份;写者只写自己 own 的这份,
     对别人文档的意见走这里,不直接改对方文档(单写者纪律,ADR 0061)。 -->

# Report([kind]):[名称]

## 0. 结论先行

**判定**:[通过 / 有条件通过(条件列于 §3)/ 不通过(阻塞项列于 §3)]

[两三句话:验了什么、总体结论、最重要的一两个发现]

## 1. 范围与方法

- **对象**:[验的是哪些成功判据/Artifact/文件;相关 Hermes Card refs]
- **方法**:[跑了什么命令/怎么测/评审了哪些维度];**没覆盖什么**:[诚实边界,防"看起来全测了"]

## 2. 发现(按严重度排)

| # | 严重度 | 位置 | 描述 | 证据 |
|---|---|---|---|---|
| 1 | [阻塞/高/中/低] | [file:line 或文档锚点] | [一句话缺陷] | [复现步骤/输出摘录/[Source: …]] |

## 3. 建议与条件

- [每条发现的处置建议;"有条件通过"的条件在此逐条列出]

## 4. 遗留与移交(handoff 必填,其他 kind 按需)

- **下一棒需要知道**:[状态、未完事项、坑]
- **值得上浮的教训**:[退役时经积分边收割:→ /learn 或 design 章节]

## 5. 附:验证输出

```text
[关键命令的原样输出摘录,如实粘贴——失败也照贴]
```
