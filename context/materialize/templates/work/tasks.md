---
doc: tasks
title: "<任务分解(一句话)>"
status: draft            # draft|approved|in-progress|done|integrated
owner: architect         # 单写者角色(与 plan 同作者;执行手只回填各故事的「完成记录」段)
card: ""                 # 同单元 spec.md 的卡号
summary: ""              # 一句话,供 gen-work-index
---
<!-- source: spec-kit@bba473c:templates/tasks-template.md + bmad@ce65425:src/bmm-skills/4-implementation/bmad-create-story/template.md
     (adapt:中文化 + OC frontmatter + ★融合:spec-kit 的 phase/故事组织骨架 × BMAD story 契约(每故事内嵌上下文切片 + 完成记录回填);
      原模板的 SAMPLE TASKS 生成指令改写为填写说明;方法沉淀见 learn-from-spec-kit / learn-from-bmad) -->
<!-- 用法:读同目录 spec.md + plan.md 后填。这是执行手(可能是另一只手/另一个 session)唯一必读的文件——
     每个故事的「内嵌上下文」必须自足,执行手不必回读全套上游文档(BMAD story 契约,治传话失真)。 -->

# Tasks:[名称]

**输入**:`docs/work/<卡号>-<slug>/{spec,plan}.md`

## 格式约定

`[ID] [P?] [故事] 描述(带真实文件路径)`

- **[P]** = 可并行(不同文件、无依赖);**[US1]** = 属于哪个用户故事
- 任务按故事分组,每个故事可独立实现、独立验证、独立交付

## Phase 1:准备(共享基础)

- [ ] T001 [按 plan §4 建结构/环境,写真实路径]
- [ ] T002 [P] [如 依赖/配置]

## Phase 2:地基(阻塞性前置)

**⚠️ 此 phase 完成前,任何故事不得开工**

- [ ] T003 [所有故事共同依赖的核心件,写真实路径]

**Checkpoint**:地基就绪,各故事可(并行)开工

## Phase 3:故事 1 - [标题](P1)🎯 最小增量

**目标**:[这个故事交付什么] · **独立验证**:[单独怎么验,来自 spec]

### 内嵌上下文(执行手所需切片,自足,勿省)★BMAD story 契约

- **要动的文件**:[真实路径列表]
- **架构约束/模式**:[从 plan/design 裁下来的相关约束,不是链接是内容]
- **验收映射**:本故事覆盖 spec 的 [FR-001, FR-002 / 验收场景 1.1-1.2]
- **引用**:[技术细节必须带可追溯锚点,如 [Source: docs/design/<章>.md#<节>] / path/to/code.py:L42]
- **测试标准**:[怎么算过:跑什么命令/看什么输出]

### 任务

- [ ] T010 [P] [US1] [动作 + 真实文件路径](AC: 1)
- [ ] T011 [US1] [动作 + 真实文件路径](AC: 2;依赖 T010)

### 完成记录(执行手回填)★

- **完成说明**:[做了什么、与计划的偏差]
- **文件清单**:[实际动过的文件]
- **坑/发现**:[执行中发现的问题,值得上浮的 → 退役时进积分边收割]

**Checkpoint**:故事 1 可独立验证通过

## Phase 4:故事 2 - [标题](P2)

[…同故事 1 结构:目标/内嵌上下文/任务/完成记录/checkpoint…]

## Phase N:收尾(跨故事)

- [ ] T0xx 文档/清理:[如 更新 design 章节草稿、README 指针]
- [ ] T0xx 全量验证:[整体回归命令]

## 依赖与并行

- 故事间:[如 US2 依赖 US1 的 T011;其余可并行]
- 建议执行序:[一句话]
