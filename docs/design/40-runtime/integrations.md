---
doc: design
title: "Host、Worker 与外部集成"
status: current
summary: "外部组件通过 application Port 与 Adapter 接入；catalog 声明依赖，Host/Worker 管生命周期，反腐层把 Provider-native 形状限制在边缘。"
canon_ref: runtime
last_reconciled: "2026-08-29"
owns: [service-hosts, workers, external-integrations]
---

# Host、Worker 与外部集成

术语索引：[Module API](../glossary.md#module-api)、[Application](../glossary.md#application)、[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[Runtime Provider](../glossary.md#runtime-provider)、[Runner](../glossary.md#runner)、[authority](../glossary.md#authority)。

## 1. 外部组件闭集

`external/catalog.yaml` 登记 OC 运行真正依赖的外部组件、用途和边界。Hermes 提供常驻 Agent runtime、
会话和 cron；Prefect 提供 flow 调度；Kanboard 提供 Card 图；Omnigent 提供
Agent/Host/Harness/Session Runtime 与 Workbench；Notebook adapter 连接外部 Markdown/Git 知识库；
Gateway connector 集中托管第三方能力访问。

## 2. Port / Adapter 边界

Application 定义需要的 Protocol，例如 Repository、ScheduleProvider、AgentRuntime、PlanStore；Adapter
把外部 API、文件或进程协议翻译成 Domain/Application 可使用的 DTO。外部错误在 Adapter 转换成稳定
失败，不把 Provider 类或字段渗入业务 Module API。

Omnigent 是并列 authority，不是 OC App 的进程内库。OC Runtime Provider 只用固定版本的公开 REST/SSE
合同，不 import 私有 Python 模块、不读 DB/artifact。浏览器 Workbench 和 Runner 的 live observation 可
直连 Omnigent；OC App 只经 Runtime Application 处理 automated Session CRUD/control、binding 和显式
Host/Machine link。

Hermes Schedule 是这条规则的强制实例：物理 job、输出和 run-now 在带 Hermes runtime 与 Provider
Home 的 `hermes-schedule` 内网 Host 中执行；`oc_app/platform/connectors/hermes_schedule.py` 只翻译
HTTP 合同。OC App 镜像不得继承 Hermes 镜像、挂载 Provider Home 或进程内导入其 `cron` 包。
Hermes 原生 skill usage 同样只由 `hermes-provider` 解释并投影 metadata DTO，OC Team adapter 不扫描
Provider Home。
核心机上的 Resident Hermes 以 founder operator credential 连接 OC App MCP；无代理 maintenance cron
使用独立窄操作 machine key，两类权限不混用。

## 3. Host 与 Worker

Service Host 只负责入站生命周期。`oc_app/hosts/workers` 下的 Worker 主动执行学习报告、遥测等维护用例；
`runner` 是独立自动执行 Worker；Cockpit Panel 是人面投影 Host。DMZ 消毒代理属于 OC 自有 Host，
因此位于 `oc_app/hosts/dmz_proxy`；它可独立部署以缩小外部内容入口的爆炸半径，但仍不是第三方
`external/` 组件。新增常驻进程必须说明它的生命周期为何不能属于现有 Host，并继续调用公开业务合同。

## 4. 故障政策

外部 authority 不可达时，写操作失败关闭并保留可重试证据；读取可以在合同允许时返回 unavailable，
不能用 cache 冒充新鲜事实。Provider Home 由 Provider 解释且经 Storage 托管物理位置，业务模块不得
扫描其内部结构来建立隐性 API。

代码锚点：`external/catalog.yaml:1`、`oc_app/platform/connectors/gateway.py:1`、
`oc_app/modules/schedule/adapters/hermes.py:1`、`oc_app/modules/agent_run/adapters/hermes_gateway.py:1`、
`oc_app/platform/connectors/hermes_provider.py:1`、`oc_app/hosts/dmz_proxy/dmz_proxy.py:1`。
