---
doc: design
title: "Host、Worker 与 Provider 集成"
status: current
summary: "Provider 通过 owner-local Port/Adapter 接入；Information Hermes 只处理 OC App 事件，外部连接器不持有判断权。"
canon_ref: runtime
last_reconciled: "2026-09-18"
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

## 5. 当前实现：OpenViking required / 唯一正文源

2026-09-18 删除旧代码的明确要求覆盖 9/17 保留本地运行模式的结论。
本地 Desk/Memory/Task Context 与 Project Desk 正文实现已删除，不以 legacy 包保留。
Storage-owned 公开 HTTP 机制经 Desk/Memory owner adapter 接入，Task/Project 复用同一正文源；
OpenViking 已列入 [core required projects](../../../ops/environments/core.yaml)，部署声明不等于生产部署完成。
CLI plan、fresh/copy、verify、reconcile 保留；七个旧正文 stores 仅作 recovery、禁止 normal read，
operations 离线只读来源，不写回旧正文、不删旧实际数据。

[ApplicationServices](../../../oc_app/bootstrap/services.py) 未注入 content 时仅构造
`OpenVikingStore(config=None)` 冷句柄，compile/inspect 不初始化 I/O，首次正文操作 not-ready，
绝无 local fallback。[真实服务入口](../../../oc_app/bootstrap/service.py) 的 `build_service_host`
与 automation 读取完整 OV 配置，显式 `local` 被拒绝、缺配置报错；HTTP/MCP 保留同一应用图与公开 API。
Project notes/resources 与 Goal Context 已唯一接入同一 OV store，分别为
`content/projects/{slug}/{notes|resources}`、`content/goals/{slug}/context`；覆盖早期“不迁”范围。
其他 FS/SQL、Notebook、native Project Git 及其他 provider 不因本次退役删除。

单机 writer 共用稳定锁；未知结果保留 pending，operator evidence 加 known-after 才可受控确认，
不是新 DB queue 或通用重试 worker。模型夹具不证明语义质量；私域地址、批准模型/key、clean
部署环境与恢复演练仍是生产门。较早 9/18 退役批次为 **implementation / local-verified**：109 tests PASS
（85.325s），后续新增 seed 后 retirement 独立 5/5 PASS（3.635s），不合称单次 110。
已验证 cold 无网络/DB/FS 初始化且正文拒绝、legacy 地址 runtime 拒绝、automation 同 store 且拒 local。
固定 digest 原版 18 scenarios / 2 unittest PASS（111.775s，含 no-config HTTP 503）；
真实 seed 输出走 fake HTTP 的测试不是原版 live。fixtures 零付费，仅证明协议，不证明质量。
role map generated/check、Ops 6 artifacts check、deployment plan PASS；运维模板只追加 required 配置。
完整 backend architecture 20 modules / 8 edges / 0 legacy paths PASS；startup catalog 临时 index 验证 33 项 PASS，真实 index 未改。
全 E2E 仍被 coverage manifest schema 阻塞；
生产未迁移、未部署，旧数据未删，无 commit，不声明全仓 PASS。
见[9/18 证据](../../evidence/desk-memory-local-retirement-2026-09-18.md)；
[9/17 证据](../../evidence/desk-memory-openviking-2026-09-17.md)仅为历史记录。

### 2026-09-18 后续增量：Ops owner recovery

自动化 OC Resource 子树 restore 已实现并本地验证：Provider owner
[recovery.py](../../../storage/providers/openviking/recovery.py) 与 [pack.py](../../../storage/providers/openviking/pack.py)
由既有 Ops 静态 `openviking-content` handler 调用，recipe 声明在现有
`core.deployment.required_projects.openviking`，不向 generated core stack 复制 unit。
GPG、file 与 pinned SSH 发布合同不变；不是新调度器、动态 plugin 或完整 Provider Home 灾备。

主 OVPack、上游过滤目录补充包与 raw 材料联合覆盖完整配置子树的源字节、空目录、Desk metadata/trash；
公开 stat 拒绝不支持的 `.relations.json`，生成 sidecars 仅包内验证、恢复可重建，不声明相等。
不同 endpoint/同名 root 叶节点且远端 root 缺失；本地目标缺失、父目录私密。私有 envelope/hash
允许源服务/源 key 丢失后恢复；import 前 `PENDING`，失败保留两侧状态，全部 readback 前不激活。
旧 OC bundle v1/SQL/Notebook 仍有效；旧本地正文恢复只到 source staging，显式 reimport 后当前应用才可使用。

当前新增证据：**208 combined PASS / 126.344s**、真实 **4 unittest PASS / 241.453s**；
模型仅 loopback、无付费 tokens、无质量声明。完整测试明细与范围见
[执行计划](../../briefs/openviking-content-backup-parity-execution-plan.md)。B0/B1/B2/C1/C2 local-tested，
V1 in-progress，后续最终重跑/generator 尚待收口；既有 E2E schema、SQL baseline/registry、frontend 阻塞仍在。
无生产配置/keys、迁移、部署、真实数据删除或 commit/push，不声明全量 PASS，不重写历史证据。

代码锚点：`hands/providers/omnigent/provider.py:1`、`automation/prefect_flows.py:1`、
`oc_app/modules/schedule/adapters/hermes.py:1`。
