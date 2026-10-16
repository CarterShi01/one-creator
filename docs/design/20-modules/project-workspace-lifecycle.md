---
doc: design
title: "Project Workspace 生命周期"
status: current
summary: "Project Binding、WorkspaceInstance 与自动化路由分别表达目录授权、现场可用性和默认执行落点。"
canon_ref: modules
last_reconciled: "2026-10-15"
---

# Project Workspace 生命周期

术语索引：[Application](../glossary.md#application)、[Host](../glossary.md#host)、
[principal](../glossary.md#principal)、[canon](../glossary.md#canon)。

Project、机器上的目录、运行现场和自动化路由是四个不同对象。它们共享稳定引用，不能共享一套隐含状态机。

所有入口在解析 Workspace、签发 Binding、创建 Session 或选择自动化路由前，先由 Authorization 对当前
Tenant 的 `project://<slug>` ResourceScope 作实时裁决。Project Membership 决定主体能否进入这条生命周期；
Binding receipt 只证明已获准 Project 与机器目录之间的关系，不能授予 Project 访问。异步执行必须携带原始
主体、Tenant 和 Project scope，恢复或重放时重新授权；Authorization 不可用时不得回退到 receipt、owner_ref
或 Token 中的历史 Project 列表。

## 三层模型

| 层 | 权威对象 | 作用 |
| --- | --- | --- |
| 目录身份 | Project Binding receipt | 证明 `Project × Machine × canonical root` 的授权关系 |
| 目录实例 | `workspace_instance` | 记录这个根目录最近何时被 OC Client 明确观察 |
| 执行路由 | `project_execution_workspace` | 从可用实例中选择 Project 自动化的当前物理落点 |

Project 只能由 Agent 创建，并且创建时必须绑定至少一个目录。默认值是发起创建的 Agent 当前目录，用户也可以在确认时改选同一机器上的其他目录；“当前目录”只是默认输入，不是持续变化的隐式关系。一个 Project 可以在不同机器上拥有多个已绑定 Workspace。

`project/create-project` 先冻结 Project 草案和本机检查结果，但不公开提交 Project。OC Client 应用 ticket、回传 receipt 成功后才提交 Project；随后同一次 Client 操作登记 Workspace，首次有效绑定自动成为默认自动化路由。因此中断的创建只留下可重试的短期 ticket，不产生可见的无目录 Project。

手动 Project Session 不被默认自动化路由锁死。Cockpit 列出该 Project 所有 `bound + active + available` Workspace，用户为本次 Session 选择一个；Cockpit 只消费现有绑定，不能创建、切换或撤销绑定。`project_execution_workspace` 继续服务自动化默认路由。

新建的手动 Project Session 不把 Project 名称写成 Session 标题。OC 只用 `oc.project` label 和 Runtime Context 保存稳定归属；可变的展示标题由 Omnigent 在第一条用户消息到达时生成。这样同一 Project 下的多个现场按实际工作内容区分，标题修改也不会影响 Project、Workspace 或恢复关系。

迁移兼容：receipt 机制上线前已经存在的 `confirmed + active` ProjectWorkspace，可作为其完全相同 Machine、路径、fingerprint 和 workspace ref 的导入绑定证据。只兼容这一条既有路由；新增 Workspace 仍必须走 Agent Project Binding。

`oc workspace observe` 仍可用于刷新新鲜度，但新建主流程不要求用户单独运行它。`/project bind` 只用于既有 Project 的迁移、恢复或同步，不能绕过创建时的必填绑定。

## 状态轴

WorkspaceInstance 同时暴露三个正交事实：

- `verification=observed|bound`：是否存在匹配的 applied Project Binding receipt；
- `lifecycle_state=active|revoked`：该身份是否仍允许新工作；
- `availability=available|stale|revoked`：由 lifecycle 与 `last_seen_at` 派生的新鲜度。

只有 `bound + active + available` 才产生 `eligible=true`，可创建新的人工 Project Session，也可被选为自动化路由。Provider Host 是否在线仍在创建 Session 时实时验证，不能由旧 Workspace 记录代替。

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
                              + automation disabled
```

重新绑定同一个 Machine/root 会生成新 receipt，并撤销该根目录之前仍 applied 的 receipt。这样旧 `.oc/project` 锚不能在 Project 切换后重新激活历史授权。

## 同一能力、不同入口

Cockpit 和 Agent MCP 不能各自实现业务规则。

| 能力 | Cockpit 入口 | Agent MCP 入口 | 共享应用用例 |
| --- | --- | --- | --- |
| 创建 Project + 必填绑定 | 不提供 | `project/create-project` | `ProjectApplication.create_project_with_binding` |
| 查看目录 | Cockpit 为本次 Session 列出已有可用 Workspace | `project/list-project-workspaces` | `ProjectWorkspaceApplication.list_workspace_instances` |
| 维护/撤销目录 | 不提供日常操作面 | `project/select-project-workspace` / `project/revoke-project-workspace` | `ProjectWorkspaceApplication` / `RuntimeCenterApplication` |
| 签发绑定 | Agent 内 `/project bind` | `project/issue-project-binding` | `ProjectBindingApplication.issue` |
| 本机登记 | 不提供 | `oc project apply` 自动触发 | `ProjectWorkspaceApplication.observe_workspace` |

本机登记不做成远端 MCP tool：canonical cwd、Client Machine 身份和 Provider Host 映射必须由目标机器的 client-device credential 提供。Agent 可以触发本机命令，但不能向服务端自由填写绝对路径冒充观察。

## 撤销与历史

撤销是准入变化，不是历史删除：

- 已存在的 Session、Task、Attempt 继续保留原 Workspace ref；
- 禁止该 Workspace 创建新 Session；
- applied binding receipt 变为 `revoked`，保留 receipt 与撤销人、时间、原因；
- 当前 ProjectWorkspace 变为 `retired`；
- Project automation policy 关闭，阻止产生新 Attempt；
- 重新启用必须由 Agent 重新绑定；Client 自动登记，路由迁移仍需显式生命周期操作。

Project archived 时禁止创建新 Project Session。机器离线不撤销目录身份；实时 Session 创建会因 Host offline 失败，超过观察期限后目录另行显示为 stale。

## 并发与审计

所有选择和撤销写操作要求 `expected_revision`。revision 不匹配时必须停止，调用方回读后重新确认，不能盲目重放。

绑定 ticket 是短时一次性授权；receipt、WorkspaceInstance 和 ProjectWorkspace 是耐久审计事实。Cockpit 与 MCP 写入口都经过同一权限检查、CAS、审计和 fail-closed 规则。

代码锚点：`oc_app/modules/project/application/binding.py`、
`oc_app/modules/project/application/workspace.py`、
`oc_app/modules/project/adapters/objectdb_workspace_repository.py`。
