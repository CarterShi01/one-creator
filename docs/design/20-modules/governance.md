---
doc: design
title: "基础设施、常驻观测与交付治理"
status: current
summary: "Machines、Operations、Resident 和 Distribution 分别拥有机器声明、运营投影、常驻上报和接入交付合同。"
canon_ref: modules
last_reconciled: "2026-11-12"
owns: [infra, distribution-module]
---

# 基础设施、常驻观测与交付治理

运行目录与业务权威分开。[Substrate](../glossary.md#substrate) 表达物理底座，
[Host](../glossary.md#host) 承载入站协议，
[Adapter](../glossary.md#adapter) 对接外部系统；
[authority](../glossary.md#authority) 仍由对应事实的 owner 决定。

## 1. Machines 与 Operations

Machines 位于 `substrate/machines`，读取机器声明并提供目录、存在性与校验。
Work 的在线 presence、Project 的执行目录和机器声明是不同事实：
配置中有一台机器不代表 Agent 在线，观察到目录也不代表项目已经确认选择它。

Operations 汇总部署单元、期望、已知缺口和持久化健康投影，公开
`catalog/status/resident_status/owner_refs/validate`。
`InstanceAddress` 提供实例地址状态与变更合同。投影必须保留来源和不可用状态，
不能把缺观测解释为“健康”。

## 2. Resident 是上报与能力聚合

Resident 提供 Provider、offer、automation definition、run 和 connection 的消毒投影，
接纳明确的 observation/report 操作。报告要求引用归属、幂等键、时间和证据摘要，
拒绝密钥字段；Provider 不可用不能证明其对象不存在。

Resident 不提供任意 cron 执行或通用聊天控制中心。
服务端 Work sweeper 管租约回收；独立 Autopilot 进程可以轮询租约、启动 Agent 会话，
并根据自己的日程创建 Task。这些是不同执行边界，不能写成“全系统没有调度进程”。

## 3. Distribution

Distribution 提供安装器、setup 指引、结构化 setup 合同、manifest、artifact、bundle 与回执。
适配器读取预构建发布目录并渲染 launcher，不在请求中构建或安装 Agent。
公开 `/api/setup` 是有界安装合同；Account 的设备、
[Hand](../glossary.md#hand) 和 Autopilot 凭据流程决定实际准入。

生成 artifact、源代码版本、官方发布元数据、可下载资产与真实验收是不同证据。
不能因 manifest 存在就宣称所有平台已正式发布；接入配置完成也不证明 Agent 当前可达。

## 4. Architecture 不是治理执行入口

独立 Architecture MCP 披露系统与业务结构，不拥有机器、项目、Task 或交付数据。
运行时治理操作仍必须进入相应模块公开面。

## 代码证据

- `substrate/machines/application/service.py:1`：机器目录。
- `oc_app/modules/operations/application/service.py:1`：运营投影。
- `oc_app/modules/resident/application/service.py:1`：上报校验和聚合。
- `oc_app/modules/distribution/api/facade.py:1`：交付合同。
- `oc_app/http_api/public_surface.py:1`：公开安装和接入路径。
- `autopilot/oc_autopilot/driver.py:1`：独立会话驱动边界。
