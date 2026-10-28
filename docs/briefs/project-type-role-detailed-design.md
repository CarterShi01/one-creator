---
doc: design
title: "Project Type → Team Role 强制行为组合详细设计"
status: approved-for-implementation
owner: architect
created: "2026-10-29"
summary: "把行为型 Tag 正式建模为 Project types[]，由 Team Role 强制提供方法、技能和约束，并退役 /ocgoal 特例。"
related:
  - ../adr/0146-project-types-require-team-roles.md
  - ../adr/0144-project-tree-is-the-single-content-model.md
  - ../adr/0145-space-is-three-trees-and-two-lenses.md
  - space-directory-convergence-detailed-design.md
execution_plan: project-type-role-implementation-plan.md
---

# Project Type → Team Role 强制行为组合详细设计

## 0. 产品终态

用户只需要理解：Project 是容器，Type 决定它必须遵守什么工作方法。

```text
给 Project 选择 Type "goal"
        │
        ▼
系统解析 Team Role "goal"
        │
        ├── 如何创建和描述 Goal Project
        ├── Resource 应写什么
        ├── 如何审查期限与成功条件
        ├── 哪些 Project Tools 可以使用
        └── 哪些判断必须交给 Founder
```

新增 `research-program` 类型的完整路径是：在 Team 创建/发布 `research-program` Role，然后给 Project 选择
`research-program` Type。Project、HTTP、MCP、Cockpit 不增加专用对象或命令。

## 1. 为什么不用 Tag 这个名字

Tag 的用户预期是“贴纸”：用于搜索、分组和展示，忽略它不会改变对象合法性。Type 的预期是“契约”：对象属于这种类型，
就必须服从该类型的规则。继续复用 `tags[]` 会产生无法靠文档消除的歧义，因此拆成两根轴：

```python
Project(
    types: list[ProjectType],  # 强制、可组合、每项解析到 Role
    tags: list[Tag],           # 惰性、无行为、只筛选
)
```

UI 用“类型”而不是“行为标签”。工程文档可称对应 Role 为 Type Role。

## 2. 模型与不变量

### 2.1 ProjectType

- 小写、可移植、与 Team Role name 使用相同的稳定 token 约束。
- 去重并按词法排序；初期最多 16 个，避免角色组合无界膨胀。
- 不允许 `:` 命名段；`goal:ship-v1` 是关系/筛选 Tag，不是 Type。
- 空 `types[]` 表示普通 Project，只使用 Project 基础 Role，不产生隐藏默认类型。

### 2.2 Type Role

Team Authority 是 Type Role 的唯一事实源。最小描述：

```text
name                 与 ProjectType 相同
description          路由卡
instructions         类型原则与边界
skills[]             可打开的方法
tools/uses[]          只引用 Project owner Tools 或其他合法 owner
assignable           是否可成为 Task assignee，与是否为 Type Role 正交
```

不建立第二张 ProjectType registry。解析函数直接在当前 Team Role catalog 中按稳定 name 查找。

### 2.3 三条硬不变量

1. `required_roles(project) == {team/<type> for type in project.types}`。
2. 任一 required Role 不存在时，Project 的语义写入失败。
3. Type Role 不直接保存 Project 数据；写入仍由 Project Application、CAS 和 Authorization 完成。

## 3. 解析合同

读接口返回：

```json
{
  "project": "first-3-users",
  "types": ["goal"],
  "required_roles": [
    {
      "type": "goal",
      "role_ref": "team/goal",
      "name": "goal",
      "description": "...",
      "skills": ["manage-goal-project"]
    }
  ],
  "unresolved_types": [],
  "complete": true
}
```

支持两种读取：

- 按 `project`：先从 Project Authority 读取真实 `types[]`，用于现有 Project。
- 按 `types`：解析创建草案，用于确认前预演；不写入。

解析本身只读，不打开 Role、不运行 Skill、不产生 receipt 或自动化。

## 4. 强制调用语义

### 4.1 允许先做的最小读取

调用者可以读取 Project 的 `slug/revision/types`，因为系统必须先知道要打开哪些 Role。这个 bootstrap read 不算绕过。

### 4.2 必须经过 Type Role 的操作

- 创建带 Type 的 Project；
- 修改 `types`、父级、描述、Resource 约定或类型相关 Tag；
- 写入/移动/删除 Project Resource；
- pause/resume/archive 等生命周期决定；
- 输出“是否达标、是否继续、是否完成”等类型语义判断。

普通全文搜索和机械列表可以直接读，但输出必须标明类型，不能自行代替 Type Role 作判断。

### 4.3 第一阶段可执行强制

当前 Contexture invocation 不向业务 Tool 提供可信的“从哪个 Role/Skill 打开” provenance。因此第一阶段采用：

