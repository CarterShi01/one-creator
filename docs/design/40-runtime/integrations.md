---
doc: design
title: "服务进程与 Provider 集成"
status: current
summary: "Provider 通过 owner-local Port/Adapter 接入；Resident 只记录 Agent 上报的 Provider、自动化与连接。"
canon_ref: runtime
last_reconciled: "2026-11-10"
owns: [service-hosts, workers, external-integrations]
---

# 服务进程与 Provider 集成

术语索引：[Contexture](../glossary.md#contexture)、[Adapter](../glossary.md#adapter)、
[Application](../glossary.md#application)、[Role](../glossary.md#role)、
[Task Context](../glossary.md#task-context)、[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)、
[principal](../glossary.md#principal)、[Object DB](../glossary.md#object-db)。

## 1. Port / Adapter

Application 定义 Repository、WorkStore 或租约 Repository 等 Protocol；Adapter 把 HTTP、
文件或外部 API 翻译成稳定 DTO。业务 Module 不 import Provider 私有包，也不读其数据库、artifact 或 Home。

## 2. 主要 Provider

- Work 的 Task、依赖边与执行租约存放在 OC 自己的 Object DB（`objectdb_store`、`objectdb_leases`）。
- 任意外部 Agent 以普通 principal 主动调用公开 OC MCP/HTTP，经 `work/claim` 领取 Task；Agent 专用 runtime、UI、client、connector、
  Profile、Home、构建、部署与恢复不进入产品 image/installer/Marketplace，也不作为隐藏选装。
- IM、RSS 和 webhook connector 只负责收发协议，不能调用 OC App domain API；Information Module 内部的
  ContentIngress 阶段富化材料，ContentOutgress 阶段通过事务 Outbox 交付。
- Notebook、Storage 和内容 provider 均在各自 owner 边界转换错误与 scope。

### Resident Provider

Resident 只做记录。Provider 绑定普通 principal，offer ceiling 只声明宿主真实支持的能力。Provider、Definition、
Run、Connection 四类 report 只上报有界原生证据；声明不授予权限，不使用 reserved principal、Core 共享密钥
或 OC 私有数据挂载。原生 Home、execution ledger、outbox、日程与完整会话仍归外部 Agent。

Runtime Contexture 只发布一棵稳定的 `resident` 能力树：`providers` 管 Provider 声明、Offer 与新鲜度，
`automations/definitions` 记录 Agent 上的定时任务与触发器，`automations/runs` 记录它们每次运行的证据，`connections` 管 Provider 可达的
外部渠道和应用。Provider 实例不生成供应商专属 Role。

Resident 对外只有查询（Provider、Connection、Automation Definition、Run 的 list/get）和四个上报 Tool：
`report-provider-observation`、`report-connection-observation`、`report-automation-definition`、
`report-automation-run`。绑定的宿主 principal 经同一 OC MCP 上报有界事实。OC 不创建、修改、暂停、恢复、
删除或立即运行任何自动化，也不调用供应商控制接口；自动化的运行与重试都归 Agent。OC 没有自己的定时日程。Report
ledger 只保存状态、摘要、引用、digest、`observed_at` 和单调 generation/sequence，不保存 transcript、浏览器帧、
Cookie、Token 或 Provider Home。超出 freshness TTL 的证据标记为 `stale`，不能推导成对象不存在。

记录采用最终一致：宿主启动、升级、授权或连接变化时增量上报，并以日级全量上报兜底。Run 的
queued/running/terminal 转换应在状态变化时上报，不能等待日级扫描。Project、Task、Document、Information Event 等业务结果仍调用各 owner Tool 写入，不进入
Resident ledger。Machine、Team external MCP 与 agentgateway 继续属于各自领域。

### 外部 MCP、Channel 与 agentgateway

`AgentGatewayChannel` 是 OC 到集中 MCP 路由面的唯一客户端生命周期管理器。它共享 HTTP client，但每个
binding 有独立 worker、MCP session、顺序队列、退避和状态，因此一个浏览器/Windows session 的失败不会
串行阻塞其他 binding。启动并发 warm；有界等待后 OC core 继续服务，后台重连。

agentgateway 拥有 route、OC 入站 API key、leaf 出站认证、精确工具策略、协议代理与 telemetry；leaf MCP
拥有 Tool 的真实行为和业务错误；Team 拥有业务职责和披露。OC 不增加与网关同义的
`ExternalToolAccess` 层。只读调用在断线后最多重放一次；写调用发送后断线返回 `outcome_unknown`，不自动
重放。

依赖选择纪律：进程内 Service/Repository 直接调用；集中 MCP 走上述 Channel；Hand-local MCP 留在 Hand；
普通短 HTTP 用 typed adapter；只有非 MCP 依赖具有共享连接池、WebSocket/gRPC/SSH、Token refresh 或重连
生命周期时才新增专用 `XxxChannel`。

GitHub 使用官方 `github-mcp-server` v1.12.2 Streamable HTTP leaf，镜像按 digest 固定；leaf 只登记 OC
实际消费的 15 个 wire tools，agentgateway 再以 frozen contract 精确授权。官方 HTTP 模式按请求消费 GitHub
Bearer，因此 `GITHUB_PERSONAL_ACCESS_TOKEN` 只进入 agentgateway 的 backend-auth secret reference，不进入
OC App、Hand、Team 声明、合同或 leaf 容器环境。20 个既有 OC typed tools 保持稳定业务名称，由 adapter
翻译到官方合并后的 `pull_request_read`、`issue_read/issue_write`、`actions_get/actions_list` 等合同。

Cointent 是 Beijing EXPOSED 区独立运营的 Streamable HTTP leaf。OC 只保存其四个 Contexture wire tools 的
冻结合同；`HumanAgentCoIntent` 独占对应 binding。生产 token 从 Beijing 的 mode-0600 部署环境单向配置到
核心 agentgateway，不进入 OC App、Hand、Team、snapshot 或日志。各 backend secret 独立可选；缺少 GitHub
PAT 不能阻止 Cointent route 启动，反之亦然。由于 pinned agentgateway 1.3.1 不接受空的
`backendAuth` key，Compose 对缺失 credential 注入非 secret、必然无效的
`oc-unconfigured-no-credential` sentinel：目标 leaf 对该 Bearer fail closed，OC 将对应 binding 观测为
unavailable，而共享网关与其他 binding 继续运行。

## 3. 服务进程与后台工作

原生运行时只运行 `oc-app`；私有云放置再加 HTTPS `edge`。OC App service host 管启动、监听、认证、health 和
adapter mount。进程内的派发清扫线程只回收到期租约、发出待领提醒 Message，不启动任何 Agent。新增常驻进程
或后台线程必须声明 lifecycle owner、公开合同和恢复方式，且不得运行或触发 Agent 的自动化。

OC App service host 从部署配置构造 OpenViking 正文连接；编译、inspect
和静态生成只使用不发起 I/O 的冷装配。Project notes/resources、Goal Context、Desk、Memory 与 Task Context
共用 provider 机制，但授权和业务状态仍由各 owner 解释。

## 4. 故障与一致性

外部 authority 不可达时写操作失败关闭；读取只能返回合同允许的 unavailable/partial，不能拿缓存冒充
新鲜事实。未知网络结果通过 idempotency identity、pending receipt 和 provider reconciliation 收口。

单机 writer 共用稳定 coordination 锁。受控 reconcile 需要停写、旧请求终止和 provider 重启等 operator
evidence，并只确认既有 receipt 的 known-after 结果。这个机制不替代数据库队列，也不支持多主写者。

OpenViking 是 core required project。部署声明、provider binding、源数据校验和应用切换分别留证；任一门
未通过都不能把服务标记为 ready。其配置 Resource 子树通过 Storage owner 的 pack/recovery 合同备份，
完整 Provider Home、模型与认证材料使用独立恢复范围。

代码锚点：`oc_app/bootstrap/service.py`、`oc_app/bootstrap/services.py`、
`storage/providers/openviking/operations.py`、`storage/providers/openviking/recovery.py`、
`oc_app/hosts/service/dispatch_sweeper.py`、`oc_app/modules/resident/application/service.py`。
