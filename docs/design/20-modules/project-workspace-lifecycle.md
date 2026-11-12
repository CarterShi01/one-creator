---
doc: design
title: "Project Workspace 生命周期"
status: current
summary: "Project Binding、WorkspaceInstance 与 ProjectWorkspace 分别表达目录授权、目录可用性和 Project 当前选中的目录。"
canon_ref: modules
last_reconciled: "2026-11-12"
---

# Project Workspace 生命周期

术语索引：[Application](../glossary.md#application)、
[principal](../glossary.md#principal)、[canon](../glossary.md#canon)。

> **2026-11-12 更新（[ADR 0158](../../adr/0158-actions-belong-to-the-module-that-owns-the-resource.md)）**：Project 目录绑定已删除。
> 不再签发 binding ticket，没有 `oc project apply`、`/project bind` 和 `project/issue-project-binding`；
> 创建 Project 不再要求目录。下文关于「签发绑定、必填绑定、重新绑定」的段落是历史记录。
> 现状：此前已应用的 receipt 仍被 Workspace 读取和撤销；`oc workspace observe` 仍可登记 `observed` 目录，
> 但没有新的 receipt，目录不能再升为 `bound` 或被确认。

Project、机器上的目录与 Project 当前选中的目录是三个不同对象。它们共享稳定引用，不能共享一套隐含状态机。

所有入口在解析 Workspace、签发 Binding 或选择目录前，先由 Authorization 对当前
Tenant 的 `project://<slug>` ResourceScope 作实时裁决。Project Membership 决定主体能否进入这条生命周期；
Binding receipt 只证明已获准 Project 与机器目录之间的关系，不能授予 Project 访问。恢复或重放必须携带原始
主体、Tenant 和 Project scope 并重新授权；Authorization 不可用时不得回退到 receipt、owner_ref
或 Token 中的历史 Project 列表。

## 三层模型

| 层 | 权威对象 | 作用 |
| --- | --- | --- |
| 目录身份 | Project Binding receipt | 证明 `Project × Machine × canonical root` 的授权关系 |
| 目录实例 | `workspace_instance` | 记录这个根目录最近何时被 OC Client 明确观察 |
| 选中目录 | `project_execution_workspace` | 从可用实例中选出 Project 当前的主目录 |

Project 只能由 Agent 创建，并且创建时必须绑定至少一个目录。默认值是发起创建的 Agent 当前目录，用户也可以在确认时改选同一机器上的其他目录；“当前目录”只是默认输入，不是持续变化的隐式关系。一个 Project 可以在不同机器上拥有多个已绑定 Workspace。

`project/create-project` 先冻结 Project 草案和本机检查结果，但不公开提交 Project。OC Client 应用 ticket、回传 receipt 成功后才提交 Project；随后同一次 Client 操作登记 Workspace，首次有效绑定自动成为选中目录。因此中断的创建只留下可重试的短期 ticket，不产生可见的无目录 Project。

目录与执行 Agent 的关系由 Agent 声明：Agent 在 `work/claim` 的 `register-agent` 里列出自己服务的 Project，
通常就是它所在机器上已绑定目录的 Project。Work 领任务时不读取 `project_execution_workspace`，也不检查机器是否在线；
OC 不为 Project 创建或命名 Agent 会话。见 [工作系统](work.md#多机器)。

迁移兼容：receipt 机制上线前已经存在的 `confirmed + active` ProjectWorkspace，可作为其完全相同 Machine、路径、fingerprint 和 workspace ref 的导入绑定证据。只兼容这一条既有路由；新增 Workspace 仍必须走 Agent Project Binding。

`oc workspace observe` 仍可用于刷新新鲜度，但新建主流程不要求用户单独运行它。`/project bind` 只用于既有 Project 的迁移、恢复或同步，不能绕过创建时的必填绑定。

## 状态轴

WorkspaceInstance 同时暴露三个正交事实：

- `verification=observed|bound`：是否存在匹配的 applied Project Binding receipt；
- `lifecycle_state=active|revoked`：该身份是否仍允许新工作；
- `availability=available|stale|revoked`：由 lifecycle 与 `last_seen_at` 派生的新鲜度。

只有 `bound + active + available` 才产生 `eligible=true`，才可被选为 Project 的选中目录。

ProjectWorkspace 使用 `lifecycle_state=active|retired`。撤销当前被选中的 Workspace 时保留旧路由文档，但将其退休；`resolve_confirmed` 同时复核路由状态和 Workspace 当前准入资格，对退休、撤销、过期或缺失实例 fail closed。

## 状态迁移

```text
unbound
  └─ create review (Project draft + inspected root)
       └─ Project Binding receipt applied → Project committed
            └─ Client auto-observe → bound + active + available
                 ├─ first binding auto-selects → ProjectWorkspace(active)
                 ├─ time passes → stale
                 │                  └─ observe → available
                 └─ revoke → Workspace(revoked)
                              + receipt(revoked)
                              + selected route(retired)
```

重新绑定同一个 Machine/root 会生成新 receipt，并撤销该根目录之前仍 applied 的 receipt。这样旧 `.oc/project` 锚不能在 Project 切换后重新激活历史授权。

## 同一能力、不同入口

Cockpit 和 Agent MCP 不能各自实现业务规则。

| 能力 | Cockpit 入口 | Agent MCP 入口 | 共享应用用例 |
| --- | --- | --- | --- |
| 创建 Project | 不提供 | `project/create-project`（动作 `project/create`） | `ProjectApplication.upsert_project` |
| 查看目录 | Project 详情列出已有可用 Workspace | `project/list-project-workspaces` | `ProjectWorkspaceApplication.list_workspace_instances` |
| 维护/撤销目录 | 不提供日常操作面 | `project/select-project-workspace` / `project/revoke-project-workspace` | `ProjectWorkspaceApplication` |
| 本机登记 | 不提供 | `oc workspace observe` | `ProjectWorkspaceApplication.observe_workspace` |

本机登记不做成远端 MCP tool：canonical cwd 与 Client Machine 身份必须由目标机器的 client-device credential 提供。Agent 可以触发本机命令，但不能向服务端自由填写绝对路径冒充观察。

## 撤销与历史

撤销是准入变化，不是历史删除：

- 已有记录继续保留原 Workspace ref；
- 该 Workspace 不能再被选为选中目录；
- applied binding receipt 变为 `revoked`，保留 receipt 与撤销人、时间、原因；
- 当前 ProjectWorkspace 变为 `retired`；
- 重新启用必须由 Agent 重新绑定；Client 自动登记，重新选择目录仍需显式生命周期操作。

机器离线不撤销目录身份；超过观察期限后目录显示为 stale。

## 并发与审计

所有选择和撤销写操作要求 `expected_revision`。revision 不匹配时必须停止，调用方回读后重新确认，不能盲目重放。

绑定 ticket 是短时一次性授权；receipt、WorkspaceInstance 和 ProjectWorkspace 是耐久审计事实。Cockpit 与 MCP 写入口都经过同一权限检查、CAS、审计和 fail-closed 规则。

代码锚点：`oc_app/modules/project/adapters/objectdb_binding_repository.py`（只读取与撤销旧回执）、
`oc_app/modules/project/application/workspace.py`、
`oc_app/modules/project/adapters/objectdb_workspace_repository.py`。
