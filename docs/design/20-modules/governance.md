---
doc: design
title: "实例运营、常驻观测与交付治理"
status: current
summary: "System 模块拥有实例地址与更新、健康、接入交付合同与套餐；Agent 的常驻上报归 Automation 的 reports 组件。"
canon_ref: modules
last_reconciled: "2026-11-23"
owns: [infra, distribution-module]
---

# 实例运营、常驻观测与交付治理

术语索引：[Project](../glossary.md#project)。

运行目录与业务权威分开。[Substrate](../glossary.md#substrate) 表达物理底座，
[Host](../glossary.md#host) 承载入站协议，
[Adapter](../glossary.md#adapter) 对接外部系统；
[authority](../glossary.md#authority) 仍由对应事实的 owner 决定。

## 1. System

System 是 `oc_app/modules/system` 下的一个模块，四个组件：`instance`（访问地址、版本更新）、
`health`（健康消息与存储健康）、`distribution`（见第 3 节）、`plan`（套餐租约，整个目录在受保护发布里原生编译并打戳）。
System 没有 MCP 根；人经 主机 › 概览、主机 › 成员 与 主机 › 运行状态 使用它。
`InstanceAddress` 提供实例地址状态与变更合同，`InstanceUpdate` 提供更新请求与回执；
`health` 的两个消息生产者只经 Automation 的 `MessageSink` 写消息。
OC 不再保存机器声明、部署单元、期望或健康投影；Work 的在线 presence 与
Project 的执行目录是不同事实，观察到目录也不代表项目已经确认选择它。

## 2. 上报与能力聚合（Automation 的 reports）

[Automation](automation.md) 的 `reports` 组件提供 Provider、offer、automation definition 和 run 的消毒投影，
接纳明确的 observation/report 操作（MCP `automation/reports`，HTTP `/v1/resident/*`）。Agent 连着什么由它在自述（`agent/inventory`）里自己说明，
不经上报。报告要求引用归属、幂等键、时间和证据摘要，
拒绝密钥字段；Provider 不可用不能证明其对象不存在。

reports 不提供任意 cron 执行或通用聊天控制中心。
服务端 Work sweeper 管租约回收；独立 Autopilot 进程可以轮询租约、启动 Agent 会话，
并根据自己的日程创建 Task。这些是不同执行边界，不能写成“全系统没有调度进程”。

## 3. Distribution

System 的 distribution 组件提供安装器、setup 指引、结构化 setup 合同、manifest、artifact 与 bundle（没有分发回执）。
适配器读取预构建发布目录并渲染 launcher，不在请求中构建或安装 Agent。
公开 `/api/setup` 是有界安装合同（`oc.agent-setup/3`），也是 Agent 接入说明的唯一来源：每种 Agent 的命令行与
那句话都在里面，工作台 Agent › 接入新 Agent、客户端连接页和网页设备设置页只渲染它；登录后的 `GET /v1/distribution/setup`
给出同一份合同（桌面客户端只能走 `/v1/`）。旧启动器地址 `/oc-codex.ps1`、`/oc-mcp.ps1` 跳转到 `oc.ps1?agent=…`。
合同里的地址与 `/v1/server-info` 的 `public_origin` 出自同一个函数（`oc_app/http_api/public_origin.py`）：
`OC_PRIVATE_PUBLIC_ORIGIN`、`OC_APP_PUBLIC_URL`、请求本身的地址依次取用，非本机主机一律按 HTTPS；
合同拒绝发布的地址（例如非本机的 `http://`）以 422 返回，`detail` 写成「invalid_setup_origin 地址」，接入页据此说明原因。
Account 的设备、OAuth 与托管电脑的 [Hand](../glossary.md#hand) 凭据流程决定实际准入。

生成 artifact、源代码版本、官方发布元数据、可下载资产与真实验收是不同证据。
不能因 manifest 存在就宣称所有平台已正式发布；接入配置完成也不证明 Agent 当前可达。

## 4. Architecture 不是治理执行入口

独立 Architecture MCP 披露系统与业务结构，不拥有项目、Task 或交付数据。
运行时治理操作仍必须进入相应模块公开面。

## 代码证据

- `oc_app/modules/system/__init__.py:1`：System 的四个组件。
- `oc_app/modules/system/instance/application/instance_address.py:1`：实例地址。
- `oc_app/modules/system/instance/application/instance_update.py:1`：实例更新。
- `oc_app/modules/automation/reports/application/service.py:1`：上报校验和聚合。
- `oc_app/modules/system/distribution/api/facade.py:1`：交付合同。
- `oc_app/http_api/public_surface.py:1`：公开安装和接入路径。
- `autopilot/oc_autopilot/driver.py:1`：独立会话驱动边界。
