---
doc: design
title: "Team 元模型 — Business Role、资源绑定与 Hand 适用范围"
status: current
canon: team-abstraction
domains: [team]
adrs: ["0113", "0112", "0102", "0034", "0036", "0077", "0081"]
last_reconciled: "2026-08-15"
---

# Team 元模型

Team 是用户积累的领域经验，不是安装器，也不是 System Role 的容器。它与 Goal、Project、WorkItem
一样属于 Domain 层；它额外提供一份可被 Agent Profile 编译器消费的 Business Role 公共视图。

## 1. Team 拥有什么

Team 的受保护核心由五部分组成：

- `Role`：业务身份、描述、正文和执行偏好；
- `Skill`：用户沉淀的业务方法；
- `Resource`：Role 需要的逻辑 MCP/插件依赖；
- `Binding`：用 selector 把 Resource 配给 Role；
- `Hand`：Business Role/Resource 的适用范围和默认执行席位。

Team 不拥有 command、hook、System Profile、平台文件路径、endpoint 展开、安装状态或 Runner。

## 2. 节点、资源与稳定身份

- Role 是节点，稳定引用为 `agent://<role>`。
- 可绑定的资源闭集是 `skill / mcp / cc-plugin`。
- Role 与资源不是同一种对象：Role 使用资源，资源不能被派卡。
- `team/core/roles/<role>.md` 是 Role 正文；`roster.yaml` 保存身份、描述、labels 与 binding。
- `catalog.yaml` 保存资源描述符；真正的 MCP wire binding 在 Brain manifest，原生安装在 Distribution。

`command` 与 `hook` 已从 Team 资源闭集移出。用户入口正文位于
`distribution/entrypoints/specs/`；生命周期实现位于 `distribution/lifecycle/`。

## 3. 两根硬轴

Team 保留 `hand` 和 `project` 两根硬轴：

| 轴 | 回答的问题 | 示例 |
|---|---|---|
| `hand` | 这个 Business Role/Resource 适用于哪类执行环境 | `hermes`、`claude-code`、`codex`、`*` |
| `project` | 它适用于哪个项目边界 | `*` 或项目 slug |

`division`、`tier`、`tags` 是治理标签。新增标签不改变公共协议；新增硬轴则是架构变更，必须同步
resolver、schema、Agent Profile projector 与测试。

## 4. Selector 与就近覆盖

Binding 用同一套 selector 表达全局、分组和单 Role 配置：

```yaml
bindings:
  - give: {mcp: github}
    select: division ~ engineering and hand != hermes
  - give: {skill: architecture-review-rubric}
    select: name == architect
```

更具体的 selector 覆盖更泛的 selector。解析在 Team 公共 resolver 内完成，输出已经展开的 Role view；
Agent Profile 不复制 selector 算法，Distribution 更不读取 roster。

## 5. Hand 的精确含义

`hand` 决定 Business Role 的适用范围，因此一直保留在 Team core。Hermes、Claude Code、Codex 是
平级 Hand；Hermes 具有 resident provider 生命周期，但不是 Brain、Storage 或业务 authority。

Hand descriptor 不再声明文件落点和安装脚本。平台能力、降级策略与原生发现方式属于
`distribution/targets/*.yaml`。这避免 Team 随 Claude/Codex/Cursor 的版本变化而变化。

## 6. 公共出口

其他模块只能经 `team.api`、`TeamManager` 与 resolver 的公共 view 读取 Team：

```text
team/core truth
      │
      ├─ TeamManager → DomainSurface(team)
      └─ team.api role_views/resources
                    │
                    ▼
          Agent Profile business projector
```

Brain 可以为了 Team 业务读写调用 TeamManager，但不能读取 Team 的安装产物；Distribution 不能读取
Team 源码。Agent Profile 是唯一把 Business Role 编译成可分发身份的消费者。

## 7. 与 System Profile 的关系

System Profile 不先生成到 Team。各 Domain 的 `OperatorSpec` 直接进入 Agent Profile system projector；
Team 只进入 business projector。两路在 `AgentProfileRelease` 合并，因此不存在 Domain → Team → Brain
的循环，也不需要把一级公民操作伪装成 Team Business Role。

## 8. 不变量

1. Team core 的 Role/Skill/Resource/Binding/Hand 抽象保持稳定。
2. Team 不导入 Agent Profile、Brain 或 Distribution。
3. Team 不包含 command/hook/materialize/install 代码。
4. `team.api.role_views()` 与 Business Profile requirements 必须逐 Role 等价。
5. 删除 Role/Resource 只改变业务真相；安装侧只由 Distribution ledger 精确 prune 已认领文件。

验证入口：

```bash
python3 team/team-ops/validate.py
python3 team/team-ops/check_doc_drift.py
python3 agent-profile/ops/validate.py
```
