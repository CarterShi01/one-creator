---
doc: design
title: "运维架构"
status: current
summary: "用户原生实例、仓库 core 环境和官方发布各有生命周期；声明、观察、业务回执与执行动作分开，不以目录或 CI 定义冒充在线状态。"
canon: operations
last_reconciled: "2026-11-12"
owns: [operations]
acceptance_questions:
  - "用户实例、core 环境和官方发布为什么不是同一个运维目标？"
  - "声明中的 Deployed Unit 与实际进程有什么区别？"
  - "doctor、健康投影和部署动作分别会产生什么效果？"
  - "Architecture、Provider 上报和 Agent 本机驱动怎样分开？"
  - "备份发布、恢复验证和发布验收各需要什么证据？"
---

# 运维架构

术语：[Deployed Unit](../glossary.md#deployed-unit)、[Role](../glossary.md#role)、
[authority](../glossary.md#authority)、[Host](../glossary.md#host)、
[projection](../glossary.md#projection)、[Module API](../glossary.md#module-api)、
[principal](../glossary.md#principal)、[Telemetry](../glossary.md#telemetry)。

## 1. 三种运维目标

| 目标 | owner/入口 | 不能推导 |
|---|---|---|
| 用户原生实例 | `deployment/native`；本机 supervisor，Linux 公网再加 systemd/Caddy | 用户必须部署整个仓库 core compose |
| 仓库 core 环境 | `ops/environments/core.yaml`、owner fragments、`ops/deploy/oc.py` | 声明中的每个服务已在线、已适配当前产品或已获生产 clearance |
| 官方身份与发布 | `official/identity`、`deployment/official`、站点 publication 和 release gates | 存在脚本即已生产上线，或有 CI artifact 即已公开发布 |

另外，Autopilot 在 Agent 机器由自己的本机服务配置启停；它的会话控制不归服务端
Operations 目录，也不把供应商数据纳入实例备份。

## 2. 声明与生成

environment 选择 owner-local runtime fragments、source locks、机器、所需配置、
可选 feature、探针和明确 exclusions。generator 生成 compose/deployed-unit/probe 等投影，
模块的 declarations adapter 读取声明数据；目录名不会自动变成业务 Role。
deployed-unit ref 和 lifecycle owner_ref 表达物理责任，不把容器实例并入产品业务模型。

core 声明使用 Tailnet 上的 oc-app:8932 和 Architecture:8933，
原生用户实例默认回环:8787；这两套 origin 不能交叉抄写。
core compose 选择 `OC_CONTENT_PROVIDER=openviking`，而当前产品 selector 仅接受 local，
因此该完整组合存在静态冲突，不能以生成成功冒充启动就绪。
其他声明的外部桥、router、cron 和 secrets 同样需要实际目标证据。

## 3. 计划、观察与执行效果

`ops/deploy/oc.py` 组装 plan、prerequisites、source/capacity/目标限制，
apply 才改变受管环境；core 采用 clean、同步 master 的部署源要求。
配置内的 replace-before-build、缓存回收和 host-cron 都是有副作用动作，
不是文档核验可以顺手执行的“检查”。

`ops/observe/doctor.py` 不自动修复容器或配置，但默认会运行探针、
写运维状态目录的 `health.json` 并协调 Message 条件；当前 `--no-alert` 参数并不阻止这些协调。
因此它不是绝对无副作用命令。本次只读代码，不运行真实 core doctor/apply。
产品原生 doctor 则检查平台、磁盘、bundle、端口等前提，不是同一脚本。

请求路径通过 persisted projection 读已落地收据，不启动重 Doctor。
无回执明确 unknown；observed_at 和各信号自己的 freshness 必须保留。
自动 sweep/outbox 的业务写仍经其所属模块，不直接由运维脚本修改 SQL 私表。

## 4. Architecture 与外部现场

Architecture 是独立只披露 Host，有自己的入口、凭据和就绪检查；不读取实时健康来指挥 Work。
原生 services 不启动 Architecture；payload glob 包含 Host 代码也不等于一个完整、
运行中的独立 Architecture 产品服务。Resident 只保存有 TTL 的 Provider 报告；
供应商会话、终端和云机现场由外部系统负责。

## 5. 恢复和发布

原生 ZIP、POSIX owner backup、官方 Home backup 和加密 recovery publication 各有独立覆盖，
见[Storage](../60-data/storage.md)。remote ref、artifact verify 和业务恢复读回分别记证，
不以文件存在或本地 commit 时间保证异机容灾。

发布门区分源码合同、受保护/签名候选、公开获取/native 验证和真人交互证据；
当前活跃桌面矩阵只有 Windows。GitHub Releases 本次查询为空，
独立发布主机状态和真实用户验收未从源码推断。

代码锚点：`ops/environments/core.yaml:1`、`ops/generate_runtime.py:1`、
`ops/deploy/oc.py:1`、`ops/observe/doctor.py:1`、
`oc_app/modules/operations/adapters/health_projection.py:1`、
`deployment/native/control.py:1`、`ops/recovery/orchestrator.py:1`。
