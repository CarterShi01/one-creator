---
doc: design
title: "能力声明与渐进披露"
status: current
summary: "Role、Skill、Tool 和 Resource 形成可编译的能力树；资源动作在 owner module 内声明，不形成第二个执行中枢。"
canon_ref: application
last_reconciled: "2026-11-23"
owns: [capability-model]
---

# 能力声明与渐进披露

[Contexture](../glossary.md#contexture) 的 [Role](../glossary.md#role) 组织责任，
[Skill](../glossary.md#skill) 承载过程，Tool 暴露有 schema 的操作，
[Resource](../glossary.md#resource) 提供稳定资源地址。
[Capability](../glossary.md#capability) 是这些节点的组合，不是独立的数据 owner。

## 1. 声明与执行分离

内部 Tool 从注入的服务取得 [Module API](../glossary.md#module-api)，由模块执行授权、状态校验和写入。
例如 `work/list-tasks` 调用 `work_api.list_tasks`，`work/claim/next-task` 调用 `work_lease_api.next_task`。
只读声明用于协议表达，不能代替用例内部的授权。

OC 不转发外部 MCP 工具：内置成员名下没有经 gateway 转发到外部服务的 Tool，也没有外部绑定。
成员的 `connectors` 只记录它需要的外部连接器名，由 Agent 所在的机器自行安装。

## 2. 模块内动作

动作定义分成 `capabilities/<module>/actions.py` 与邻接的 `actions/<name>.md`，怎样写见
[动作写作规范](../30-interfaces/action-writing.md)：Agent 读的文字（共用开头 `ENTRY`、流程、`description`）是英文，
客户端显示的 `title`、`hint`、`sentence` 是中文；流程点名的本模块 Tool 必须都在 `uses` 里，`check_actions` 检查。
声明提供 `ref/module/name/title/sentence/target`，正文是 Agent 打开后读取的操作过程。
`Action.__post_init__` 检查短句包含稳定 ref、目标占位符匹配，并禁止跨模块 `uses`。
同一个声明同时进入所属 Role 和 `GET /v1/actions` 的按钮目录。
声明还带功能区字段：`kind`（`agent` 复制短句，`direct` 由页面执行）、`group`
（new/use/organize/review）、中文 `hint`、`order`，以及 `icon`（`ui/enterprise/ActionIcon` 里的图标名）、
`prominent`（在组里画成大动作）、`variants`（交给 Agent 的动作的几种做法，第一种就是默认、与 `sentence` 相同；
只有 procedure 写明了这种做法才登记）、`requires`（选中对象必须成立的条件，名字取自前端合同 `ACTION_CONDITIONS`，
交给 Agent 的动作只能用「适用」类条件）、`danger`（只用于直接执行、不能撤销或会中断执行的操作）。`direct` 动作必须有 `command`
（`<module>.<name>`），没有短句和 `uses`，不生成 Skill、不增加 MCP 节点；
`available=False` 的声明不进目录。
`target` 是动作所在的位置：空表示模块的集合，`project`、`task`、`agent`、`member` 表示选中的那种对象。
一条声明只有一个位置，集合与对象上的同类动作是两条声明（`work/take` 与 `work/take-task`）。

| 模块 | 集合上的动作 | 对象上的动作 |
|---|---|---|
| `project` | Agent：新建项目、整理全部、组合审查 | Agent：记下对话、新建子项目、带上开工、拆成任务、整理、合并、提炼；直接：新建一页、上传、编辑、移动、回收、暂停、继续、归档、历史 |
| `work` | Agent：规划、去领任务、整理；直接：新建任务 | Agent：领这个任务、拆成子任务（都只对没完成的任务出现）、讲讲结果；直接：补充说明、改状态、暂停、停止（有 Agent 在做时才可用）、换到当前版本（只在派发报 `upgrade_required` 时出现）、归档 |
| `agent` | 直接：接入 Agent | Agent：盘点自己、接着上次干、归档当前对话、扫描 Session、准备归档、归档所选；直接：改名、断开（按 OAuth client，`POST /v1/account/agents/{rename,disconnect}`；只对 MCP 登录接入的 Agent 出现） |
| `team` | Agent：招新成员、沉淀能力、问问谁合适、组织讨论、整理团队（全面整理 / 只查重叠 / 只查过时）、盘点缺什么 | Agent：让它来做、给它沉淀能力；直接：编辑、历史版本（都只对已接纳的成员出现） |
| `automation` | Agent：审阅 | — |

目录共 50 条声明：29 条交给 Agent（各是所属 Role 下的一个 Skill）、21 条直接执行，全部可用、全部进目录。
不是按钮的 Skill 也挂在所属根下：`team` 根的 `inspect-team`、`govern-team-change`（团队管理的读与改，配合根下的
`team/list-roster`、`team/get-role` 等 Tool），`automation` 根的 `personal-assistant`（个人助理的做法）。
`GET /v1/actions` 不带 `kind` 时只返回交给 Agent 的动作，已安装的旧客户端只认这一种；功能区带 `kind=all`。

写前征得同意是动作过程的行为要求；它不是审批记录、租约或服务端授权令牌。
过程不能凭文字绕过资源权限。删除建议与实际工具能力也应分开：
动作入口要求 Agent 不删内容；移动与回收只有页面接口，回收进空间历史，恢复走空间历史。

## 3. 按接收者披露

Agent 先 discover 看根，open 读取所选 Role，再打开所需 Skill 或调用 Tool，
不需要预装全部团队正文或项目文档。`Contexture-Select` 允许缩小本次可见面；
凭据中的 `contexture_select` 是服务端验证的上限。选择只收窄披露，不扩大业务权限。

Runtime 和 Architecture 各有独立树；后者引用 Runtime ref 只是结构证据，不取得调用权限。
机器可读完整树保存在 `oc.mcp-role-map/2` 聚合产物中，业务能力是否可用仍需调用时验证。

## 代码证据

- `oc_app/capabilities/work/role.py:1`：Tool 到模块公开面的翻译。
- `oc_app/capabilities/actions.py:1`：动作声明、入口和本模块依赖约束。
- `oc_app/capabilities/action_catalog.py:1`：五类动作聚合。
- `oc_app/hosts/service/mcp.py:1`：披露选择与凭据上限。
- `oc_app/tests/check_actions.py:1`：声明、按钮和实际编译树的一致性。
