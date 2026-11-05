## Core network and independent agent boundary (current contract)

Core owns the generic `oc-runtime-net` bridge, with actual Docker name
`${OC_RUNTIME_NETWORK:-one-creator_oc-runtime-net}`. Agentgateway and standalone
owner fragments reference that same existing network. Generate artifacts with
the Operations generator, not manual projection edits; undeclared service
networks fail compilation (both list and mapping attachment syntax).

The legacy `one-creator_hermes-net` is not deleted or migrated by core apply.
Keep it and the old containers/volumes for independent-owner rollback. Core must
not use orphan removal, volume removal, or legacy Hermes teardown. Any old
deployment cutover is an explicit independent-owner action, not an automatic
core post-apply hook. L3 bridge listeners still depend on the host's configured
bridge address; validate host routing before deployment of a new network.

Default core projects are `one-creator`, `agentgateway`, `windows-bridges`, and
`openviking`; optional features are only `happy-relay` and `l3-bridges`. Hermes
locks remain discoverable for compatibility, but core source/build selection
does not acquire or build them. Legacy Notebook/Information provisioning fails
closed without reading or rewriting the host environment.

# Operations — 系统运行与交付面

`ops/` 负责把 `oc_app`、`hands`、`hermes`、`substrate`、`storage` 与 `cockpit` 各 owner 的运行声明
装配到具体宿主，并提供统一部署、观测和恢复入口。它是 conductor，不是这些组件的 owner。

## 只负责四件事

1. **prepare**：校验宿主、环境变量、目录权限、网络和构建前置；
2. **apply**：装配 Compose，执行 up/down/reconcile/release/rollback；
3. **observe**：读取 `substrate/machines` 的期望状态，对照 Docker/host/network 现实；
4. **recover**：组织裸机恢复、部署回滚和跨模块恢复顺序。

当前结构：

```text
ops/
├── environments/core.yaml             核心环境选择哪些 owner fragment
├── startup-catalog.yaml                全仓启动入口、宿主角色与治理处置的单一目录
├── recovery/cli.py                     独立 owner plan/run/status/verify/restore（不自动停服）
├── recovery/README.md                  数据灾备合同与独立 clean-rebuild runbook
├── source_manager.py                   按 owner source lock 获取并物化精确构建源码
├── requirements.txt                    控制面唯一且钉版本的 Python 依赖
├── generate_runtime.py                确定性生成部署与 Operations 投影
├── compose/stack.yml                  生成产物；根 Compose 是薄入口
├── deploy/up.sh                       按 image 构建并替换其全部消费者
├── deploy/reconcile_host_cron.py      幂等维护 OC 自有宿主 cron 块
├── host/nginx/                        nginx 宿主接线说明
└── observe/                           doctor 与声明驱动的现场视图
```

每个 Provider 或共享底座在自己的 owner 目录保存 Dockerfile、compose fragment、runtime descriptor 与
恢复合同。OC App、Work Automation、Hands、Hermes 和 Substrate 各自拥有运行镜像；Operations 只选择、合并和投影。

Hermes 的 Conversation、Team、Notebook、Information 与 Cron 运行态由独立 mock owner 管理，
不参与 core 项目、image build、选装 feature 或 post-apply。历史身份、Home 和容器保留，不自动清理。
core 不再向 Cron Hermes 安装任务或迁移 conversation jobs；旧迁移入口 fail closed。
核心机的显式宿主任务仍通过 host-cron 管理，数据灾备保持独立审批合同。

## 操作入口

```bash
# fresh clone: copy and fill deployment inputs, then use the only mutating entry
cp .env.example .env
./ops/deploy/up.sh --all

# routine release: the working session chooses the changed image. Operations
# resolves every consumer; no project-wide down or dependency restart occurs.
./ops/deploy/up.sh \
  --image one-creator/oc-app:0119

# Reuse an existing product image while force-recreating its consumers.
./ops/deploy/up.sh \
  --image one-creator/oc-app:0119 --skip-build --force-recreate

# apply 没有隐式全量默认值。只有基线恢复/明确整栈收敛才允许显式 --all。
# --image 与 --all 互斥；旧 project:service 拓扑不再是公开发布接口。

# read-only planning and validation
python3 ops/source_manager.py validate-locks
python3 ops/deploy/oc.py plan --image one-creator/oc-app:0119
python3 ops/deploy/oc.py readiness       # 脱敏；只校验 secret，不输出 value
python3 ops/deploy/oc.py preflight --offline
python3 ops/deploy/reconcile_host_cron.py --env-file .env --check
python3 ops/observe/doctor.py --no-alert
python3 ops/observe/infra_view.py
# 默认只检查；确认窗口与回滚路径后才显式 apply
./ops/migrations/infra-to-ops-host-paths.sh --check
./ops/migrations/infra-to-ops-host-paths.sh --apply
```

