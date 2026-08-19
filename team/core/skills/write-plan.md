---
name: write-plan
description: 给已 approved 的 spec 写技术方案 plan.md(怎么实现·取舍·红线核对):技术上下文、结构决策(真实路径)、关键取舍、复杂度论证。architect 拥有。需求变更回 write-spec,不在 plan 里改需求。
version: 1.0.0
license: MIT
metadata:
  provenance: {derived_from: spec-kit, via: repo-learn}
  hermes:
    tags: [records, workdocs, plan, architect]
---

# write-plan(怎么实现)

## 何时用
- 单元的 spec.md 已 `approved` → 出技术方案;方案层变更(选型/结构/边界)→ 回来就地更新 plan。

## 步骤
1. **读入**:同 WorkItem `context/spec.md`(需求真相)+ 相关 `docs/design/` canon 章节(现状真相;查 README 生成索引)。
2. **建档**:使用 scaffold 已创建的 `context/plan.md`;frontmatter `doc: plan / owner: architect / workitem_ref` 同单元。
3. **技术上下文**:语言/依赖/存储/测试/平台/性能约束/规模——逐项写实,不确定标 `[待澄清: …]` 别编造。
4. **红线核对(动手前的门,模板 §3)**:docs/design/README.md 总纲(glue-only:先找开源件)· 相关 design canon(不与现状真相冲突;要改现状=落地时同 PR 更新章节)· 相关 ADR 不变式逐条对照。**违背任何一条 → 必须在 §6 复杂度追踪表里论证**(为什么必须/更简替代为何不行),论证不了就改方案。
5. **结构决策**:本单元产出物清单 + 代码结构用**真实路径**(交付的 plan 不留占位/Option 标签)。
6. **关键取舍表**:选了什么/放弃什么/为什么;达到"改变未来跨任务决策"量级的 → 落地时立 ADR(write-adr-from-decision),这里留摘要+指针。
7. **自检**:`python3 project/workitem/workitem-ops/selftest_workitem_docs.py`；批后 `status: approved` → coordinator 把 WorkItem Context 编译成 Backlog root/child Card briefs 与依赖边。

## 纪律
- plan 写**解的路线**,不复述需求(spec)、不保存 Task/DAG/进度、不当 design 章节(现状真相落地时才进 design)。
- 单写者 = architect;生命周期/积分边见 records-protocol。
