---
doc: spec
title: "<这次改变要做什么(一句话)>"
status: draft            # draft|approved|in-progress|done|integrated(工作面生命周期,ADR 0061 ②)
owner: pm                # 本文档的写者(谁溢出谁写,ADR 0085 ⑧;别的角色要改→走评论/report,不直接改)
workitem_ref: ""         # workitem://<project>/<id>;目录名 = <workitem-id>-<slug>
prd_ref: []              # ★强制(0061):产品锚(docs/product/ 条目 id)。写不出产品锚点 = 这次改变还悬空,不该开工
summary: ""              # 一句话,供 gen-work-index
# harvest: []           # done/integrated 必填。每条 '<去向>: <内容>';
#                        去向闭集由 project/workitem/core/documents.yaml 持有。
#                        这是关单汇总的载体,不是门 —— 不拦 accept(ADR 0085 ④)
---
<!-- source: spec-kit@bba473c:templates/spec-template.md(adapt:中文化 + OC frontmatter + §0 产品锚强制门 + 剥离 __SPECKIT_*__ CLI 协议;方法沉淀见 team/core/skills/learn-from-spec-kit.md) -->
<!-- 用法:cp 本模板为 docs/work/<workitem-id>-<slug>/context/spec.md。写"要做什么与验收",不写"怎么实现"(那是 plan.md)。 -->

# Spec:[名称]

<!-- OC:GEN verbatim — 由 WorkItem manifest 的 ask 生成。不要手改:改 WorkItem 后重跑 scaffolder。 -->
> **原话**:[这件活还没有原话锚 —— 跑 `/ask` 或 `workitem_update` 补 `ask.verbatim`]
<!-- OC:END verbatim -->

## 0. 产品锚(为什么做)

- `prd_ref`:[P-NNNN] —— 本次改变服务于哪条产品真相;一句话复述该条目与本单元的关系。

## 1. 用户故事(按优先级排,每个独立可测)

<!-- 每个故事 = 独立可开发/可测/可交付的切片:只做 P1 也应是一个可用的最小增量。 -->

### 故事 1 - [短标题](P1)

[用大白话描述这个用户旅程]

**为什么是这个优先级**:[价值与排序理由]

**独立验证**:[单独怎么测,如"仅做此项即可通过 X 操作验证并交付 Y 价值"]

**验收场景**:

1. **Given** [初始状态],**When** [动作],**Then** [预期结果]
2. **Given** [初始状态],**When** [动作],**Then** [预期结果]

### 故事 2 - [短标题](P2)

[…同上结构,按需增删故事…]

## 2. 边界情况

- [边界条件] 时会发生什么?
- 系统怎么处理 [错误场景]?

## 3. 需求

### 功能需求

- **FR-001**:系统必须 [具体能力]
- **FR-002**:用户必须能 [关键交互]
- **FR-003**:系统必须 [数据/行为要求]

<!-- 不确定的需求别编造,显式标记(防 agent 脑补): -->
- **FR-00N**:系统必须经 [待澄清: 具体方式未定——候选 A/B?] 完成 […]

### 关键实体(涉及数据才写)

- **[实体]**:[代表什么、关键属性(不含实现)、与其他实体的关系]

## 4. 成功判据(可度量、技术无关)

<!-- OC:GEN success — 生成自 manifest.success_criteria。★真相源是 WorkItem,不是本文件:
     要改判据走 workitem_update,然后重跑 scaffolder。手改这里会被 --check 判为漂移。 -->
- **SC-001**:[如"用户 2 分钟内完成 X"]
- **SC-002**:[如"Y 相关的返工/工单减少 50%"]
<!-- OC:END success -->

## 5. 范围外(明确不做)

<!-- OC:GEN not-this — 生成自 manifest.ask.not_this(验收的反例 = 红绿例的另一半)。 -->
- [本次不覆盖的事,防蔓延]
<!-- OC:END not-this -->

## 6. 假设与依赖

<!-- OC:GEN premises — 生成自 manifest.ask.premises 与 manifest.constraints。
     前提被现实推翻时,`/result` 会记 broken 并上浮到 `/next`——它们是有人守的,不是摆设。 -->
- [对用户/环境/既有系统的假设;依赖的外部条件]
<!-- OC:END premises -->

## 7. 关联

- WorkItem:`workitem_ref` · 上游知识面:[相关 docs/design/ 章节] · 同单元:`plan.md` / `acceptance.md` / `../artifact-index.yaml`
