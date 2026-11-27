---
doc: design
title: "服务进程与 Provider 集成"
status: current
summary: "原生服务、独立后台入口与 Agent 侧 Autopilot 分别组装；Provider 通过公开边界接入，上报新鲜度不等于控制权。"
canon_ref: runtime
last_reconciled: "2026-11-23"
owns: [service-hosts, workers, external-integrations]
---

# 服务进程与 Provider 集成

术语索引：[Team](../glossary.md#team)。

术语：[Host](../glossary.md#host)、[Adapter](../glossary.md#adapter)、
[Module API](../glossary.md#module-api)、[Role](../glossary.md#role)、
[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、
[Telemetry](../glossary.md#telemetry)、[Hand](../glossary.md#hand)。

## 1. 服务入口

Service Host 组装 MCP、HTTP、认证、来源检查和限流；`/health/live` 只回答进程存活。
原生 placement 通过显式环境传递实例根、public origin、回环监听、会话密钥与身份验证配置，
不会把用户 shell 中任意 OC 变量都继承为服务配置。只有公网 Linux placement 配置 Caddy。

独立 Architecture 有自己的披露面及就绪探针；它的失效不等于业务数据进程失效。
官方 identity 是独立 Node 服务，实例通过有签名和实例绑定的 handoff 验证身份；
它不是实例数据库的 HTTP 代理。

## 2. 后台工作实际在哪里运行

| 入口 | 做什么 | 运行边界 |
|---|---|---|
| `oc_app/hosts/service/dispatch_sweeper.py` | 回收到期租约，检查长期无人领取的 Task 并发布关注消息 | Service main 启动的 daemon thread |
| `oc_app/hosts/workers/information_delivery.py` | 消费外部事件（Automation 的 sources）的 outbox，经 Feishu dispatcher 投递并记回执 | 独立 asyncio 进程，显式配置与启动 |
| `oc_app/hosts/workers/idea_top3.py` | 从配置源读取日报，以稳定日期/版本提交内部消息命令 | 单次命令，需外部调度 |
| `autopilot/oc_autopilot/driver.py` | 本机看护租约和 Agent 会话，执行本机定时任务 | 托管组件：有桌面的电脑由 OC 应用启停（`frontend/client/host/lib/hosting.cjs`），无桌面的服务器由本机服务启停 |

原生 `build_services()` 没有自动附加上述全部独立 worker，也不打包所有 core compose 组件。
外部事件的投递是带 outbox/确认的可重试外部效果，不是与供应商网络请求原子提交。
OC 不收集 Team 用量（没有网关计数 sweep、OTEL 接收器或用量命令行），也没有建议集命令行；
`oc_usage_*` 四张表由 `retired.drop.v6` 去掉。core 主机上 `reconcile_host_cron.py`
下次运行会移除旧的 sweep 定时行；在 Agent 机器上为 Claude Code 配置过 `OTEL_*` 导出到 4318 端口的，需要手工删掉这些环境变量。

## 3. Provider 与凭据

集成在业务所属模块的端口/适配器内组装。业务结果必须经过所属模块公开面，不能通过供应商
数据库或内部 SQL 旁写 OC。MCP Hand 凭据、人类 `app_session`、Client device 凭据、
内部 producer token 和供应商登录态各有消费边界，不能互相当通用 bearer 使用。

Automation reports 组件的 reported adapter 读取有序上报并给出 fresh/stale/unknown。
当前提供 read/report，不提供通用远程 create/run/stop 控制；缺上报不等于外部对象被删除。
独立 Autopilot 的本机引擎确实有启动/停止会话能力，这个能力不属于 reports 的上报接口。

## 4. 内容与现场

产品组装通过 `storage.api.content_store_from_env()` 选择 local content；非 local 配置被拒绝。
OpenViking adapter、恢复程序与 core 运维声明存在，但不能据此把 OpenViking 写成当前原生实例依赖。
同样，仓库共置 Hermes、远程桥或观测组件不证明它们进入用户安装包或已经在线。

测试替身只证明适配合同；真实登录、外部投递、模型调用和长期运行需要各自现场证据。

## 5. 证据入口

- `oc_app/hosts/service/application.py:1`、`oc_app/bootstrap/background_workers.py:1`。
- `oc_app/hosts/workers/information_delivery.py:1`。
- `oc_app/modules/automation/reports/adapters/reported.py:1`。
- `deployment/native/services.py:1`、`storage/api.py:1`。
- `official/identity/src/home/handoff.ts:1`、`ops/environments/core.yaml:1`。
