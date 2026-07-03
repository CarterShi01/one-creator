---
name: write-tasks
description: 把 approved 的 spec+plan 拆成 tasks.md(按故事分组 + ★每故事内嵌上下文切片,BMAD story 契约):执行手(可能是另一只手/另一 session)只读 tasks 就能干活。architect 拥有(与 plan 同作者);执行手只回填「完成记录」段。
version: 1.0.0
license: MIT
metadata:
  provenance: {derived_from: bmad, via: repo-learn}
  hermes:
    tags: [records, workdocs, tasks, story-contract, architect]
---

# write-tasks(任务分解 + story 契约)

## 何时用
- 单元的 plan.md 已 `approved` → 拆任务;执行中发现拆漏/依赖变了 → 就地更新(单写者 architect;执行手只动「完成记录」)。

## 核心契约(这份文档为什么存在)
**tasks.md 是执行手唯一必读的文件。** 每个故事小节必须带自足的「内嵌上下文」——从 spec/plan/design 裁下来的**内容**(不是链接):要动的文件真实路径、架构约束、AC 映射、`[Source: path#section]` 可追溯锚点、测试标准。这是 BMAD story 契约,治两个病:传话失真、执行手被迫回读全套上游文档。**裁切片时宁厚勿薄——上下文不自足 = 契约违约。**

## 步骤
1. **读入**:同单元 spec.md(故事/AC)+ plan.md(结构/路径);从 records 标准 `templates/work/tasks.md` 复制;frontmatter `doc: tasks / owner: architect / card` 同单元。
2. **按故事分组拆任务**(spec-kit 骨架):Phase 1 准备 → Phase 2 地基(阻塞性前置,完成前任何故事不得开工)→ 每故事一个 Phase(P1 先,故事间可并行的标出来)→ 收尾 Phase(文档/回归)。
3. **任务行格式**:`[ID] [P?] [US?] 动作 + 真实文件路径(AC: #)`;[P]=可并行(不同文件无依赖);样例任务全部替换成真任务,别照抄模板示例。
4. **每故事填「内嵌上下文」五件**:要动的文件 / 架构约束(内容不是链接)/ 验收映射(FR/场景号)/ `[Source:]` 引用 / 测试标准(跑什么命令看什么输出)。
5. **留好「完成记录」空段**(执行手回填:完成说明/文件清单/坑)——坑是积分边收割的原料,提醒执行手别省。
6. **自检**:validator + gen-work-index;批后 `status: approved`,卡可派。

## 纪律
- 拆的是**执行单元**,不是需求(spec)不是方案(plan);一个故事 = 可独立实现/验证/交付的切片。
- 单写者 = architect;执行手唯一可写段 = 各故事「完成记录」;生命周期/积分边见 records-protocol。
