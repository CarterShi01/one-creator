# Project Workspace 生命周期

Project、机器上的目录、运行现场和自动化路由是四个不同对象。它们共享稳定引用，不能共享一套隐含状态机。

## 三层模型

| 层 | 权威对象 | 作用 |
| --- | --- | --- |
| 目录身份 | Project Binding receipt | 证明 `Project × Machine × canonical root` 的授权关系 |
| 目录实例 | `workspace_instance` | 记录这个根目录最近何时被 OC Client 明确观察 |
| 执行路由 | `project_execution_workspace` | 从可用实例中选择 Project 自动化的当前物理落点 |

Project 创建不自动绑定调用者的当前目录。创建流程只有在用户明确选择“绑定当前目录”时才继续 Project Binding；之后也可以通过 `/project bind <slug>` 单独完成。

`oc workspace observe` 只登记当前目录，不创建绑定授权，也不启动 Agent。`oc agent` 的新建现场路径可以顺带调用同一个 Client observation，但它不是绑定入口。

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
  └─ Project Binding receipt applied
       └─ oc workspace observe
            └─ bound + active + available
                 ├─ select → ProjectWorkspace(active)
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
| 查看目录 | `GET /api/runtime/workspaces` | `project/list-project-workspaces` | `ProjectWorkspaceApplication.list_workspace_instances` |
| 选择自动化目录 | `PUT /api/projects/{project}/workspace action=select` | `project/select-project-workspace` | `ProjectWorkspaceApplication.select_workspace` |
| 撤销目录 | `PUT /api/projects/{project}/workspace action=revoke` | `project/revoke-project-workspace` | `RuntimeCenterApplication.revoke_project_workspace` |
| 签发绑定 | Agent 内 `/project bind` | `project/issue-project-binding` | `ProjectBindingApplication.issue` |
| 本机登记 | `oc workspace observe` | OC Client 本机命令 | `ProjectWorkspaceApplication.observe_workspace` |

本机登记不做成远端 MCP tool：canonical cwd、Client Machine 身份和 Provider Host 映射必须由目标机器的 client-device credential 提供。Agent 可以触发本机命令，但不能向服务端自由填写绝对路径冒充观察。

## 撤销与历史

撤销是准入变化，不是历史删除：

- 已存在的 Session、Task、Attempt 继续保留原 Workspace ref；
- 禁止该 Workspace 创建新 Session；
- applied binding receipt 变为 `revoked`，保留 receipt 与撤销人、时间、原因；
- 当前 ProjectWorkspace 变为 `retired`；
- Project automation policy 关闭，阻止产生新 Attempt；
- 重新启用必须重新绑定、重新观察、重新选择路由。

Project archived 时禁止创建新 Project Session。机器离线不撤销目录身份；实时 Session 创建会因 Host offline 失败，超过观察期限后目录另行显示为 stale。

## 并发与审计

所有选择和撤销写操作要求 `expected_revision`。revision 不匹配时必须停止，调用方回读后重新确认，不能盲目重放。

绑定 ticket 是短时一次性授权；receipt、WorkspaceInstance 和 ProjectWorkspace 是耐久审计事实。Cockpit 与 MCP 写入口都经过同一权限检查、CAS、审计和 fail-closed 规则。
