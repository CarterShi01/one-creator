---
doc: design
title: "团队 — team-as-code 与 Business Role×Hand 模型"
status: current
canon_ref: team-abstraction
domains: [team]
adrs: ["0113", "0112", "0110", "0037", "0036", "0034", "0025", "0007"]
last_reconciled: "2026-08-15"
---

# 团队（team-as-code）

Team 是用户积累的业务经验：Business Role、业务 Skill、逻辑资源绑定与 Hand 适用范围。它是可审查、
可版本化的 Domain truth，不是某个平台安装目录的镜像。

## 1. 三个相互独立的问题

| 问题 | authority |
|---|---|
| 业务上“谁擅长什么、边界是什么” | Team Role/Skill/Binding |
| Agent 看到的统一身份和要求 | Agent Profile |
| 文件如何落进 CC/Codex/Hermes | Distribution |

System Role 不在 Team roster。Goal/Project/WorkItem/Infra/Team 等 Domain Manager 的系统操作身份由
`OperatorSpec → Agent Profile system projector` 直接生成。

## 2. Role 与 Hand

Role 回答“谁、做什么”；Hand 回答“在哪种 agent runtime 执行”。每个 Business Role 显式声明
`hand` 与 `project`，Hermes/Claude Code/Codex 都走相同模型。Hermes 的 resident 生命周期不会把它
变成 Brain 或业务单写者。

## 3. 真相到安装态

```text
team/core/roster.yaml + roles/*.md + catalog.yaml
                    │ team.api public views
                    ▼
          AgentProfileRelease (business)
                    │
                    ├──────── McpClientManifest (Brain)
                    ▼
             Distribution packages
       ┌────────────┼────────────┐
       ▼            ▼            ▼
 Claude plugin   Codex plugin   Hermes profiles
```

Team 不生成 `.claude`、`.codex` 或 Provider Home 文件；也不持有 command/hook。安装态只记录在
`~/.oc/installations/<target>/user.json`，并由 Distribution owner ledger 管理。

## 4. 业务角色

- `team-consult`：只读咨询，不落卡。
- `team-discuss`：主持业务议事并产 memo，不获得系统写 authority。
- `cto` 等规划 Role：草拟 DAG，经确认后调用 Brain `team_commit`。
- `oc-revolution`：业务层自我演进建议，落地仍走正常变更链。

`team-builder`、`infra-manager` 等是 System Profile，policy/skill 位于 `agent-profile/system/`，不是
Team Business Role。

## 5. 治理与发布

修改 Team 后按以下链路：

```bash
python3 team/team-ops/validate.py
python3 agent-profile/ops/compile.py
python3 agent-profile/ops/validate.py
python3 distribution/package/build_release.py
python3 distribution/tests/selftest_v2.py
```

本机 Hermes 的高频管理可经 `team_apply` 调用同一条公共链；其他 Hand 运行 `oc sync`。删除/合并
Role 时，Team 只表达业务变化，Distribution reconcile 负责精确收敛已认领安装文件。

## 6. 不影响既有 Domain 派生关系

`TeamManager` 仍从 `domain.Manager` 派生，和 GoalManager、ProjectManager 等遵守同一 Definition/
Operation/Resource 协议。新增 Agent Profile 没有改变 Domain kernel；它只消费 DomainSurface operator
与 Team public business view。

相关 Canon：

- [Team 元模型](team-meta-model.md)
- [Agent 接口编译架构](agent-interface-compilation.md)
- [多 Hand 平台投影](platform-projection.md)
- [顶层模块架构](top-level-module-architecture.md)
