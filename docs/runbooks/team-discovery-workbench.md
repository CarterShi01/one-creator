# TeamOps 工作台运行配置

> 2026-11-05 切换：TeamOps 不再读取 Session、维护 learning task/batch/cursor 或创建来源采集日程。
> Agent Session、上传会话与持续 Coverage 统一由 Agent → 知识同步的 Reconciliation 管理；
> TeamOps 只消费受治理的 Team Draft 和已审 Taskset。

管理入口唯一为 Contexture `team/ops`，Python 类名 `TeamOps`。Cockpit、其他 Hand Agent 与独立 Team Hermes
均调用同一组 TeamOps Skills/Tools 和 `TeamOpsApplication`；没有管理 Profile。

## 外部来源与检查器

发现接口组合已有策展源、GitHub、npm Registry、MCP Registry、Hermes Hub 与指定 HTTPS URL。候选必须先固定内容和摘要，
再运行适用于该类型的检查。检查器只探测已有安装，不在服务启动或请求期间安装软件：

- `skill-scanner`：Cisco Skill Scanner CLI，配置 `OC_SKILL_SCANNER_BIN` 或加入 `PATH`。
- `skills-ref`：Agent Skills 的参考校验器，配置 `OC_SKILLS_REF_BIN` 或加入 `PATH`。它只作为参考结构检查，
  不标为生产安全门。
- SkillOpt-Sleep：保留现有固定已审 Taskset 的原生优化 Provider。

未安装的工具通过 `/v1/team/ops/acquisition-sources` 显示 `unavailable`。来源登记表示可检索资料，
不表示对应程序已经部署。

Pipeline 固定 `inspect → prepare → validate → review → effective` 的节点协议，不固定节点内的来源。
Team Hermes 使用受控 `web` 工具调查任意公共来源，并用 `oc-app` Contexture Tool 把结果写为标准产物。
Team 与对话 Hermes 锁定上游 v0.21.0，直接使用其原生 MCP 2 Streamable HTTP 客户端；OC 源码扩展
只保存有界 Run ownership metadata，并为 `/v1/runs` 补充有序、可续传的 Tool 追踪事件，不介入 MCP
或 Agent 执行。身份接口只有在 `oc-app`
工具发现成功后才会报告工具面 ready。
有 Source Adapter 时优先使用其确定性 search/resolve；没有适配时可保存公共 HTTPS 链接。仓库包含多个
`SKILL.md` 时先生成组件目录，选择后只固定该组件的文件、commit 与 digest。

## 独立轻量 Team Hermes

`hermes/instances/team/compose.yaml` 复用同一个锁定 Hermes 镜像，只启动一个 API 进程。它有独立 Home、
模型凭据、Session、工作区和 Team scope OC token；不挂载 Resident Home 或 Docker socket。Agent 只在能力建设回合
中创建，空闲时没有模型推理。固定已审 Taskset 的定时优化继续由 TeamOps/SkillOpt Provider 拥有，
不读取 Agent Session。对话与 Team 是两个同级常驻实例，分别位于
`hermes/instances/conversation` 和 `hermes/instances/team`，共享代码与镜像，运行状态彼此隔离。

API-only 入口启动时必须执行 MCP discovery。`GET /team/identity` 的
`tool_plane.oc-app.status` 只有在实际注册到工具后才是 `ready`；配置存在但工具数为零仍是 `unavailable`，
`POST /v1/runs` 会在创建模型前返回 503。Team 实例只向模型开放 `web` 和 `oc-app`，不开放 terminal、file
或 code execution。这样 Hermes 可以处理异构公网材料，同时无法通过 shell 读取管理凭据或绕过 TeamOps。
`oc-app` 内允许以 `team` 为根的完整子树，包括所有 Profile Role 及 `team/ops` 管理分支；实例使用 Hermes
原生 fail-closed `pre_tool_call` hook 拒绝根级 discover、MCP Prompt/Resource 导航和 Team 之外的一级
Role。配置缺少该 hook 时 Team 进程拒绝启动。
Hermes 的 MCP include 过滤只向模型注册 `contexture_discover`、`contexture_inspect`、`contexture_open`、
`contexture_invoke_read_only` 和 `contexture_invoke` 五个通用协议操作；它们不是五项 Team 业务能力。`contexture_open("team")` 返回当前
Roster 和 `team/ops` 的一层卡片，打开 `team/ops` 再返回 inspect/discover/develop/govern/operate；随后按
实际问题继续逐层披露 Skill、Tool 与参数。因此 Team 领域完整可达，但不会一次递归注入整棵树。
被排除的其他 MCP 协议工具不占模型工具定义。
TeamOps Contexture Tool 返回的是精简 agent 回执；Cockpit HTTP API 继续提供完整文件预览和事件历史。

准备独立状态目录并复制配置：

```sh
mkdir -p oc-storage/providers/hermes-team-ops/home oc-storage/providers/hermes-team-ops/workspaces
chmod 700 oc-storage/providers/hermes-team-ops/home
cp hermes/instances/team/config.example.yaml oc-storage/providers/hermes-team-ops/home/config.yaml
```

在该 Home 配置专用模型凭据。部署环境设置：

