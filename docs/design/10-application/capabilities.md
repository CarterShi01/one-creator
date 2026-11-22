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

OC 不转发外部 MCP 工具：内置成员名下经 gateway 转发到外部服务的 Tool 与绑定已于 2026-11 删除。
成员的 `connectors` 只记录它需要的外部连接器名，由 Agent 所在的机器自行安装；
「系统 › 外部工具」因此始终为空。

## 2. 模块内动作

动作定义分成 `capabilities/<module>/actions.py` 与邻接的 `actions/<name>.md`：
声明提供 `ref/module/name/title/sentence/target`，正文是 Agent 打开后读取的操作过程。
`Action.__post_init__` 检查短句包含稳定 ref、目标占位符匹配，并禁止跨模块 `uses`。
同一个声明同时进入所属 Role 和 `GET /v1/actions` 的按钮目录。
声明还带功能区字段：`kind`（`agent` 复制短句，`direct` 由页面执行）、`group`
（new/use/organize/review）、中文 `hint`、`order`。`direct` 动作必须有 `command`
（`<module>.<name>`），没有短句和 `uses`，不生成 Skill、不增加 MCP 节点；
`available=False` 的声明不进目录（如依赖尚不存在的连接范围操作的「改名」「断开」）。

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
- `oc_app/tests/check_actions.py:1`：声明、按钮和实际编译树的一致性。
