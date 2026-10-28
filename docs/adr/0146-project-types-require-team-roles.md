---
id: "0146"
title: "Project Type 是由 Team Role 强制执行的行为契约"
status: accepted
date: 2026-10-29
decision: "把 Project 的行为分类从普通 Tag 中分离为可组合的 types[]；每个 Type 必须解析到 Team 中同名 Role，创建、修改、审查和生命周期判断必须经过全部 Type Role。普通 tags[] 只保留无行为的筛选元数据，Project 绑定或 Agent 临时选择的其他 Role 仍是可选能力。"
why: "0144 正确删除了 Goal/Area 独立对象，却把承载其语义的方法误放进 /ocgoal Prompt，并把 Tag→Role 降成可选建议。这既让 Goal 成为硬编码特例，也无法让用户通过 Team Role 自定义新的 Project 类型。Tag 的通行语义是可忽略的描述；强制行为若继续叫 Tag，会使调用者误以为可以绕过。"
design_refs: [system, application, capabilities, composition, context, modules, governance, portfolio, cockpit, mcp-role-map, authorities, e2e]
deciders: [founder, architect]
tags: [project, type, team, role, behavior, extensibility, fail-closed]
project: "one-creator"
depends_on: ["0144", "0145"]
related_to: ["0118", "0130", "0144", "0145"]
---

# 0146. Project Type 是由 Team Role 强制执行的行为契约

> **一句话（Y-statement）**：在 Project 已成为唯一内容容器、但 Goal 行为仍被困在专用命令中的情况下，
> 我们决定以 `types[]` 声明 Project 的强制行为协议，并由 Team 中同名 Role 提供方法和能力，以获得可由用户扩展的
> Project 类型系统；接受 Type 缺失或冲突时阻断语义写入，拒绝恢复 Goal/Area 数据模型或让 Tag 暗中触发自动化。

## 决策

```text
Project
├── parent                 结构
├── types[] ─────────────► Team Role(s)   强制行为契约
├── tags[]                  无行为的筛选元数据
├── bound_roles[]?          可选协作者（若未来/现有载体提供）
└── resources/              内容
```

1. 产品词汇使用 **Project Type（项目类型）**；实现字段是稳定排序、去重的 `types[]`。
2. 每个 Type 名必须解析到 Team 中同名 Role。`goal` → `team/goal`，`area` → `team/area`。
3. Type Role 必须定义该类型的 instructions、Skills、可使用的 Project Tools、Resource 约定、校验和交接边界。
4. Project 有多个 Type 时，所有 Type Role 都是 required，不能由 Agent 任选其一。
5. Type Role 解析失败、停用或约束冲突时 fail closed：允许读取最小身份用于修复，但拒绝类型相关创建、修改、审查和生命周期判断。
6. `tags[]` 继续存在，但只允许表达筛选和检索元数据；Tag 不绑定 Role，也不触发行为。
7. Project 显式绑定的 Role、Task assignee 和 Agent 自行选择的 Role 都是可选能力，不能替代 required Type Role。
8. Type 解析不等于执行。仅仅添加 Type 不自动运行 Skill、不创建 Task、不启动定时任务、不写 Resource。
9. `/ocgoal` 与任何 `/oc<type>` 专用命令退役。通用 `/project` 负责身份操作，Type Role 负责类型行为。
10. Goal/Area 不恢复数据库、URI、HTTP 根、页面或顶层 Contexture Role；它们仍是普通 Project，只是具有不同 Type。

## 强制性边界

系统要区分三种 Role 来源：

| 来源 | 是否必须 | 谁决定 | 作用 |
|---|---:|---|---|
| `types[]` 解析出的 Type Role | 是 | Project 声明 | 定义该 Project 类型的行为和约束 |
| Project 绑定的 Role | 否 | 人或 Project 配置 | 提供长期可用的协作者 |
| Agent 临时选择的 Role | 否 | Agent | 为当前任务补充能力 |

“必须使用”至少包含两道结构门：

- 写前解析：所有 `types[]` 都必须在当前 Team Authority 中解析成功；缺失即拒绝。
- 行为入口：Agent 必须先打开全部 Type Role/Skill，再调用它们声明可用的 Project owner Tools。

第一阶段由 Project Application 强制“Role 必须存在”，由 Contexture Role/Skill 路径强制披露正确方法；后续若运行时提供可信的
invocation provenance，再把“已打开/参与的 Role ref”加入服务端验证，不能用一个可伪造字符串冒充证明。

## 组合规则

- `types[]` 使用词法稳定顺序保存，但 Role 约束按“收窄后取交集”组合，顺序不得改变结果。
- 一个 Role 可以增加要求，不能放宽 Project 基础权限、CAS、审批或归档只读约束。
- 两个 Type Role 对同一动作给出互斥要求时，返回冲突和 Role refs，等待人修改 Type 或 Role；禁止按顺序覆盖。
- 类型无继承；需要复用时由 Team Role 组合 Skill，而不是在 Project 里建立类型继承树。
- 自定义类型不需要修改 Project schema、增加命令或页面。创建 Team Role 后，Project 即可声明同名 Type。

## 首批迁移

| 旧表达 | 新表达 |
|---|---|
| `tags: [goal]` | `types: [goal]` |
| `tags: [area]` | `types: [area]` |
| `goal:<slug>` | 仍是普通关系 Tag，直到有更明确的 owner 字段替代 |
| `state:<value>` | 普通历史/筛选 Tag；真实生命周期仍是 Project status |
| `/ocgoal` 内的方法 | `team/goal` 与 `team/area` 的 instructions/Skills |

## 后果

- 好：新增 Project 类型等于新增 Team Role，不再新增 Domain 对象、命令、路由或专页。
- 好：Role 的方法、Skill、Tool、MCP 和治理生命周期可复用 Team/ExpertCompose 的统一机制。
- 好：类型行为不可被 Agent 当成建议忽略；可选协作者与强制类型协议不再混淆。
- 代价：Project 写路径必须依赖 Team 声明可用性，并为外部 Team Authority 定义发布顺序。
- 代价：旧 `goal`/`area` Tag 与运行中 Project 需要显式迁移和可恢复收口。
- 风险：若只增加 `types[]` 展示而不在写路径 fail closed，会得到装饰性类型系统；这是发布阻断项。
- 风险：若 Type Role 直接拥有 Project 数据写权威，会恢复多写者；所有写仍必须调用 Project owner Tools。

详细设计和执行顺序见
[`../briefs/project-type-role-detailed-design.md`](../briefs/project-type-role-detailed-design.md) 与
[`../briefs/project-type-role-implementation-plan.md`](../briefs/project-type-role-implementation-plan.md)。