```text
OC_TEAM_HERMES_URL=http://team-hermes:8644
OC_TEAM_HERMES_KEY=<独立 API key>
OC_TEAM_TOKEN=<仅含 TeamOps 能力建设权限的 OC token>
```

从仓库根目录启动：

```sh
./ops/deploy/up.sh --image one-creator/hermes-agent:cc
```

默认资源上限是 1 GiB、0.75 CPU；交互建设最多同时运行 2 个回合。单回合最多 8 次
模型迭代、单次输出上限 4096 tokens；每日最多开始 16 次、确认用量 250000 tokens。可通过
`OC_TEAM_HERMES_MAX_TURNS`、`OC_TEAM_HERMES_MAX_OUTPUT_TOKENS`、`OC_TEAM_HERMES_DAILY_START_LIMIT` 和
`OC_TEAM_HERMES_DAILY_TOKEN_LIMIT` 调整。每项建设使用独立工作目录和连续 Session。运行回执写入
`/state/receipts`，重启会将未完成回合标为 interrupted。

只发布本模块时使用受管入口逐项选择服务：

```sh
./ops/deploy/up.sh \
  --image one-creator/hermes-agent:cc \
  --image one-creator/oc-app:0119
```

该目标发布会按 `managed_build_bases` 从锁定的上游 Hermes 源码重建基础镜像，再构建共享 overlay。
Compose 仅以 `--no-deps` 重建所选容器；Conversation 与 Team 因此可以在同一次升级中切到相同镜像 ID。
Conversation 使用版本化源码卷，避免旧卷中的 Hermes 源码遮住升级后的镜像。

该命令不会选择 DERP、Hermes WebUI、Schedule 或其他无关服务。若镜像已经由同一提交构建，可附加
`--skip-build`。只修改挂载配置且 Compose 判断无需替换容器时，再附加 `--force-recreate`；该参数必须与
`--image` 可重复使用；Ops 会解析并替换这些镜像的全部消费者，同时继续保留 `--no-deps`。
不要为了 TeamOps 变更执行显式 `--all`。

`OC_TEAM_TOKEN` 必须同时出现在 `OC_APP_TOKENS_JSON`，并声明 `oc:mcp` scope；其 claims 必须包含
`credential_kind: hand` 和 `permissions: [team.optimize]`。部署预检会校验这项跨服务凭据契约，避免
Team Hermes 进程健康、但 OC App 工具面因身份类型不完整而不可用。

Team 进程启动时只加载自己 `/state/home/.env` 的模型凭据，再展开 `config.yaml` 中的引用；不会读取
Resident Hermes Home。缺少 `HERMES_MODEL_API_KEY` 时启动失败，避免把未展开的占位符发送给推理路由器。
Team Profile 固定开启 Hermes 的工具执行提示；只陈述“接下来会调查”而没有工具调用或最终结果，不视为
完成建设回合。

本 runbook 只供运维和验收，不会被 Team Hermes 读取，也不进入 LLM 提示词。运行时边界由
`hermes/instances/team` 的实例声明、启动校验和 `TeamOps` 类型化协议承担。

Team 与对话 Hermes 使用 v0.21.0 自带的 MCP 2 客户端；OC App 的 MCP 2 依赖仍由
`distribution/package/oc_app/Dockerfile` 独立持有。不得把应用依赖安装进 Agent 镜像。

## 业务边界

来源采集只存在于 Reconciliation。它把已授权 Session/upload 的 exact plan 形成 Team Draft，
不让 TeamOps 重建 cursor、batch、recommendation 或 Schedule。Team 页只审核 Draft，以及用已经人工审核的
Taskset 运行受限 SkillOpt。能力建设固定来源版本后，通过 `prepare-capability-change`
生成版本化结构改动，无需用户手写 YAML；
`record-target-validation` 只接受绑定当前改动的目标 Hand 运行与证据引用，随后
`submit-capability-change` 才能送成既有 Team Draft。最终批准和应用继续走原有治理链路。

## 验证

本地开发工作区的 Contexture 位于与 `one-creator` 同级的 `../Contexture`。生产部署仍由
`oc_app/runtime/contexture.source.lock.yaml` 将同一锁定提交物化到 `vendor/contexture`，供 Compose
只读挂载；两者是开发路径与部署路径的区别，不是两份 Contexture 定义。

```sh
PYTHONPATH="$PWD/vendor/contexture:$PWD" .venv/bin/python -m oc_app.tests.check_system_roles
PYTHONPATH="$PWD/vendor/contexture:$PWD" .venv/bin/python -m oc_app.tests.check_team_acquisition
PYTHONPATH="$PWD/vendor/contexture:$PWD" .venv/bin/python -m oc_app.tests.check_reconciliation_contract
.venv/bin/python -m hermes.instances.team.check_service
docker run --rm --entrypoint /opt/hermes/.venv/bin/python \
  -e PYTHONPATH=/opt/hermes:/one-creator:/opt/contexture \
  -v "$PWD:/one-creator:ro" -v "$PWD/vendor/contexture:/opt/contexture:ro" \
  one-creator/hermes-agent:cc /one-creator/hermes/instances/team/check_service.py
```

模型替身只验证进程隔离和生命周期；候选行为有效性必须在其目标 Role/Hand 的真实运行环境中验证。
