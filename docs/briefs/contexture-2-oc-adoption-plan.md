---
doc: execution-plan
title: "OC 适配 Contexture 2.0：平迁、改造、新增与执行计划"
status: in-progress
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

> 状态：执行中。本文是方案与执行计划，不是现状描述；现状以 `docs/design` 与代码为准。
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

## 4.1 managed 模式运行手册（当前实现）

```bash
# 1. 停服务（journal 单写者），首次 seed（只做一次；已存在则不覆盖）
export OC_GRAPH_MODE=managed OC_GRAPH_STORE=/srv/oc/graph   # 绝对路径、本地盘
uv run python -m oc_app.bootstrap.graph_admin seed
uv run python -m oc_app.bootstrap.graph_admin status          # revision / nodes / watermark
# 2. 启动服务：启动时以部署身份把已接受 head 按当前构建发布并开始服务
uv run python -m oc_app.hosts.service.main
```

- 不设 `OC_GRAPH_MODE`（或 `static`）时行为与之前完全一致。
- Team 变更：提交 `oc.team-graph-draft/1` 草稿 → `POST /v1/team/draft-graph/review`
  （`proposal_id` 留空自动生成）→ Founder `decide_draft(approve, reviewed_digest)` → 自动提交并发布。
- 回滚到旧代码：旧构建以其接口重新发布 head；若新构建期间新增了旧代码没有的 Tool 绑定，
  发布会 `binding_unavailable` 拒绝（不会静默降级），需先 revert 对应图修订。
- 校验与备份（停服务后）：`uv run contexture store doctor --root "$OC_GRAPH_STORE"`（链、回执、语义重放），
  `contexture store backup` / `restore`。接入部署自检属 A9（未做）。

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
- B3（发现，待改，managed 模式下的已知缺陷）：Profile `graph_version` 坐标含整图
  revision/definition/generation；`WorkApplication.task_execution` 与创建 Task 都会
  `_revalidate_allocation_versions`（固定值 != 当前值 → `upgrade_required`）。因此任何一次
  发布（哪怕改的是别的 Profile）之后，既有 Task 取执行描述都会被拒。决策 3 要求“已开始的保持
  原代”，正确做法是：执行按固定代进行（generation 作为执行句柄，需保留该代可服务/可重建），
  仅在用户主动升级（C6）时比较 Profile 子树内容摘要。涉及 Work/TaskSession/Automation 与 worker
  执行路径，属产品语义改动，留待下一步实现。
- 已知限制：managed 模式下，后台消费者（调度、自动化）读取 Team 必须进入显式 catalog
  request 作用域，否则 `profile_scope_invalid`（static 模式不受影响）；B4/B5/B6/B7/C5 未开始。