1. Project Application 在每个写入口解析全部 `types[]`；缺失即拒绝。
2. `/project` 与 Resident 路由先调用 resolver，再打开全部 Type Role/Skill。
3. Type Role Skill 只 `uses` Project owner Tools，不复制写实现。
4. 测试证明 typed Project 不存在 Role 时无法写，且 `/ocgoal` 不再可达。

这能结构性保证 Role 存在和方法可发现，但不能对恶意调用者证明“模型确实阅读了 instructions”。不得用客户端传入的
`acting_role="goal"` 假装解决。Contexture 将来提供签名 invocation provenance 后，再增加服务端参与证明。

## 5. Goal 与 Area Type Role

### 5.1 `goal`

Goal 是有限、可判定的结果，不是独立对象。`team/goal` 至少定义：

- 创建必须使用 `types: [goal, ...]`；
- 应有合适父 Project，通常是 `area` Type Project，但不硬编码所有组织必须如此；
- `resources/goal.md` 建议包含 Why、horizon、success、evidence、constraints、not-doing；
- success 必须可证伪，horizon 必须明确或明确声明未知；
- review 只提出证据和最小决策，不自动完成、归档或改写成功条件；
- 当前焦点可用普通 `focus` Tag 表示，不创建 Focus 对象。

### 5.2 `area`

Area 是长期责任域，不以一次完成为目标。`team/area` 至少定义：

- 创建必须使用 `types: [area, ...]`；
- `resources/area.md` 建议包含 purpose、standards、scope、constraints、review cadence；
- 下级 Goal 使用 Project parent 表达结构；
- review 检查边界、标准和下级方向，不自动生成 Goal 或分配预算。

## 6. 多 Type 组合

一个 Project 可以同时是 `goal` 和自定义 `experiment`。运行时必须打开两个 Role。

```text
基础 Project 约束
  ∩ goal Role 约束
  ∩ experiment Role 约束
  = 允许的行为
```

- 所有审批、权限和 CAS 取更严格者。
- Resource 模板可以并存，路径冲突时阻断并报告两个 Role。
- 同一工具可以被多个 Skill 引用，但执行仍只有 Project owner 一条写路。
- Role 组合顺序不得影响结果；若影响，说明规则不是可组合约束，必须修 Role。

## 7. 与可选 Role 的区别

Project 绑定 Role 或 Agent 临时选择 Role 的语义是“可以用”。Type Role 的语义是“必须用”。

```text
required = resolve(project.types)
optional = project.bound_roles + agent.selected_roles
effective = required + selected(optional)
```

Agent 无权从 required 中删除 Role，也无权用 `pm`、`project-learner` 等相近 Role 替代 `goal`。

## 8. 数据迁移

迁移分四步并可恢复：

1. 先发布 `goal`、`area` Team Roles；外部 ExpertCompose catalog 必须可读到它们。
2. Schema 增加 `types[]`，旧行缺字段时读为 `[]`。
3. 将精确 Tag `goal`/`area` 移到 `types[]`；不移动 `goal:<slug>`。
4. resolver 与写门启用后删除 `/ocgoal`，再观察旧 Prompt/route 零命中。

发布顺序不可倒置，否则迁移后的 Project 会因 required Role 缺失而全部只读。

## 9. Cockpit

- Project 卡和详情把 Type 显示为“类型 · Goal/Area”，与 `#tag` 分区。
- Type 可跳转到 Team Role 详情，展示 Skills、Tools、MCP 和说明。
- Type Role 缺失显示阻断状态和修复入口，不静默降级成普通 Tag。
- 创建/编辑 Project 时，Type 选择器只列当前 Team Authority 可用 Role；也允许输入待创建 Type，但必须先完成 Team Draft。
- 不恢复 Goal/Area 专页；树、Resource 和 Work 仍复用 Project 体验。

## 10. 安全与故障

- Team catalog 不可达与“没有该 Role”是不同错误；前者返回 unavailable，后者返回 unresolved。
- 外部 Team Authority 的 release id/digest 应随解析结果进入审计，避免写前后 Role 定义漂移。
- archived Project 保持只读，Type Role 不能放宽。
- Type Role 的 MCP/Tool 权限仍受 Team/Hand/Principal 现有能力闸约束。
- 不把 Role instructions 复制进 Project 数据，避免定义漂移和 Prompt 注入持久化。

## 11. 完成定义

```text
Project has types[] distinct from tags[]
+ goal/area resolve to live Team Roles
+ typed writes fail when any Role is absent
+ /project opens every required Type Role
+ /ocgoal is absent from Prompt/Skill/handbook/current role map
+ Goal/Area remain ordinary Projects and Resources
+ Cockpit distinguishes Type from Tag
+ external Team migration publishes the same Role identities
+ tests cover custom Type without Project code changes
```
