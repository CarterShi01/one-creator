---
doc: execution-plan
title: "OC 适配 Contexture 2.0：平迁、改造、新增与执行计划"
status: closed
owner: agent-interface
created: "2026-11-08"
related:
  - ./contexture-dynamic-node-graph-runtime-research.md
  - ../verification/contexture-runtime-upgrade-summary-and-acceptance-20261108.md
  - ../design/20-modules/collaboration.md
  - ../design/20-modules/work-planning-two-stage-disclosure.md
  - ../design/30-interfaces/cockpit.md
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}, "MD013": false} -->

# OC 适配 Contexture 2.0：平迁、改造、新增与执行计划

> 状态：已收尾（2026-11-09）。未完成/未验证事项见 [任务收尾 TODO](./contexture-2-oc-adoption-todo.md)。
> 本文是方案与执行计划，不是现状描述；现状以 `docs/design` 与代码为准。
> 框架侧对应：`contexture-mcp` 2.0.0（managed runtime、导入导出与合并、有界内存），
> 规范决策见其 `spec/managed/decisions.md` R01–R14。

## 0. 目标

OC 是"超级个体的上下文与执行系统"。它最核心且变化最频繁的树——Team Profile 与能力树——
目前是代码级静态的：roster 变更需要 PR 与重启（ADR 0118），`/learn` 与 SkillOpt 批准后只产生
"允许后续 PR/apply"的 receipt，Project Type 依赖先发布 Team Role（ADR 0146），Role Map 由离线
文件双真相呈现。Contexture 2.0 提供受治理的在线编辑、版本化、热切换与每会话固定版本。本计划把
OC 的 Team/能力体系从"代码发布"推进到"受治理的在线编辑"，同时不扩张 Contexture 的业务语义。

完成定义（本轮）：在本地可执行地证明——运行中新增/修改 Skill 或 Profile → 一次审批 → 自动发布
→ Panel 立即可见 → 新会话使用新代、进行中的会话保持原代；static 模式零回归；交付物（Personal
镜像、vendor 安装）可启动。

## 1. 已确认的产品决策（2026-11-08）

1. **唯一权威**：managed graph 是 Team 的唯一运行时权威。Python 源码只作为种子与锁定系统核心
   （核心变更仍走代码发布）；ExpertCompose 降为 bundle 导入来源，不再是平行权威。
2. **编辑权**：Founder 与 Tenant admin 可提交；Agent 只能提案（preview）。一次审批同时覆盖草稿
   与 `protected_dependents`；审批通过的提交自动发布，状态在 UI 可见。
3. **彻底切换**：现有 Task/Session 为测试数据，不迁移、不回填、不兼容。每个 Task/Session/Attempt
   创建即携带 graph 版本（必填）；新的使用当前服务代，已开始的保持其固定代直至结束；切换后删除
   静态 Team 双路径。真正删除任何数据前仍单独确认。
4. **可变区**：`work/*`、`team/ops`、安全与发布链为 `mutable:false` 屏障；Profile/Type/Skill 区开放；
   可新建 Skill、可绑定已部署 Tool，不可上传代码；运行时写入的指令仍走 typed-template 审阅。
5. **Architecture** 暂保持源码审阅的静态事实（每次部署重新导入 disclosure-only 图）。
6. **Project 导航图**只读开放给 Agent，排在 Team 之后。
7. **Bundle/合并**先用于自有多实例（个人/dev/prod）。
8. **规范**：接受当前候选 managed 规范作为 v1 基线（Python 参考实现）。

## 2. 三类工作

### A. 平迁（行为不变，接上 2.0）

