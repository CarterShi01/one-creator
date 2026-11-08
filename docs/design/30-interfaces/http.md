---
doc: design
title: "Human HTTP 合同"
status: current
summary: "Human HTTP 用显式路由把 Cockpit 查询和动作映射到 Module API；没有通用 Tool RPC。"
canon_ref: interfaces
last_reconciled: "2026-10-27"
owns: [human-http]
---

# Human HTTP 合同

术语索引：[Application](../glossary.md#application)、[Hand](../glossary.md#hand)、
[principal](../glossary.md#principal)、[Capability](../glossary.md#capability)。

`HUMAN_ROUTES` 为每个 route 声明 method、path、目标 channel、operation、成功状态和参数 adapter。

| 组 | 主要能力 |
|---|---|
| Work | Project Task create/update/move/archive/comment、dependency、attempt query |
| Hands | Task Session list/get/start/attach/release |
| Goal / Project / Intent | 方向、项目、绑定与规范图 |
| Memory / Notebook / Desk | 按 owner scope 的知识和文件操作 |
| Team / Agent State / Schedule | 人类治理；Provider/Automation/Run/Connection；Schedule 发布受治理触发意图 |
| Operations / Storage / Audit | 声明诊断、健康与收据 |
| Message | principal-scoped list/detail/read/snooze/acknowledge；不提供通用 publish |
| Account / Authorization | `/self`、`/access`、成员邀请/状态、Tenant role、Capability 与 Project Membership 管理 |

GET 必须只读；POST 的成功状态由路由声明。客户端不能指定 Python channel 或任意 operation。认证失败、
授权失败、输入错误和业务冲突分别映射为稳定 HTTP 状态；最终资源授权仍在 Module Application。

## 候选 managed Team HTTP 接线

`bootstrap/graph_http.py` 是明确 opt-in 的真实 request wrapper，不是默认 HTTP 的替代 authority。
`platform/http/operations.py` 统一 QueryController、显式 ModuleRoute 和 authenticated Distribution
material 读取的执行入口。下表是实际同版消费面，不靠 URL 前缀给所有 HTTP 强制 graph 准入：

| 消费面 | 同版来源 |
|---|---|
| Team roster/resources 与 Team/TeamOps 显式路由 | accepted Profile metadata、Skill、construction material |
| Project API 非 public 路由 | Type resolver → Team；public binding/receipt 合同保持原样 |
| Work 查询/显式路由 | planning roster、Task assignee → Team |
| AutomationControl / RuntimeCenter / Reconciliation 显式路由 | Team Profile/Hand/治理的直接或传递 owner port |
| TaskSession / TaskExecution 显式路由 | Work/context 的传递读；不更改 worker/Attempt 冻结 authority |
| authenticated Distribution bundle/target manifest/artifact | 明确注入的 generator 可在同一 owned worker 中读取 accepted material |

普通 managed 响应最多 16 MiB（可明确收窄）、1024 个 ASGI message；超过预算返回 413，不先发送成功。
撤权/identity mismatch 返回现有 forbidden 状态，其他 Graph 失败返回 source_unavailable；
scope 退出执行真实 Core 授权 fence 后才把原 DTO/bytes 发出，不新增业务字段（除已有 optional
`graph_version`）。无限 Notification/Message stream、public launcher/setup、Account/bootstrap、非
catalog 路由保持原分派，不套 indefinitely buffering。

生产 `PrebuiltReleaseCatalog` 仍按 immutable release digest 读 artifact，不在请求中重建包；HTTP pin
不能证明这些预构建包已经被迁移成某代 Graph material。测试使用明确 injected generator、真实
Team/Project/Distribution owner、SQL live access、Account session verifier 和 native Journal/release/runtime，
assignment/material 另有 test-only 显式 API route，不向产品增添通用 RPC。
本轮 raw proof 位于 `docs/verification/devbox-oc-http-20261107-*`：native Journal/SQL/loopback journey
需 parent-run runner 验证，静态 executor/type/lint green 不能替它签收；没有默认 production graph
policy/credential provider、managed accepted revision、部署、worker Attempt 或 Panel migration 的声明。

**2026-11-07 parent2 本地 native 验证增量**：上述 HTTP 待跑项已在真实 native/tmp 完成，
`docs/verification/devbox-oc-http-20261107-parent2/receipt.json` 的 12 个 gate 全部 exit 0/success=true，
其中 HTTP/executor suite 16 tests、相关 Graph suite 40 tests，raw logs 无 skip，source_stable=true。
Parent 另外逐一核对全部 35 个当前 measured input 与 native/graph raw log SHA256。真实
FileJournal、approved graph、LocalServingCoordinator/ManagedRuntime、Account session verifier、
SQL live Authorization 与 Project owner 共同参与；实际 loopback uvicorn HTTP、同步 thread/异步返回、
Project Type/assignment/material、两代发布/旧 request pin、撤权抑制成功、取消/join/drain 已通过。
16 个 suite tests 包含 2 个 executor tests，不把单独 executor gate 重复计为新 journey。
这取代此前仅 static-only 的待跑资格，不扩大为 full WP12、accepted managed revision 或生产签收。
API/configuration 与逐项限制见
`docs/verification/devbox-oc-http-20261107-run1/parent2-qualification.json`；parent1 失败、static5/static8
与 parent2 原始 logs/receipt 保持不变。流/public 路由只绕过 graph pin/buffer，不绕过原有 auth/domain
或 Host 安全检查；没有为无限流宣称新增的逐帧 Graph authority fence。

Account endpoint 先验证 credential 与 live account epoch，再由 Authorization 解析服务端选定 Tenant。`/self`
返回实时 role/capability/project/access revision，不回显 token 静态权限。成员管理要求 `account.manage`；
Tenant role 变更要求 owner；Project members 写入要求该 Project 的 `administer` 动作。不可见 Project 与不存在
资源采用同一拒绝语义，Capability/Membership CAS 冲突不被前端覆盖。

Cockpit 只使用显式 `/v1/resident/*` Human HTTP：列表组合 Provider 与 Automation/Connection，详情按稳定 ref
读取，动作按对象的 `control_mode` 和 `supported_actions` 收窄。宿主的四类 Report 写入只通过 Runtime MCP
typed Tool 暴露，不增加通用 HTTP report 或任意树更新接口。`/v1/schedule/*` 与 Information Connection
接口承担兼容调用；Cockpit 自动化与信息集成页的读取合同统一为 Resident。

隔离的 Idea Factory 定时进程使用独立 `credential_kind=producer` 凭据调用唯一的
`POST /internal/v1/message-commands/idea-top3`。服务端固定 producer、message type、priority、summary 与 refs；
请求只能提交 date/count/source version/occurred_at。该路径不属于 `HUMAN_ROUTES`，也不是通用 Message POST。

代码锚点：`oc_app/http_api/routes.py:1`、`oc_app/http_api/application.py:1`、
`oc_app/http_api/message.py:1`、`oc_app/http_api/message_commands.py:1`。