## 默认宿主模式：开发与部署收敛在同一台机器

`core` 默认声明 `host.mode: converged`。这表示源码编辑、离线测试、镜像构建和运行服务可以发生在同一
台物理机器，不要求另备部署机或 Registry。它不表示开发分支可以直接进入生产运行态：`apply` 只接受
与本地 `origin/master` 相同且无 tracked/untracked 改动的 `master` checkout。开发工作可在同机另一个
branch/worktree 中进行；合并并拉取 master 后再从干净部署 worktree 执行统一入口。

显式 `--all` 时，`core` 采用 `replace-before-build`：先完成 Git、source lock、环境和 Compose 校验并物化源码，再进入维护
窗口，停止本次计划明确管理的旧容器、保留所有 volume/bind mount、定向释放本仓可再生成镜像，然后构建并启动。
未选择的 optional/legacy orphan 不会被隐式停止；此宿主 tailnet 唯一的自建 DERP 属于连接关键的外部
运行态，核心部署不得停止、重建或重启它。为 `a-browser`/`a-win`/`a-cu` 提供容器到 Windows hand
路径的三个 bridge 仍属于默认必需项目。
入口逐个构建不同的本地镜像（不能依赖 Compose 的全局并行参数，因为启用 Bake 时它不会串行化构建
target），再以并行度 1 启动，避免多个 apt/npm/pnpm 中间层同时占满容量受限的宿主。
切换前及成功后会清除宿主级、可再生成的 BuildKit cache，以构建速度换磁盘空间；不会 prune volume。
切换前至少保留 4 GiB，旧运行态释放后、构建前至少 8 GiB，建议 12 GiB。该模式用可预期停机换取低磁盘
峰值，不保留旧镜像的即时回退能力。`readiness` 只读输出 Git、容量、必需环境变量“是否存在”和路径状态，
绝不输出值。

更新一台已经部署的收敛宿主：

```bash
git fetch origin master
git switch master
git pull --ff-only origin master
python3 ops/deploy/oc.py readiness
./ops/deploy/up.sh --image <本次变更所属的完整镜像引用>
```

日常发布必须由正在执行变更的 session 根据上下文选择 image。Ops 不猜测 Git diff 与运行镜像的归属，
也不会因未给目标而退回全量发布。每次 image 发布都会把镜像引用、全部消费者、实际镜像 ID 和健康
检查写入 `ops/.state/image-deployment-receipt.json`。全量回执仅由显式 `--all` 生成。

## 输入与输出

输入：

- 模块自己的 image/Dockerfile/entrypoint；
- owner-local runtime descriptor 中的版本、状态和健康契约；
- `substrate/machines` 的 Machine 声明，以及 `oc_app/modules/operations` 的 Deployed Unit/Expectation 目录；
- 宿主本地、gitignored 的环境与 secret values。

输出：

- 正在运行的容器、宿主任务和网络接线；
- 可丢弃的现场 health state；
- 可审计的部署/迁移 receipt 与恢复结果。

## 禁止事项

- 不保存业务模型、授权规则或 Task mutation；
- 不保存第三方源码、模块 Dockerfile 或 Provider Home；
- 不提交 secret value、登录态或真实生产数据；
- 不创建 Compose 之外的第二套服务 registry；
- 不以 `scripts/`、`utils/`、`misc/` 重新形成杂物桶；
- doctor 只报告漂移，不自动修改业务状态。

## O1 数据灾备入口

[recovery/cli.py](recovery/cli.py) 按环境既有 unit 引用白名单 owner recipe，提供只读 plan、
显式审批 run、status、远端 payload verify、空目标 restore。配置和状态须在仓库外私密目录；
不读默认 `.env`、业务 Home 或真实远端。OC 与独立 Notebook tree 灾备可用；
Omnigent 仅列公开 wrapper/manual/partial，其余 owner 如实 not-configured。

当前发布支持临时/受控本地 bare Git 的真实 GPG 加密 payload，不是只推 manifest；
独立 clone 取回后验 digest，恢复另行审批并解密。网络 transport 和 LFS 显式不支持，生产门 blocked。
run 永不自动停/起全栈，回执要求人工恢复写者；run ID 不是跨 owner checkpoint。
host-cron 只新增显式 opt-in 的已发布 run **verify-only** 行；未配置不安装数据备份 cron，
不把每晚定时运行等同于停写窗口审批。细节与配置见 [恢复合同](recovery/README.md)。

详细分阶段计划见
[`docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md`](../docs/briefs/hermes-ops-runtime-boundary-spec-and-plan.md)。