| ID | 事项 | 验收 |
| --- | --- | --- |
| A1 | 依赖闭包：`contexture-mcp>=2.0,<3`、source lock、vendor、`uv.lock`；Personal requirements 补 `rfc8785`/`jsonschema-rs`/`rpds-py`；镜像契约检查覆盖框架完整依赖闭包 | 新 clone 按 README 安装成功；Personal 依赖检查通过；`import oc_app.hosts.service.main` 冒烟 |
| A2 | static 路径零回归 | OC 全量 Python gate 在 2.0 下通过 |
| A3 | 对接层只用公开 API（替换 `_settle`、`runtime._coordinator`、`TypeHintBinding._derived`） | grep 无框架私有符号引用 |
| A4 | 组合改用 `ManagedGraphHost`：OC 提供 `OCHostPolicy` 与 OC Tool 执行适配器（按 binding 认证） | 对接层显著瘦身；原 graph 测试通过 |
| A5 | Runtime/Architecture 独立 graph_id；Architecture disclosure-only | 既有隔离测试通过 |
| A6 | 生产入口：`OC_GRAPH_MODE`、`OC_GRAPH_STORE`；SeedManifest 生成工具 + 已评审种子提交 | managed 模式可启动并 seed |
| A7 | 一次性 shadow 门禁：managed Catalog 与 `current.v2.json` 零差异 | CI 检查脚本 |
| A8 | 测试去环境耦合；前端合约测试导入修复 | 无 devbox 目录/硬编码路径依赖 |
| A9 | 运维：图存储卷、`doctor`/`backup` 接入升级与回滚、快照与窗口配置 | 部署自检覆盖 |

### B. 改造（按新架构与产品目标重做）

| ID | 事项 |
| --- | --- |
| B1 | 收敛 Team 唯一权威（决策 1）：静态 ROSTER 只做种子与锁定核心；ExpertCompose 走 bundle 导入 |
| B2 | `/learn`、SkillOpt、Draft 闭环：批准 → 准入事务提交 → 自动发布 → 新会话生效 |
| B3 | Profile 版本化与 Task/Session/Attempt 必填版本固定（决策 3，无兼容分支） |
| B4 | worker 可信已安装能力来源（`WorkerCapabilitySource`） |
| B5 | Role Map / Architecture 视图取自服务代；`current.v2.json` 退出运行链 |
| B6 | Cockpit Team 页 `/2`，与服务代同源、授权过滤 |
| B7 | Project Type / Runner 引用稳定 Profile 业务 ID |
| B8 | 外部 MCP 新 Tool：绑定已部署 binding、免重启 |
| B9 | Reconciliation / `/adopt` 写 Team 带 exact pin |

### C. 新增

| ID | 能力 |
| --- | --- |
| C1 | Cockpit Team 版本管理：历史、diff、节点历史、revert；`protected_dependents` 审批视图 |
| C2 | 可变区/锁定区分层（决策 4） |
| C3 | Team 配置环境推广：bundle 导出导入 + 三方合并 |
| C4 | Project 导航 disclosure-only managed 图（只读开放 Agent） |
| C5 | 发布状态可见：committed / desired / preparing / active / failed |
| C6 | 用户主动把 Task 升级到新代 |
| C7 | Agent 只能提案、不能自批 |
| C8 | 图存储纳入 Storage Catalog 备份恢复合同 |

## 3. 执行计划

按依赖顺序推进；每步完成即提交并推送 `feat/contexture-2-adoption`，在本文 §5 记录证据与偏差。

| 阶段 | 内容 | 退出条件 |
| --- | --- | --- |
| P0 基线 | A1、A2、A3、A8 | 新 clone 安装与 static gate 通过；无私有 API 引用 |
| P1 组合 | A4、A5、A6、C2、C7 | managed 模式经 `OC_GRAPH_MODE=managed` 启动、seed、发布；屏障与提案权生效 |
| P2 Team 动态核心 | B1、B2、B3、B5、B6、B7、C5 | 端到端：运行中改 Skill → 一次审批 → 自动发布 → Team 树 v2 可见 → 新会话新代 |
| P3 门禁与运维 | A7、A9、C8 | shadow 零差异脚本；doctor/backup 接入部署自检 |
| P4 体验与执行 | C1、C6、B9、B4、B8 | Team 历史/diff/revert HTTP 面；worker 能力来源 |
| P5 扩展 | C4、C3 | Project 导航图；bundle 推广 |

