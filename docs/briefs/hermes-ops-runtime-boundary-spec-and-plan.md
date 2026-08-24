---
doc: plan
title: "Hermes 常驻 Agent 与 Operations 运行面的所有权收口计划"
status: completed
owner: architect
baseline_commit: "6cacae97"
last_reconciled: "2026-08-24"
summary: "把 Hermes Provider 的构建与补丁收进顶层 hermes/，把全系统装配、宿主接线、观测和恢复收进顶层 ops/；与正在进行的 OC App 单一门面和 External 整理并行开发、顺序集成。"
---

# Hermes 常驻 Agent 与 Operations 运行面的所有权收口计划

## 实施结果（2026-08-24）

本计划先在 `9c677729` 上完成 H0/H1/O0，并等待另一会话；检测到
`6cacae97 refactor: complete OC App single-facade architecture` 且 P5–P13 最终回执完成后，
变基并完成 H2/O1/O2。最终落点：

- Hermes Agent/WebUI build 与当前仍需重放的 patch 全部归 `hermes/`；旧链接已删除；
- OC App 与 Runner 分别拥有独立 Python runtime image，不再继承 Hermes Provider image；
- 全栈 Compose 在 `ops/compose/stack.yml`，根 Compose 仅使用 `include` 发现；
- deploy、nginx、doctor、live view 归 `ops/`，学习心跳归 `storage/storage-ops/`；
- DERP、Happy、Lark 构建/独立 Compose 归对应 External component，External catalog 共 12 项；
- 顶层 `infra/` 的 tracked 与物理缓存目录均退役，health state 迁到 `ops/.state/`；
- 宿主三条 cron 已原子切换到新路径，旧表备份在 gitignored `ops/.state/`；
- 未启动、停止或重建生产容器，未迁移 External 的真实 secret/config/state。

机械 gate、三份 Compose 解析、两个一方 runtime 实际 build/import、52 项 Hermes upstream
定向测试和完整 Agent Interface offline gate 均通过。

## 0. 已裁定的终态

顶层目录按独占职责组织：

```text
oc_app/     OC 业务、身份、授权和唯一应用门面
runner/     自动化 Worker 与执行运行时
hermes/     Hermes 常驻 Agent Provider 子系统
external/   OC 当前真实依赖的第三方运行服务
ops/        全系统装配、宿主接线、部署、观测和恢复
storage/    数据托管与恢复机制
```

`hermes/` 是具体实现目录，不抽象成 `resident-agent/`。当前只有 Hermes 承担常驻
Agent Provider；提前抽象只会制造一个没有第二实现验证的父层。

`ops/` 是运行与交付面，不是新的中央业务模块。它只回答四类问题：

1. 运行前还缺什么环境条件；
2. 各模块在这台宿主上如何装配和启动；
3. 现实是否符合 `oc_app/domains/infra` 的期望声明；
4. 部署失败或宿主丢失后如何回滚、恢复。

模块拥有构建产物和模块内契约；Operations 拥有跨模块部署拓扑。两者不得各维护一份
服务注册表。

## 1. 与 OC App 单一门面迁移的并行边界（已完成）

本计划最初与
[`oc-app-single-facade-internal-runtimes-implementation-plan.md`](oc-app-single-facade-internal-runtimes-implementation-plan.md)
并行，但集成有顺序；该迁移已在 `6cacae97` 完成，以下保留为碰撞审计记录。

另一迁移当前保留所有权的文件和动作：

- `oc_app/`、`runner/`、`distribution/`、`external/`；
- 根 `docker-compose.yml` 的服务、端口、网络、环境变量和依赖；
- `core_edge`、旧 Host、单一 `:8932` 门面的删除与切换；
- `infra/governance/doctor.py` 的拓扑追随；
- `infra/build/patches/README.md` 的 Hermes/API 迁移说明；
- P10–P13 的部署、External 和最终漂移门。

本并行切片不得修改上述行为或文件。它只建立可以独立 review 的所有权边界：

- 把未被另一 worktree 修改的 Hermes Agent/WebUI 构建树迁到顶层 `hermes/`；
- 保留旧 `infra/build/hermes-*` 为明确的相对符号链接，使旧 Compose 和部署脚本零行为变化；
- 建立 `ops/` 的职责契约和目标目录说明，但暂不搬动正在运行的部署入口；
- 增加机械布局检查，防止新旧位置再次出现两份实现。

这叫“并行开发、顺序集成”：所有权先落地，拓扑在另一迁移完成后一次性切换。

## 2. `hermes/` 的所有权

### 2.1 应拥有

```text
hermes/
├── README.md
├── build/
│   ├── agent/
│   └── webui/
├── patches/
│   ├── agent/
│   └── webui/
├── probes/
└── runbooks/
```

- Hermes Agent 和 WebUI overlay Dockerfile；
- 对 upstream Hermes Agent/WebUI 的 tracked patch；
- Provider 自身的 entrypoint、shim、版本约束和构建验证；
- Hermes 特有的健康契约与故障说明。

目录只在有真实内容时创建。本轮不为空的未来分类造壳。

### 2.2 明确不拥有

- Provider Home、登录态、session、凭证备份：归 Storage custody；
- Role、Profile、Skill：归 Team/OC App；
- OC 对 Hermes 的授权与业务适配：归 `oc_app/integrations/hermes`；
- 自动化 Worker、ACP driver、Prefect flow：归 `runner`；
- 全系统 Compose、宿主端口、网络和卷：归 `ops`；
- 第三方 MCP、DERP、Happy、Router：归 `external`。

