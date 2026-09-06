---
doc: design
title: "Host、Worker 与 Provider 集成"
status: current
summary: "Provider 通过 owner-local Port/Adapter 接入；Information Hermes 只处理 OC App 事件，外部连接器不持有判断权。"
canon_ref: runtime
last_reconciled: "2026-09-06"
owns: [service-hosts, workers, external-integrations]
---

# Host、Worker 与 Provider 集成

术语索引：[Contexture](../glossary.md#contexture)。

术语索引：[Adapter](../glossary.md#adapter)、[Application](../glossary.md#application)、[Role](../glossary.md#role)、
[Host](../glossary.md#host)、[authority](../glossary.md#authority)。

## 1. Port / Adapter

Application 定义 Repository、ScheduleProvider、WorkStore 或 SessionProvider 等 Protocol；
Adapter 把 HTTP、文件或外部 API 翻译成稳定 DTO。业务 Module 不 import Provider 私有包，也不读其数据库、
artifact 或 Home。

## 2. 主要 Provider

- Kanboard adapter 只管理 `<project>/_work` Task 与 dependency link。
- Omnigent adapter 使用固定版本公开 API；Workbench 浏览器直连其 HTTPS origin。
- Prefect flow 调用 Task Automation application，每个 Flow Run 只拥有一次尝试。
- Hermes Schedule adapter 经窄 HTTP 合同使用 Resident Provider。
- Information Hermes 经独立 API-only 实例接收 transport envelope；固定 Profile 是 InfoInteractionOfficer，Agent 经 Contexture 创建并处理 Information Event，所有状态与出站意图写回 OC App。
- IM、RSS 和 webhook connector 只负责收发协议，不能调用 OC App domain API；Information Module 内部的 ContentIngress 阶段富化材料，ContentOutgress 阶段通过事务 Outbox 交付。
- Notebook、Storage 和外部内容 provider 均在各自 owner 边界转换错误与 scope。

## 3. Host 与 Worker

Host 管启动、监听、认证、health 和 adapter mount；Worker 管周期、重试、批量扫描与长 I/O。Prefect worker
是自动化执行者，不是新的业务 authority。新增常驻进程必须声明 lifecycle owner、公开合同和恢复方式。

## 4. 故障

外部 authority 不可达时写操作失败关闭；读取只能返回合同允许的 unavailable/partial，不能拿缓存冒充
新鲜事实。未知网络结果通过 idempotency identity 和 provider reconciliation 收口。

代码锚点：`hands/providers/omnigent/provider.py:1`、`automation/prefect_flows.py:1`、
`oc_app/modules/schedule/adapters/hermes.py:1`。