## 4. 风险与约束

- OC Tool 执行 ABI（`TypeHintBinding`/pydantic 校验、resolver/context 参数、Channels 生命周期）必须
  无损映射为 binding 级 `ExecutionAdapter`；不支持的 Tool 显式拒绝并列出，而不是静默降级。
- 本机为 2 核 arm64、无 C 编译器：前端完整构建与原生镜像构建可能只能做静态与脚本级验证，
  需标注。
- 部署机专项（真实身份、TLS、多机、物理断电）保持"递延、未通过"。

## 4.1 运行手册（managed 为唯一 Team 权威，静态 Team 已删除）

```bash
# 图存储默认在 Storage Catalog 的 oc.runtime-graph（$OC_STORAGE_ROOT/state/graph/runtime）；
# 也可用 OC_GRAPH_STORE 指定绝对路径。空存储在首次启动时由本构建的已评审种子 seed（只一次，绝不覆盖）。
uv run python -m oc_app.hosts.service.main
# 离线运维（停服务；journal 单写者）
uv run python -m oc_app.bootstrap.graph_admin status|doctor|seed
uv run python -m oc_app.bootstrap.graph_admin export > team.bundle.json        # 自有实例推广
uv run python -m oc_app.bootstrap.graph_admin promote --bundle team.bundle.json
uv run python -m oc_app.bootstrap.graph_admin migration-export > m.json        # 锁定核心变更
uv run python -m oc_app.bootstrap.graph_admin migrate --bundle m.json          # 新构建的新 store
```

- MCP 线协议为 managed 网关（`contexture_discover/inspect/open/invoke_read_only/invoke`），引用必须是
  discover 返回的 `ctxg:` 引用，不再接受路径字符串；`Contexture-Select` 头只做收窄，令牌
  `contexture_select` claim 是上限（与旧静态网关同语义）。
- 自动化 worker 读取服务代花名册：`OC_AUTOMATION_TEAM_URL` + `OC_AUTOMATION_TEAM_TOKEN`（缺失即拒绝启动）。
- Team 变更：类型化草稿 `oc.team-graph-draft/1` → Founder 一次批准 → 自动提交与发布；自由格式草稿
  （能力建设）的批准仍是“授权代码改动/PR”，对应决策 1 的核心代码发布路径。
- 回滚到旧代码：旧构建以其接口重新发布 head；新构建期间新增了旧代码没有的 Tool 绑定时发布以
  `binding_unavailable` 拒绝，需先 revert 对应修订。
- 备份：停服务后 owned backup 以 `tree` 资源捕获 `state/graph/runtime`（已验证 backup→verify→restore→doctor）。

## 5. 进展记录

（按阶段追加：提交、证据、偏差与待决事项。GitHub CI 已停用，以下证据均为本机门禁：
selftest 命令清单 + graph/runtime-review 单测，2 核 arm64。）

### P0 基线（完成，`abb0bc8e`）

- A1：`contexture-mcp>=2.0,<3`；source lock → `6de9650`（v2.0.0）；`uv.lock`；Personal
  requirements 补 `rfc8785`/`jsonschema-rs`/`rpds-py`，`personal_image.py` 以
  `vendor/contexture/pyproject.toml` 为准检查框架依赖闭包（缺失即失败，旧 lock 负例验证）。
- A2：本机门禁 41/41 通过（含两个原有失败的修复）。
- A3：`_settle`/`_coordinator`/`_derived` 已替换为 2.0 公开 API（`settle`、
  `ManagedRuntime.graph_id`、`TypeHintBinding.call_contract`）；grep 无框架私有符号。
- A6（一半）：`tools/architecture/generate_graph_seed.py` + 已评审种子
  `oc_app/runtime/graph-seed.runtime.json`（480 节点，`oc.runtime.main`，已有 ID 永不重生成）。
