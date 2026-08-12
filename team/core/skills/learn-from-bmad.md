---
name: learn-from-bmad
description: 从 context/reference/bmad 挖自足 story Context 与阶段 checklist；前者只借给 Backlog Card brief 编译，后者借给 WorkItem report/acceptance 模板，不引入第二份 Card/DAG 文档。
license: MIT
metadata:
  provenance: {derived_from: bmad, via: repo-learn}
  hermes:
    tags: [system, records, reference-miner]
---

# learn-from-bmad

## 源速览
- mined_for:`genre-template`(kinds: story/report)+ `lifecycle-method` · status: concepts-borrowed · MIT · github.com/bmad-code-org/BMAD-METHOD(48k★)
- 一句话:最大的 agent 敏捷框架;对 OC 的价值**不是**它的 persona 团队(撞 team/kanban),而是 **story 文件契约**——任务文档内嵌执行者所需的全部上下文切片,治"传话失真 + 执行手回读全套上游文档"。
- 注册表:`context/reference/sources.yaml`。**双面源**:team 面若要挖其角色范式,在 team/reference/sources.yaml 另登记指向本镜像路径(物理一份,逻辑分治)。

> **records 两面**:**genre-template** = 模板蓝本 → templates/(数据面·有门 promote)。
> **lifecycle-method** = 阶段门/validate-story 等流程想法 → **只提案出 ADR**,不落数据、不改机器。

## 🔍 搜索方法(怎么在这个 repo 里找)
### 面 genre-template(→ templates/work/)
- **story 契约正主**:`src/bmm-skills/4-implementation/bmad-create-story/template.md`——五件套结构:Story(As-a/I-want/So-that)· Acceptance Criteria · Tasks/Subtasks(带 AC 回链)· **Dev Notes(架构约束/要动的组件/References 带 `[Source: path#Section]` 引用规范)** · **Dev Agent Record(执行手回填:完成说明/文件清单/debug 引用)**。后两段是精华——上下文内嵌 + 完成回填。
- 各阶段 `checklist.md`(散在 `src/bmm-skills/*/bmad-*/`)= report 骨架参考(按维度逐条勾)。
- 噪音/陷阱(**0061 硬边界,别挖**):
  - `src/core-skills/`、agent/persona 定义、`bmad-modules.yaml`、installer = 它的编排器与分发系统(引用提供者不吸收);
  - `{{占位符}}` 是它工作流引擎的变量协议,adapt 时改成 OC 模板惯例;
  - v6 重构后目录常变(v4/v5 的 bmad-core/templates/*.yaml 已不在)——**先 find -iname '\*story\*' 再定位,别信旧路径**。

## 🔗 融合方法(怎么映进 OC records 协议)
### 面 genre-template → Card brief + templates/work/   [**有门 promote**]
- 映射规则:story **不单立文种**。自足 Context 契约映入 Backlog root/child Card body：当前目标、Role、相关成功判据、硬约束、context refs、期望输出与验证标准；运行事件归 principal `oc.db`。需要跨 Card/时间/人审的正文才进入 Work Unit `outputs/` / `reports/`。
- checklist 骨架 → report 模板的"按维度逐条勾 + 每条给证据"结构。
- 落点:WorkItem root/动态拆解器的 Card brief 规则与 `report.md` / `acceptance.md`;**不得恢复 tasks.md 或自有 DAG 状态**。
### 面 lifecycle-method → ADR/design   [**proposal-only**]
- 它的阶段门(create-story → validate-story → dev-story)、story 状态机、correct-course 纠偏流程 = 工作面生命周期的可借想法;裁剪成 OC 工件**建议**(对照 0061 的 draft→approved→in-progress→done→integrated)→ 出 ADR 草案 → 创始人审。**miner 不改 validator/生命周期机器。**

## 📓 沉淀日志(历次学习的决策/坑/映射规则)
- 2026-07-04(G1 首挖,ADR 0061):@ ce65425(v6)。story 契约融进 tasks.md(不单立文种,理由见上);Dev Agent Record 改名「完成记录」保留回填语义;checklist 骨架并进 report.md。坑:BMAD v6 大重构,网上教程/旧 memory 里的 bmad-core/templates/story-tmpl.yaml 路径已死,实际在 src/bmm-skills/4-implementation/;它的 story 模板本体极薄(50 行),真正的方法论在同目录 SKILL.md + checklist.md 里,挖结构要连它们一起读。
- 2026-07-31(ADR 0081；ADR 0112 校正):上述 `tasks.md` 落点被架构重整取代。
  Task/DAG 唯一 authority 是 Storage `work.unit` 中的 Backlog，Run/lease event 归
  principal `work.runtime-db`；保留 BMAD 的自足 Context 方法，但编译进 Card brief，
  不再持久化第二份 Task 分解。

## 流程
1. `context/reference/sync-source.sh bmad` 刷镜像(或确认已最新)
2. `git -C context/reference/bmad diff <旧ref>..HEAD -- src/bmm-skills/4-implementation/ src/bmm-skills/*/checklist.md` 看契约相关 diff(目录会漂,必要时重新 find)
3. genre-template 命中 → 改写进 templates/work/(保持 OC frontmatter/中文),更新 provenance sha;lifecycle-method 命中 → 出 ADR 提案,不动数据不动机器
4. 跑 `validate-adr.py` + doc-lifecycle selftest 绿;提交(镜像 gitlink + sources.yaml ref + 模板一起)
5. 把这次的新方法/坑追加进【沉淀日志】← 不可省

## 纪律(承 records/reference/sources.yaml 头注)
- **引用不吞并**:产出落 `context/`,不回写镜像内部。
- **只挖不跑**:不装它的 installer/编排器;persona/工作流引擎永不引入(0061 硬边界)。
- **不自动跟随上游**:模板是承重 prompt,上游 diff 经本 skill 判断 + 创始人点头才 re-promote。
