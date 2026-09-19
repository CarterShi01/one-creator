---
doc: design
title: "知识系统：Memory、Project 文档与 Notebook"
status: current
summary: "Memory 管 Task 执行记录和长期记忆正文，Project 管六文种路由政策，Notebook 适配人的外部知识库。"
canon_ref: modules
last_reconciled: "2026-09-18"
owns: [memory, notebook]
---

# 知识系统

术语索引：[owner Module](../glossary.md#owner-module)、[Adapter](../glossary.md#adapter)、
[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、
[Task Context](../glossary.md#task-context)。

## 1. Memory 的两个 scope

Memory 拥有两类 Markdown 正文，但不把它们混成同一可信度：

- `memory://project/<slug>/tasks/<task>/context/...` 是一次 Task 的 working/archived 执行记录。
- `memory://project/<slug>` 与 `memory://global/...` 是经过筛选的 curated 长期记忆。

Memory 负责引用、正文、授权和按需读取；Work 仍拥有 Task 生命周期和基于 DAG 的 inherited 编译。Task
Context 出现在 Memory 页面不等于长期事实。跨任务复用时必须筛选、改写并保留原 Task Context ref。

## 2. Project 六文种

Project 固定支持 product、design、adr、research、runbook、reference。Project 自己保存 revisioned
`document_policy`，逐文种决定是否启用以及唯一写目标：

- `desk`：默认。正文位于 OC 中央 founder 私有 Desk 的 `projects/<slug>/documents/<genre>`。
- `project-git`：显式。正文只位于已确认 ProjectWorkspace 的 `docs/<genre>`，由 Agent 使用原生文件/Git 编辑。

业务 ref 始终是 `project://<slug>/context/<genre>/<path>`。选择 Git 时中央 API 只解析 Machine、workspace 和
相对路径，不代理文件、不建镜像；任一文种禁止 Desk/Git 双写。旧 `project.docs` 仅作迁移期只读兼容。

Task 结果进入六文种必须走 Project-owned 的 Knowledge Promotion：Agent 从同一 Task Context 选取
`findings.md` 等来源并提交候选，正文仍保存在 Memory 的 Task 目录；Founder 在 Project“知识提升”审核。
Desk 目标在批准时由中心写入，Project Git 目标在批准后返回 application manifest，Machine Agent 提交并回传
commit receipt 后才完成。ObjectDB 只保存候选元状态和 provenance，不保存候选或文档长正文。

## 3. Desk 与 Notebook

Desk 是 OC 中央管理的私有逻辑文件树，不是服务器或远端机器的通用文件浏览器。当前只允许 founder，
共享区是未来 TODO。正文唯一由 OpenViking 托管；无 Git 项目的 Project Desk 文档目标也走同一 provider，
不再保留本地 durable Git 正文后备。

Notebook 对外提供 metadata、search、read、capture，并适配人的外部 Markdown/Git 知识库。Notebook 与
Desk 不是同一 authority：前者保留外部 Vault，后者属于 OC 中央私有文件夹；OC 不复制整库或托管编辑器状态。

## 4. 渐进披露

Agent 和 Cockpit 都先读取索引/目标，再读取正文。Task 记录按 Project → Root → Task → Document 下钻；
Project 文档先读取 policy 和 target。禁止把全部任务、全部文档或完整 Notebook 预装进 prompt。

完整 Context 合同见 [`10-application/context.md`](../10-application/context.md)。

## 5. 当前实现：唯一 OpenViking 正文与本地实现退役

2026-09-18 的明确删除要求覆盖 9/17 保留本地正文运行模式的结论。Desk-owned Workspace 已改名 Desk，
ProjectWorkspace 与公开业务 ref 不变。本地 Desk engine、`DeskFactory`、`MarkdownMemoryRepo`、
`TaskContextStorage` 与 `projectDeskContext` 已删除，不是隐藏到 legacy；无 local fallback 或双写。
核心 7 个生产文件与 3 个旧测试已由 WSL 验证删除且无旧 imports；无人使用的
`MemorySearchRepository`、`search_work_memory` 和旧 `unsupported on local` 分支一并移除。

Desk、全局/项目 Memory、Task Context 与 Project 的 Desk 文档目标已接同一 OpenViking 正文源；
Project policy、授权、archive、managed document 和 Knowledge Promotion 仍归原 owner。
本轮后续增量已将 Project notes/resources 与 Goal Context 接入同一 store：分别为
`content/projects/{slug}/{notes|resources}` 与 `content/goals/{slug}/context`。
这显式取代早期“Goal、notes/resources 不迁”的范围结论；授权、归档/终态只读、refs、文本 CAS/append
仍归原 owner，不扩大现有文本 API。Notebook、native Project Git 与 Hermes native Home 不变。

`ApplicationServices` 未注入 content 时仅构造 `OpenVikingStore(config=None)` 冷句柄；
compile/inspect 不初始化 I/O，首次正文操作失败为 not-ready，不读取本地旧正文。
真实 `build_service_host` 与 automation 入口读取完整 OV 配置，拒绝 `local`，缺配置明确报错。
HTTP/MCP 保留同一应用图；OpenViking 是 core required project，而非可关闭的正文选项。

MCP `desk/search`、`memory/search` 与 HTTP `GET /v1/desk/search`、`GET /v1/memory/search`
已接 scoped semantic find；Cockpit 使用显式提交的语义搜索，不把文件名过滤冒充语义检索。
仅查询获准子树的 L2 资源命中，不返回共同父目录摘要；命中后仍走原 owner 正文读取。
正文或搜索不可用均明确失败，不静默换成本地后端。

当前 OV 单文件上限 **8 MiB**，未验证原 Desk 默认 **1 GiB** 附件的另一传输通道；
读取 byte budget 仍是在完整下载不超过 8 MiB 的文件后截取，不是网络传输预算。
真实服务的 loopback 模型夹具零付费，仅验证协议/存储，不证明语义质量或生产 ACL。
较早 9/18 退役批次为 **implementation / local-verified**：109 tests PASS（85.325s），原业务 12 个 checks 全 PASS；
后续新增 E2E seed 后 retirement 独立 5/5 PASS（3.635s），不合称单次 110。
固定 digest 原版 18 scenarios / 2 unittest PASS（111.775s，含 no-config HTTP 503）；
seed 测试真实执行 seed、正文走 fake HTTP，不是原版 live。
Panel build + 8 tests PASS（193ms）；最终文案修改后 UI 3 tests PASS（18.7s）。
完整后端架构 20 modules / 8 edges / 0 legacy paths PASS；全 E2E 与既有 SQL/前端 full build 阻塞仍未收口，不声明全仓 PASS。
旧实际数据未删除，生产未迁移或部署，无 commit。
分层结果与剩余项见[9/18 证据](../../evidence/desk-memory-local-retirement-2026-09-18.md)；
[9/17 证据](../../evidence/desk-memory-openviking-2026-09-17.md)仅为历史验证记录。

### 2026-09-18 后续增量：正文恢复等价

七个旧本地正文 ID 均为 recovery-only、禁止 normal read；旧数据保留，不作为当前业务 fallback。
自动化 OC 配置 Resource 子树 backup/verify/restore 已实现并本地验证，含原字节、空目录、Desk metadata/trash；
采用主 OVPack、补充包与 raw 材料联合覆盖，不把上游过滤条目或生成 sidecars 当作可忽略的用户正文。
这不是完整 Provider Home/auth/模型/watch/queue 灾备。旧 OC bundle v1、SQL、Notebook 备份仍有效；
旧本地正文恢复仅到离线 source staging，须显式 reimport 到 OV 后当前应用才可读取。

最新已完成批次为 **208 combined PASS / 126.344s** 与真实服务 **4 unittest PASS / 241.453s**，
后者含双服务源丢失恢复 304 checks、七来源迁移、原 content 14 scenarios + HTTP 5。
模型仅 loopback、无付费 tokens，无语义质量声明。阶段 B0/B1/B2/C1/C2 local-tested，V1 仍在进行；
后续重跑/generator 及独立 E2E schema、SQL baseline/registry、frontend 阻塞未收口，不声明全量 PASS。
完整合同、分层结果及生产门见[备份等价执行计划](../../briefs/openviking-content-backup-parity-execution-plan.md)。
本轮未改生产配置/keys，未迁移、部署、删除真实数据或 commit/push；上述历史证据不重写。

代码锚点：[Desk 错误/ref 合同](../../../storage/desk_contract.py)、
[Desk provider adapter](../../../oc_app/modules/desk/adapters/openviking.py)、
[Memory/Task Context provider adapter](../../../oc_app/modules/memory/adapters/openviking.py)、
[Project 文本接缝](../../../oc_app/modules/project/context_storage.py)、
[应用装配](../../../oc_app/bootstrap/services.py)。