- A8：inventory fixture 入库、node 路径来自 `OC_NODE`/PATH、facade 路由数 165、web-next 合约导入修复。

### P1 组合（完成）

- A4/A6：`oc_app/bootstrap/graph_managed.py`（`OC_GRAPH_MODE=static|managed`、`OC_GRAPH_STORE`
  绝对路径）、`graph_policy.py`（`OCHostPolicy`）、`graph_admin.py`（离线 `seed`/`status`）；
  `hosts/service/main.py` 按环境选择；managed 下 MCP 面为框架 `ManagedMCPServer`，owner/发布
  在其 lifespan 内打开，服务启动从不隐式 seed，未 seed 则拒绝启动。
- 每次启动以部署身份把已接受 head 按当前构建发布（构建摘要写入 release manifest 的
  dependency）；Tool 绑定在图中以“接口”标识（ABI/schema/effect），普通代码部署不产生图事务。
  **偏差/待决**：锁定核心 Tool 接口变更会在发布时 `binding_unavailable`，需要“核心迁移”流程（P2/B1）。
- C2：根节点除 `team` 外均为 `mutable:false` 屏障；`team` 锁定但允许新建可变 Profile；
  `team/<profile>`（Role）可变；`team/ops`、`team/security` 为屏障。
- C7 与决策 2：所有已认证调用者可读；Founder/tenant admin 可预览/提交/审批/发布；Agent
  （hand/oauth_mcp/client 凭据）仅能预览；人的提交必须对精确预览做一次显式审批（审批绑定
  protected_dependents）。发布 worker 仅以部署身份运行。
- 证据：`oc_app/tests/test_graph_managed.py` 7 项——设置校验；种子覆盖；seed 一次、分层、
  重启不重 seed；未 seed 拒绝服务；Founder 新增 Skill → 审批 → 提交 → 热发布（新代可见，
  进行中请求保持旧代），Agent 提交/审批被拒、成员不能提案、`work/*` 屏障拒绝；service host
  managed 模式完整 ASGI lifespan；admin CLI。
- 框架侧顺带修复（contexture 2.0.1，OC 已升级到 `c1b7645`）：发布被拒时 `ReleaseManager.wait()` 立即返回 `failed`
  而非等到超时报 `pending`。

### P2 Team 动态核心（进行中）

- B1（完成）：managed 模式下 `AcceptedTeamCatalog` 接入生产组合（`hosts/service/main.py`），
  Team 读取（HTTP `ManagedHttpApiApplication`、MCP Tool 调用）只来自当前服务代；未服务时
  HTTP 返回 503，绝不回落到静态 ROSTER。路由 selection 取已接受 head 的节点集（运行时新建
  节点免重启可路由），授权仍由 admission 与 OC 域检查负责。
- B2（完成）：类型化 Team 图草稿 `oc.team-graph-draft/1`（`add_skill`/`update_skill`/
  `add_profile`/`update_profile`），`graph_team_drafts.py` 做封闭、确定性的翻译（不求值源码、
  不绑定代码）；`review_draft_graph(proposal_id="")` 自动生成精确提案；Founder 一次
  `decide_draft(approve)` 同时批准变更与发布（审批绑定 protected_dependents），随后自动
  commit → 发布请求 → 本实例切换到新代；outbox 仍是部分失败时的恢复路径。自由格式草稿保持
  代码发布路径。
- 证据：`test_graph_team_drafts`（3 项）；`test_graph_managed` 新增 Team 草稿一次审批自动
  发布、HTTP roster 随服务代变化（新 Profile 带新代 `graph_version`，未服务 503）。
