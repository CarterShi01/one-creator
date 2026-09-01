---
doc: plan
title: "One Creator 可移植部署与运行治理计划"
status: implemented-awaiting-fresh-host-rehearsal
owner: operations
baseline_commit: "f96af173f34b386ac02a64b2dd86d646f68fb830"
last_reconciled: "2026-09-01"
summary: "以 origin/master 为唯一代码事实源，闭合源码、期望拓扑、部署验收和可选恢复，使干净宿主可由一个受管入口重建 One Creator。"
---

# One Creator 可移植部署与运行治理计划

## 1. 目标

在只具备 Git、Python、Docker Engine 与 Compose v2 的干净 Linux 宿主上，操作者提供受管 secret 后，
通过一个 Operations 入口完成源码准备、配置校验、镜像构建或拉取、服务启动和健康验收。

部署命令只有在全部启用服务通过声明的健康合同后才返回成功。生产数据恢复是独立、可选的 custody
阶段；缺少旧元数据不得阻止从空状态恢复服务功能。

## 2. 非目标

- 不把 owner-local Dockerfile、Compose fragment 或运行合同复制进 `ops/`；
- 不把所有服务强行合成一个 Compose project；
- 不把 secret、登录态、证书或宿主 IP 提交到 Git；
- 不把测试 profile 或历史手工容器纳入 production desired state；
- 不在本计划实施期间修改当前事故 Docker daemon 的容器、镜像或 volume。

## 3. 已确认缺口

1. `vendor/hermes-agent`、`vendor/hermes-webui`、`vendor/omnigent` 被忽略，但部署入口不能自动按锁获取；
2. Contexture 被锁到机器相关的兄弟目录 `../Contexture`；
3. required AgentGateway 有 owner-local Compose，却不在统一部署顺序中；
4. 生成的 probe plan 把没有 Docker healthcheck 的服务也标成 `compose-health`；
5. `up.sh` 会就地修改 vendor checkout，WebUI patch 失败时仍继续；
6. 目标栈缺少统一的 feature selection、preflight、wait、业务 smoke 与 deployment receipt。

## 4. 最终模型

```text
owner source.lock + runtime.yaml + compose fragment
                         |
ops/environments/<environment>.yaml
                         |
       deterministic render / source prepare
                         |
 core Compose project + required independent projects
                         |
       compose readiness + functional probes
                         |
       immutable deployment receipt or failure
```

Operations 只保存选择、顺序和策略。服务实现、状态语义与探针仍由 owner 声明。

## 5. 阶段

### P0 — Source closure

- 为所有源码构建依赖建立精确 commit lock；
- checkout 统一落在 gitignored `vendor/`；
- tracked patch 在 content-addressed build source 中应用，不污染 checkout；
- CI 验证 lock schema、commit 格式、patch 路径和环境引用。

### P1 — Desired-state closure

- 环境声明区分 required core、required independent project、optional feature 与 test-only；
- AgentGateway 进入 required 部署顺序；
- Shadowbox、手工 SSH bridge 与 `agw-test-*` 不进入 production；
- 生成 deployment plan，并由 CI 阻止生成物漂移。

### P2 — Deploy and health closure

- 增加只读 `plan/preflight` 与显式 `apply/verify`；
- required 服务必须有 Compose healthcheck 或 owner functional probe；
- Compose 使用有界 wait；功能链 smoke 失败则整体部署失败；
- 成功后记录 Git commit、source locks、image digests、feature set 与 probe evidence。

### P3 — Optional recovery closure

- 核心功能允许空状态启动；
- 需要保留的数据按 Storage custody 独立 restore；
- named volume、Notebook、Provider Home、Router auth 与宿主证书分别声明恢复合同；
- 在第二个空 Docker 环境重复演练，证明不读取旧机器路径和本地镜像。

## 6. 验收

1. fresh clone 中 `python3 ops/source_manager.py validate-locks` 通过；
2. `python3 ops/generate_runtime.py --check` 与 deployment plan check 通过；
3. 源码准备后所有 checkout 精确命中 lock，且没有未声明修改；
4. production plan 不含 test profile、浮动镜像或未声明手工服务；
5. 空状态部署和功能 smoke 全绿后命令才返回 0；
6. 删除整个部署工作目录后，仅凭 Git、secret 输入和可选 snapshot 可重复恢复。

## 7. 当前交付状态

- P0/P1/P2 已在代码中闭合：精确源码锁、隔离补丁物化、启动总目录、环境/feature 选择、
  preflight、受管目录创建、Compose wait、功能探针、系统任务/宿主 cron 对齐与部署回执；
- 本机已通过源码管理器自测、全部锁定补丁适用性验证、默认/全特性 Compose 纯解析、生成物
  漂移检查、启动目录完整性检查及部署策略单元测试；
- P3 的数据恢复不是空状态功能启动的前置条件。根据本次决策，现有元数据可以放弃；
- 尚未完成的唯一发布级证据是另一台干净 Docker 宿主的完整 build/up/health 演练。当前事故
  daemon 的 content store 已被破坏，不能用它区分构建缺陷与本地缺层，因此不作为该证据来源。

`./ops/deploy/up.sh` 是核心机唯一写入口。它从 Git checkout 出发，自动获取锁定外部源码、构建
镜像、启动声明拓扑、对齐系统任务并验收；secret、TLS、Tailscale 身份及可选历史数据仍是 Git
外的部署输入。误删容器或本地镜像可由该入口恢复，误删 Git 外 custody 数据则需对应备份。