### 2.3 `oc-runtime` 的后续解耦

当前 `infra/build/oc-runtime/Dockerfile` 从 `one-creator/hermes-agent:cc` 派生，使 OC App、
Prefect 和 Kanboard 客户端携带 Hermes/Claude Code/GitHub CLI。它是部署耦合，不迁入
`hermes/`。

待单一门面迁移稳定后拆成：

- OC App 自有 runtime image；
- Runner 自有 worker image；
- 只有确实执行 Hermes/Claude Code 的进程使用 Hermes image。

该拆分涉及另一迁移正在修改的 Compose 与 Runner，因此不属于当前并行切片。

## 3. `ops/` 的所有权

目标结构：

```text
ops/
├── README.md
├── env/          环境变量契约和只读 preflight
├── compose/      跨模块部署装配；根 Compose 最终只作薄入口
├── deploy/       up/down/status/reconcile/rollback
├── host/         nginx/systemd/cron/tailscale 宿主接线
├── observe/      doctor、live view、跨组件 probe
├── migrations/  有回滚和 receipt 的一次性部署迁移
└── runbooks/     裸机、部署、回滚、恢复顺序
```

`ops` 可以调用各模块的 Dockerfile，但不保存第二份 Dockerfile；可以消费 External manifest，
但不保存第三方实现；可以消费 Infra 声明，但不复制 Machine/Hand/Component 表。

实际 secret、Provider Home、业务数据和生产 receipt 不进 Git。`ops/.state/` 只允许保存可丢弃、
gitignored 的现场结果；耐久部署证据继续进入 `docs/work/` 或对应 Storage authority。

## 4. 分阶段执行

### H0 — 基线与碰撞隔离（completed）

- 以 `9c677729` 为基线；
- 检查另一 worktree 的 dirty paths；
- 把相撞文件列入保留清单；
- 不修改真实容器、端口、卷、crontab 或宿主 nginx。

### H1 — Hermes 构建树抽取（completed）

- `infra/build/hermes-agent/` → `hermes/build/agent/`；
- `infra/build/hermes-webui/` → `hermes/build/webui/`；
- 旧路径变成只指向 canonical tree 的相对符号链接；
- Dockerfile、patch bytes、mode 保持不变；
- 根 Compose 与 `infra/deploy/up.sh` 暂不改，因此运行行为逐字节等价。

本轮不迁 `infra/build/patches/`：另一 session 正在修改其中 README。等其提交后，再把
Agent patch 迁到 `hermes/patches/agent/`。

### O0 — Operations 契约落地（completed）

- 新建 `ops/README.md`；
- 写清输入、输出、禁止事项和后续目标树；
- 不创建空的 `compose/host/observe` 壳；
- 不移动 `up.sh`、doctor、nginx 或 state，避免让另一迁移的 P10–P13 同时追路径。

### H2/O1 — 拓扑完成后的原子接线（completed）

在另一迁移完成并提交 P10–P13 后：

1. 迁 Agent patch 与 Hermes 特有 preflight；
2. 拆 `oc-runtime` 镜像耦合；
3. 把最终 Compose 拆进 `ops/compose/`，根 Compose 变成薄入口；
4. 把 deploy/nginx/doctor/live view 迁进 `ops`；
5. Learning heartbeat 回到 Learning/Storage owner；
6. P12 已整理的 External 服务由 `ops` 只做装配；
7. 更新 crontab、声明、runbook、Cockpit source refs 和 CI；
8. 先部署兼容入口，验证后删除旧路径链接。

### O2 — 兼容层退役（completed）

- 全仓 current source 零 `infra/build/hermes-*`；
- 宿主 crontab 和部署命令零旧 `infra/governance|deploy`；
- 删除顶层 `infra/`；
- `oc_app/domains/infra` 保留，继续拥有期望状态声明；
- 增加 negative gate，禁止重新创建顶层 `infra/` 杂物桶。

## 5. 集成验收（completed）

- `hermes/` 是唯一 Hermes Provider 构建/补丁 authority，旧链接和顶层 `infra/` 均不存在；
- 根 Compose 与两份 External 独立 Compose 在占位环境下均可解析；
- Hermes Agent/WebUI patch 分别通过 clean-index forward 与 current-worktree reverse 检查；
- Infra declaration/selftests、doctor selftest、全景 drift gate 全绿；
- OC App/Runner 独立 runtime image 完成实际构建和容器内 import 验证；
- 另一 worktree 完成后以 `6cacae97` 为基线重放，完整离线架构门通过；
- 未启动、停止或重建生产容器，未修改 nginx、卷、真实 secret 或 External 本地状态；
- 唯一宿主变更是三条 cron 的原子路径替换，原表已备份并给出单命令回滚入口。

## 6. 最终状态

- 顶层只有一个 `hermes/` Provider authority；
- 顶层只有一个 `ops/` 系统运行入口；
- 根 Compose 是薄发现入口，不再承载整份实现；
- `external/` 的 12 个 active runtime 均通过 catalog 合同校验；
- `ops` 没有业务逻辑、第三方源码、模块 Dockerfile、secret values 或第二套服务 registry；
- required/optional 服务使用独立 Compose project，避免 orphan 生命周期串扰；
- deploy、host migration、doctor 与布局 gate 均有可执行入口和离线验证证据。

生产容器部署、端口切换和裸机恢复演练不属于本次目录所有权迁移；这些动作保留给明确的
生产变更窗口，不以一次代码重构暗中执行。