- B3（完成，按决策 3）：`ProfileGraphVersion` 增加 `profile_digest`（Profile 子树——节点、Skills、
  Tools——的 canonical 摘要）；Work 用 `same_profile_version` 比较固定值与当前值：无关发布不再让
  既有 Task 报 `upgrade_required`，`task_execution` 返回原固定版本（按固定代执行）；只有该 Profile
  本身变化才需显式升级。无摘要的旧坐标仍按精确坐标比较。Team tree 人类视图不含该摘要（TS 合约不变）。
- C6（完成）：`POST /v1/work/tasks/upgrade-profiles`（`upgrade_task_profiles`）由用户在当前 Task
  修订上一次性把各分配升级到当前 Profile 版本，未变化的 Profile 报 `unchanged`。
- C5（完成）：`GET /v1/graph/status`（任一已登录调用者）返回 `state`
  = `not_serving`/`preparing`/`failed`/`desired`/`active`，以及已提交修订、desired/serving
  epoch、generation、最近一次尝试与错误码、构建摘要。UI 展示属 C1/P4。
- B7（验证）：Profile 业务 ID 为图扩展中的 `profile_id`（provider 拒绝变更），Project Type 与
  分配按它解析；测试把 `team/dev` 节点改名为 `backend` 后花名册仍以 `dev` 解析同一节点。
- B5/B6（Team 部分完成）：Panel `/api/team/tree` 已优先读取 OC App `/v1/team/tree`；managed
  模式下它返回服务代的 `oc.team-tree/2`（测试覆盖新 Profile 可见），不再拼接 `current.v2.json`。
  `/api/system/role-map`（全应用 Role Map）仍读离线 `current.v2.json`：按决策 5 Architecture
  暂保持源码审阅静态事实，后续若改需另立项。
- B8（完成）：原生适配器按“绑定契约”认证（R10，`node_id=None`），运行时新建、引用已部署绑定的
  Tool 节点免重启即可准备与执行；草稿新增 `bind_tool`（`binding_of` 指向已部署 Tool，复制其精确
  绑定描述符，不能上传代码）。同时修正：绑定 `portability.version` 由 Python 补丁版本（如 3.12.3）
  改为主版本 `3`——补丁版本只在发布清单的 environment 中固定，否则换机器/升级 Python 后图即不可发布。

### P3/P4 进展

- A7（完成）：`tools/architecture/check_managed_shadow.py`：把当前静态 Runtime 降成 managed 种子
  并与 `current.v2.json` 的 Runtime 面逐 ref 比较（kind/name/description/parent/members），零差异
  才通过。首次运行发现离线 Role Map 已陈旧（master 新增 6 个节点未重新生成）；已用仓库生成器重新生成，
  现 480/480 零差异。本地门禁新增 seed `--check`、role-map `--check` 与 shadow 三项。
- A9（部分）：`graph_admin doctor`（框架 store doctor：链、回执、语义重放）。
- C1（完成，HTTP 面）：`GET /v1/graph/history|diff|node-history`，`POST /v1/graph/revert`
  （Founder 一次决策 → 审批 → 提交 → 发布；Agent 只得到提案）；Cockpit 页面未做。
- C1/C5/C6 BFF：Panel 新增 `/api/graph/{status,history,diff,node-history}`（GET）与
  `/api/graph/revert`、`/api/work/tasks/upgrade-profiles`（POST）转发到 OC App；授权仍在 OC App。
  Cockpit 页面本身（React）未做。
- B9（完成）：`ManagedReconciliationVersions`——Reconciliation/`/adopt` 的 Owner 写入携带精确
  图钉（graph、revision、definition digest + 构建与种子身份摘要）；`hold` 对陈旧钉拒绝并在进程内
  串行化。此前 managed 模式会因无此来源而拒绝所有带 Owner 操作的对账。
- C3（完成，自有多实例）：`graph_admin export > 文件` / `promote --bundle 文件 [--base 1]`：三方合并
  （共同基为已评审种子 revision 1），干净则作为一次 reconcile 事务提交（锁、屏障、admission 照常），
  冲突只报告不提交。测试覆盖 dev→prod 推广、重复推广 noop、同字段双方不同修改报冲突。

