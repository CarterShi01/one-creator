---
doc: design
title: "Runtime 与 Architecture MCP"
status: current
summary: "Runtime 暴露五个渐进发现及调用工具，独立 Architecture 只有三个披露工具；稳定 ref、展示语言与资源授权分别处理。"
canon_ref: interfaces
last_reconciled: "2026-11-23"
owns: [mcp]
---

# Runtime 与 Architecture MCP

[Contexture](../glossary.md#contexture) 把
[Role](../glossary.md#role)、[Skill](../glossary.md#skill)、Tool 与
[Resource](../glossary.md#resource) 编译成渐进披露协议。
它不为每个业务节点注册一个平铺的 MCP wire tool。

## 1. 两个独立入口

| 项目 | Runtime | Architecture |
|---|---|---|
| 默认内部监听与路径 | `:8932 /mcp` | `:8933 /architecture/mcp` |
| 编译入口 | `bootstrap.application.app` | `architecture.compile_architecture` |
| gateway tools | discover / inspect / open / invoke_read_only / invoke | discover / inspect / open |
| prompts | `goto` | `brain`、`goto` |
| 数据服务 | 绑定 Runtime 服务对象图 | 不绑定 Runtime |

wire 名称的完整前缀为 `contexture_`，例如 `contexture_invoke_read_only`。
默认内部端口不是桌面应用对外端口承诺；地址由实际部署配置决定。
原生实例没有启动独立 Architecture，也没有打包其完整运行内容；
表中描述 Host 的实现合同，不承诺默认桌面安装即可连接第二个服务。
Architecture 的 `brain` 打开 `one-creator-system/brain` 供架构阅读，
不取得业务执行权。

## 2. Runtime 稳定能力树

六个根为 `agent/project/work/team/automation/account`，各对应一个业务模块；Audit 与 System 没有根。
动作在所属 owner 的 Role 内，例如 `agent/inventory`、`project/organize`、`automation/review`。
Work 的任务、规划、领取和执行分开披露，不能把它们称为另一个 Task API 或 Brain 命令总线。

- `agent`：Agent 的名册、自述与会话（`agent/list-session-targets`、`list-sessions`、`get-session`、
  `submit-session`、`decide-session`、`resume-session`；对话当场写完后用 `record-session` 登记这次会话产出了什么）。
- `team`：团队管理是根下的普通 Tool（`team/list-roster`、`team/get-role` 等）与两个 Skill
  `team/inspect-team`、`team/govern-team-change`；成员是子 Role。
- `automation`：子 Role `inbox`（消息与处置）、`router`（中控）、`sources`（外部事件）、
  `reports`（Agent 上报的 Provider、定时定义与运行），以及 Skill `review` 与 `personal-assistant`。

Agent 的典型路径是 discover 根、open 目标 Role、需要时 inspect 候选结构，
再 open Skill 或通过相应 invoke 调用 Tool。
`project://index` 打开项目列表；`resident://manifest` 提供消毒后的常驻能力摘要，open 的是 `automation/reports/manifest`。
完整 ref 及节点数量由 [生成图谱](mcp-role-map.md) 提供，不手抄第二棵树。

搬到新路径的节点沿用原节点 id（`tools/architecture/generate_graph_seed.py` 的 `RENAMED_REFS`），
所以托管团队图里已批准的改动和从这些节点绑出的工具在核心升级后仍然有效；
用户从已经不存在的 Tool 绑出的工具会让核心升级被拒并报出（`bound_to_retired`）。

## 3. 身份、选择和语言

[Host](../glossary.md#host) 校验凭据后把
[principal](../glossary.md#principal) 绑定到一次调用；
owner 再执行资源权限。Runtime 准入要求 hand 或 oauth_mcp 且有 oc:mcp，
Architecture 使用 architecture / oc:architecture 的独立范围。

`Contexture-Select` 可收窄本次披露，`contexture_select` claim 是凭据上限；
未携带该 claim 的已获准凭据使用完整 ceiling。
选择不扩大资源授权，隐藏能力也不等于删除业务数据。

被指定为中控的连接的上限是三个精确路径 `automation/inbox`、`automation/router`、`automation/review`
（`ROUTER_SURFACE`），看不到外部事件、上报和个人助理。
令牌声明与请求头里的选择器先经一张只读别名表（`graph_selection.SELECTOR_ALIASES`）改写：
`information` → `automation/sources`，`resident` → `automation/reports`，`reconciliation` → `agent`，
`team/ops` → `team`，`automation` 下的消息 Tool → `automation/inbox`，`audit` 被丢弃；
别名只作用于选择器，不出现在披露树里。

中文/英文 presentation 改变标题和说明，不改变稳定 ref、参数或权限。
编译树证明声明存在，gateway 连接、Provider 和存储可用性需分别验证，
不能因 discover 成功就宣称全部能力可执行。

## 代码证据

- `oc_app/bootstrap/application.py:1`：Runtime roots 与 resources。
- `oc_app/hosts/service/mcp.py:1`：wire 构建和披露 ceiling。
- `oc_app/bootstrap/graph_selection.py:1`：选择器别名表。
- `oc_app/bootstrap/authentication.py:1`：中控连接的上限。
- `oc_app/bootstrap/presentation.py:1`：本地化展示。
- `oc_app/architecture/application.py:1`：独立编译。
- `oc_app/architecture/prompts.py:1`：Brain Prompt。
- `oc_app/hosts/architecture/service.py:1`：路径与独立准入。
- `deployment/native/services.py:1`：原生实例服务选择。
- `oc_app/architecture/mcp-role-map.v2.json:1`：生成工具面基线。
