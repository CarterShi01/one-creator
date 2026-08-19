---
doc: plan
title: "<怎么实现(一句话技术路线)>"
status: draft            # draft|approved|in-progress|done|integrated
owner: architect         # 本文档的写者(谁溢出谁写,ADR 0085 ⑧)
workitem_ref: ""         # 同单元 spec.md 的 workitem:// 引用
summary: ""              # 一句话,供 gen-work-index
# harvest: []           # done/integrated 必填。每条 '<去向>: <内容>';
#                        去向闭集由 project/workitem/core/documents.yaml 持有。
#                        这是关单汇总的载体,不是门 —— 不拦 accept(ADR 0085 ④)
---
<!-- source: spec-kit@bba473c:templates/plan-template.md(adapt:中文化 + OC frontmatter + Constitution Check→红线核对(design canon/ADR)+ 路径改 docs/work/;方法沉淀见 team/core/skills/learn-from-spec-kit.md) -->
<!-- 用法:读同目录 spec.md 后填。写"怎么实现与取舍",需求变更回 spec.md,不在这里改需求。 -->

# Plan:[名称]

**输入**:`docs/work/<workitem-id>-<slug>/context/spec.md` · **分支**:`[分支名]`

## 1. 摘要

[从 spec 提取核心需求 + 一句话技术路线]

## 2. 技术上下文

- **语言/版本**:[如 Python 3.11 或 [待澄清]]
- **主要依赖**:[框架/库 或 [待澄清]]
- **存储**:[适用才写,或 N/A]
- **测试**:[测试框架/怎么验]
- **目标平台/部署**:[跑在哪]
- **性能目标 / 约束**:[领域相关,可度量,或 [待澄清]]
- **规模/范围**:[量级]

## 3. 红线核对(动手前的门)

<!-- 对应 spec-kit 的 Constitution Check;OC 的"宪法"已有真相源,逐条对照,违背必须进 §6 论证: -->

- [ ] docs/design/README.md 总纲(glue-only:先找开源件,万不得已才造轮)
- [ ] 相关 design canon 章节(查户口:docs/design/README.md 生成索引;本 plan 不与现状真相冲突,要改现状 → 落地时同 PR 更新章节)
- [ ] 相关 ADR 红线/不变式:[列出编号与结论]

## 4. 结构决策

### 本 WorkItem 产出(docs/work/<workitem-id>-<slug>/)

```text
context/spec.md             # 已有
context/plan.md             # 本文件
context/acceptance.md       # 整体验收口径与最终结论
outputs/<role>/             # 跨 Task/时间仍需引用的角色产出
reports/<role>/             # 评审/测试/交接报告
artifact-index.yaml         # 正式逻辑交付物引用
```

### 代码结构(仓库真实路径)

```text
[画出本次要动/新增的真实目录与文件,删掉不适用的部分;交付的 plan 不留占位]
```

**结构决策理由**:[为什么这样落]

## 5. 关键取舍

| 决策点 | 选了什么 | 放弃了什么 · 为什么 |
|---|---|---|
| [如 库选型/边界切法] | [选项] | [被拒选项与理由] |

<!-- 取舍若达到"改变未来跨任务决策"的量级 → 落地时立 ADR,这里只留摘要与指针。 -->

## 6. 复杂度追踪(仅当 §3 有违背需要论证时填)

| 违背项 | 为什么必须 | 更简单的替代为何不行 |
|---|---|---|
| [如 引入新依赖] | [当前需要] | [为何现有件不够] |

## 7. 关联

- WorkItem:`workitem_ref` · `spec.md` · 上游:[相关 design 章节 / ADR]