### 收尾轮（完成）

- 核心迁移：锁定核心 Tool 接口变化时，`graph_admin migration-export`（旧 store）→ 新构建 seed
  新 store → `graph_admin migrate --bundle`：三方合并（旧种子→新种子、旧种子→旧 head）把运行时
  Team 修改带到新核心上，冲突只报告。测试模拟锁定核心描述变化：新核心生效、Team 修改保留。
- 后台消费者：进程内无后台 Team 读取；进程外的自动化 worker（Prefect）在 managed 模式下改为
  `RemoteProfileCatalog` 读取 OC App 服务代花名册（`OC_AUTOMATION_TEAM_URL`/`_TOKEN`，缺失即
  拒绝），不再从源码重建第二份 Team 权威。
- C8：Storage Catalog 新增 `oc.runtime-graph`（`state/graph/runtime`，authority，snapshot 恢复），
  owned-resources 清单登记 dataset `graph.runtime`、备份配方 `contexture-store` 与退役门；
  `OC_GRAPH_STORE` 未设时取 Catalog 位置。测试：owned backup 以 `tree` 资源备份 → verify →
  恢复到新根 → `graph_admin doctor` 通过、定义摘要一致。
- A9：Personal compose 透传 `OC_GRAPH_MODE`（默认 static）；图存储位于既有存储卷，随 Personal
  停写维护与备份流程。
- B5：`GET /v1/graph/role-map-surface` 由服务代计划生成 Runtime 面（`contexture.node-catalog/v1`），
  未修改的种子与评审的离线 Role Map 480 节点结构完全一致；Panel `/api/system/role-map` 在 managed
  模式下用它替换 Runtime 面（同一严格校验，Python/TS 摘要一致），static 模式仍读离线文件。
- C1 UI：Cockpit Team「治理」页新增「版本与回滚」（发布状态、修订历史、与上一版差异、确认后回滚；
  static 模式显示未启用）。web-next/desktop 类型检查、lint、生产构建通过。
- 修正：`graph_admin export` 改为输出到标准输出（仓库边界禁止 `oc_app` 直接写文件）；本地门禁加入
  storage 自检。

### 合入 master（local-first Personal runtime）后的修复

master 新提交引入的、在 master 本身也失败的检查，已在本分支一并修复：内容存储改为 local-only
后测试夹具仍用 OpenViking（`content_fixture` 与 5 个 check 改为 local）；`service.py`/`services.py`
直接写存储根环境变量违反路径边界（改由 `content_store_from_env(storage_root=...)` 在 storage 包内
处理）；project 适配器重命名后 owned-resources 清单、运维声明与文档的引用失效；新增的 release-registry
systemd 单元未登记到 startup catalog；`test_graph_bootstrap` 仍 patch 已删除的 `OpenVikingConfig`。
未修：`check_project_tree_cutover` 测的是要求 OpenViking 的一次性迁移工具，与 local-only 方向矛盾，
属 master 自身取舍。

### B4 / C4（完成）

- B4：`hands/task_sessions/provider_capabilities.py`——managed 下 Profile 材料由 OC 按固定代经
  MCP 提供，worker 无需“安装 Profile”；需证明的是所选 Agent 的 harness 在所选在线 Host 上就绪，
  由 Provider（Omnigent）清单 `get_host().harness_readiness` 与 `list_agents()` 证明。证据只取该
  harness 自身就绪，hold 在进出两端重新取证，撤销即拒绝。managed 服务时自动挂到 Task 会话。
  测试含真实 `TaskSessionApplication.start` 准入与撤销后拒绝。
- C4：导航图为同一 journal 中的独立 `disclosure_only` 图 `oc.project.navigation`：Founder
  `POST /v1/graph/project-navigation/refresh`（首次 seed，之后经既有 producer 以本人审批提交）；
  `GET /v1/graph/project-navigation` 对任一调用者（含 Agent）按其自身 Project 可见性过滤，Agent
  不能刷新。
