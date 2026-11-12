---
doc: design
title: "能力声明与渐进披露"
status: current
summary: "Role、Skill、Tool 和 Resource 形成可编译的能力树；资源动作在 owner module 内声明，不形成第二个执行中枢。"
canon_ref: application
last_reconciled: "2026-11-12"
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

外部 MCP 的合同由 `team/external_mcp/contracts` 和生成的绑定声明提供，
经共享 Channel 的 gateway 调用。目录中存在连接声明只证明预期接口，不证明连接或凭据可用；
外部错误与状态必须由 gateway 的观测返回。

## 2. 模块内动作

动作定义分成 `capabilities/<module>/actions.py` 与邻接的 `actions/<name>.md`：
声明提供 `ref/module/name/title/sentence/target`，正文是 Agent 打开后读取的操作过程。
`Action.__post_init__` 检查短句包含稳定 ref、目标占位符匹配，并禁止跨模块 `uses`。
同一个声明同时进入所属 Role 和 `GET /v1/actions` 的按钮目录。

写前征得同意是动作过程的行为要求；它不是审批记录、租约或服务端授权令牌。
过程不能凭文字绕过资源权限。删除建议与实际工具能力也应分开：
动作入口要求 Agent 不删内容，而 Project 的公开资源 API 本身包含回收与恢复。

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
- `oc_app/capabilities/team/external_mcp/binding.py:1`：外部工具绑定。
- `oc_app/tests/check_actions.py:1`：声明、按钮和实际编译树的一致性。
