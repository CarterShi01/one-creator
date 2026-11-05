---
doc: design
title: "Host、Worker 与 Provider 集成"
status: current
summary: "Provider 通过 owner-local Port/Adapter 接入；Resident 用稳定能力域统一 API-managed 与 Agent-reported 常驻 Agent。"
canon_ref: runtime
last_reconciled: "2026-11-05"
owns: [service-hosts, workers, external-integrations]
---

# Host、Worker 与 Provider 集成

术语索引：[Contexture](../glossary.md#contexture)、[Adapter](../glossary.md#adapter)、
[Application](../glossary.md#application)、[Role](../glossary.md#role)、[Host](../glossary.md#host)、
[Task Context](../glossary.md#task-context)、[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)、
[principal](../glossary.md#principal)。

## 1. Port / Adapter

Application 定义 Repository、ScheduleProvider、WorkStore 或 SessionProvider 等 Protocol；Adapter 把 HTTP、
文件或外部 API 翻译成稳定 DTO。业务 Module 不 import Provider 私有包，也不读其数据库、artifact 或 Home。

## 2. 主要 Provider

- Kanboard adapter 只管理 `<project>/_work` Task 与 dependency link。
- Omnigent adapter 使用固定版本公开 API；Workbench 浏览器直连其 HTTPS origin。
- Prefect flow 调用 Task Automation application，每个 Flow Run 只拥有一次尝试。
- Hermes 是独立部署、继续承担日常工作的外部常驻 Agent mock，不进入产品 image/installer/Marketplace，
  不作为隐藏选装。Conversation/Cron/Information/Notebook/Team 各以普通身份调用公开 OC MCP；
  Information Event、任务、笔记等结果仍写回相应业务 owner，不经产品专用 Hermes Adapter 执行。
- IM、RSS 和 webhook connector 只负责收发协议，不能调用 OC App domain API；Information Module 内部的
  ContentIngress 阶段富化材料，ContentOutgress 阶段通过事务 Outbox 交付。
- Notebook、Storage 和内容 provider 均在各自 owner 边界转换错误与 scope。

### Resident Provider

独立 Hermes 使用 `agent-reported` 注册，每角色 Provider 绑定普通 principal，offer ceiling 只声明
对应 `native.<role>`。通过实际 discover/open 披露的 Provider、Definition、Run、Connection 四类 report
上报有界原生证据；声明不授予权限，不使用 reserved principal、core 共享密钥或 OC 私有数据挂载。
原生 Home、execution ledger、outbox、日程与完整会话仍归 Hermes；启动不自动 reconcile 日程。
部署/迁移/回滚合同见 [独立 mock 手册](../../runbooks/hermes-mock-deployment.md)。阶段一部署隔离验证并
推送 master 后，阶段二集中所有 Hermes 专用代码和资产到根 hermes/；当前独立 UI 仍暂存 Cockpit，
不把“部署分离”写成“物理归档已完成”，也不以 Muse 接入作为分离前提。

Runtime Contexture 只发布一棵稳定的 `resident` 能力树：`providers` 管 Provider 声明、Offer 与新鲜度，
`automations/definitions` 管无人值守意图，`automations/runs` 管具体执行证据，`connections` 管 Provider 可达的
外部渠道和应用。Hermes、Muse、Grok Bot 是这棵树返回的 Provider 实例，不生成供应商专属 Role。

`api-managed` Provider 可以经窄 Adapter 执行其真实控制 API；`agent-reported` Provider 不要求供应商 API，
由绑定的宿主 principal 通过同一 OC MCP 上报 Provider、Definition、Run 和 Connection 的有界事实。Report
ledger 只保存状态、摘要、引用、digest、`observed_at` 和单调 generation/sequence，不保存 transcript、浏览器帧、
Cookie、Token 或 Provider Home。超出 freshness TTL 的证据标记为 `stale`，不能推导成对象不存在。

能力目录采用最终一致：宿主启动、升级、授权或连接变化时增量上报，并以日级全量对账兜底。用户刚提交的
Automation 写动作必须立即回读 owner truth；Run 的 queued/running/terminal 转换也应在状态变化时上报，不能
等待日级扫描。Project、Task、Document、Information Event 等业务结果仍调用各 owner Tool 写入，不进入
Resident ledger。Machine、普通 Code Agent Session、Team external MCP 与 agentgateway 继续属于各自领域。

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

## 3. Host 与 Worker

Host 管启动、监听、认证、health 和 adapter mount；Worker 管周期、重试、批量扫描与长 I/O。Prefect worker
是自动化执行者，不是新的业务 authority。新增常驻进程必须声明 lifecycle owner、公开合同和恢复方式。

真实 OC App service host 与 automation worker 都从部署配置构造同一个 OpenViking 正文连接；编译、inspect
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
`automation/prefect_flows.py`、`hermes/mock/operate.py`、`hermes/resident_sender.py`。