- Playwright UI 合约：本机已能运行（无 root 补齐系统库），但 managed-team/smoke 几乎全部失败，
  包括与本改动无关的 M1 探针页（元素存在但 hidden）；同机另一会话同时在跑全套 Playwright，且
  master 上 ui-contract mock 仍拦截 `/api`（该会话正在改为 `/v1`）。本机无法给出可信结论，记为
  未验证。

### 删除静态 Team 路径（所有者 2026-11-08 确认）

- 服务入口只运行 managed：`OC_GRAPH_MODE` 只接受 managed（`static` 明确报错“已删除”）；空存储首次启动
  自动 seed；修正 `main.py` 中 Team catalog 变量遮蔽存储 catalog 的缺陷。
- 删除：自动化 worker 的源码 Team 分支、OC App `/v1/team/tree` 的静态来源响应、Panel 静态 Team 树拼装与
  `OC_TEAM_TREE_LEGACY_STATIC`、前端对 `oc.team-tree/1` 的接受。静态 ROSTER 声明保留为种子与锁定核心。
- 发现并修复（MCP 线协议随之完全 managed）：框架 `ManagedMCPServer` 未把 bearer principal 绑定到
  `current_principal()`，真实 HTTP 下所有已认证调用被拒（Contexture 2.1.1 修复）；managed 路由丢失了
  静态网关的每主体表面上限——`OCHostPolicy.authorize_request` 与原生 Tool 路由按令牌
  `contexture_select` claim 求交，`Contexture-Select` 头经框架新端口 `selection_resolver`
  （Contexture 2.1.0）只做收窄。`check_runtime_http` 改为 managed 语义验证三项安全属性。
- 前端：`StaticTeamTreeSnapshot` 已从合约删除（`TeamTreeSnapshot = ManagedTeamTreeSnapshot`），workspace
  不再按 `oc.team-tree/1` 分支；web-next `tsc -b`、lint、Panel 99 项测试通过。`web-next/ui-contract` 的
  `m8TeamTreeFixture` 仍是静态 mock，由正在把 mock 改为 `/v1` 的另一会话一并换成 managed 夹具（已通知）。
- 保留：`build_service_host` 仍可在单元测试中以非 managed 组合构建（夹具）。
- B1 完成（决策 1）：ExpertCompose 改为导入来源——`graph_admin import-expertcompose --bundle blueprint.json`
  把已发布 Blueprint 投影成类型化 Team 草稿并逐条受治理提交（缺失 Profile 新增、已有更新、Skill 增改；
  锁/屏障拒绝的报告为 skipped）。生产中它不能再作为并行权威（注入 managed catalog 时显式拒绝
  `OC_EXPERTCOMPOSE_URL`）。
- `check_project_tree_cutover`：迁移 CLI 改用服务同款 `content_store_from_env()`（local），测试通过。

### 本轮未做（需要外部条件或产品/安全决策，已绕过）

- B1 剩余：ExpertCompose 改为 bundle 导入来源（外部服务）。
- master 自身遗留（非本次范围）：`deployment/personal_restore.py` 的恢复引擎按旧的五服务 OpenViking 版
  Personal 设计，而当前 Personal 为九服务（Prefect、Omnigent Postgres 等，无 OpenViking）。需要按新服务集
  重新设计恢复任务（各服务数据如何备份、恢复顺序与探针），且必须在可运行 Docker 的环境验证。
- ExpertCompose 服务端（外部）：本地只实现了 OC 侧导入；Blueprint 的发布/拉取仍由 ExpertCompose 服务负责。
- 约束（保留）：managed 模式下，任何新增的进程内 Team 读取都必须处在 catalog request 作用域内
  （HTTP/MCP 已由宿主建立），否则 `profile_scope_invalid`；进程外消费者用 `RemoteProfileCatalog`。
