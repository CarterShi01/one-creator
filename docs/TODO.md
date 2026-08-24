# OC 开放事项台账(TODO)

> 项目级"挂着的事"单一清单 —— 已定但没做完 / 等某条件 / 等创始人拍板的开放项。
> 规矩:一项一行块,写清 **状态 · 归属 · 堵点 · 下一步 · 引用**;做完就删(不留已完成噪音,历史在 git)。
> 详情各归其位(ADR / runbook / design),这里只放指针 + 当前卡在哪。**不写真 IP/凭证**(见 [[dont-commit-ips-acl-to-git]])。

最近更新:2026-08-16

---

## ★ 推进次序(总纲 —— 先读这条,再读下面任何一项)

创始人定 2026-08-03。**下面每一项「什么时候轮到它」由这三阶段裁决,不由条目自己的紧迫感裁决。**
一项技术上无堵点、且很想做,不等于现在该做 —— 先看它落在哪一阶段。

**阶段 1 · 跑通 + 用起来(← 当前所在)**
把现有流程端到端跑一遍、连续用一段时间,确认基础功能没问题。
只做:让主路能跑通、修挡路的 bug、补**会静默失效**的可观测(静默失效在使用期里等于没在用)。
不做:成本/用量统计、新自动化能力、任何优化。

**阶段 2 · 把自动化流程搭起来**
auto-company、graph engineer、loop engineer 那一类。
⚠️ 后两个**仓内零落点**(全仓 grep `graph.engineer` / `loop.engineer` 无命中)—— 它们目前只是名字。
进本阶段前先各自定义:是什么、边界在哪、与现有 Workflow/WorkItem 什么关系。
auto-company 那批提案已有出处(见「目标层/组合层治理」节的挂起下游)。

**阶段 3 · 拿用量成本去优化自动化流程**
到这一步才建用量探头,用真实成本反过来削自动化流程里贵而不值的环节。

### 这条次序自己的代价与欠账(记下来,别到时候重新推一遍)

- **已知接受的代价:token 是时间序列,不采就没有、补不回来。** 阶段 3 之前不建探头 =
  阶段 1、2 期间的真实成本分布**永久缺失**,阶段 3 起才开始攒,且要再等一段才够判断。
  **这是明知的选择,不是遗漏** —— 将来别把它当"当时漏了"重新捡起来吵。
- **阶段 3 的探头有两个消费者,别只照一个设计**:① 目标层的 S4 注意力份额要的是
  **per-project**(我说 50% 创业,实际烧在哪);② 本阶段自己要的是 **per-step / per-workflow**
  (自动化流程哪一环贵而不值)。两者维度不同,设计时一并考虑,别建完 ① 再返工。
- **阶段 2 与「注意力配额错配」那条直接相撞,未裁决**:那条把 auto-company 提案批挂起,
  理由是「全部作用在 amplifier 域,裁决前推进等于给配额为 0 的域加料」;而本次序的阶段 2
  正是要推进它们。**实质等于选了该条的 A 案**(承认当前就是要建工具),但 `budget` 只有创始人能手改。
  → 待创始人在阶段 2 开工前明确:改 amplifier budget 到真实值,还是知情地在 0 配额域上推进。
- **S4 当前那个份额是估算,且它的自检是死的**:`cards-only` 分支下 `tokens={}`,
  使 `S3-attribution-poor`(专门喊"归属不可信"的告警)恒不触发 —— 即**归属最差的档位里,
  查归属的告警关着**。屏上 `basis_note` 会说明是卡动估算;别把那个百分比当 token 份额读。
  引用:`oc_app/domains/project/ops/portfolio_sensors.py:281-345` · `oc_app/domains/project/ops/portfolio_thresholds.yaml`(0.7/0.3)。

---

## `oc-release`：Agent 接口统一 release orchestrator

- **状态**:⛔ 等前置，不开工 · **归属**:distribution / release engineering ·
  **前置**:[一级公民目录职责收敛与 materialize 退役实施计划](briefs/domain-layout-compile-views-governance-refactor-plan.md)
  完成全部验收，现役 `materialize/` 代码与目录退出，compile/views/governance/Distribution 的生产者路径稳定。
- **优化方向**:提供一个仓库级 `oc-release` 入口，按制品摘要执行
  DomainSurface →（Brain Manifest ∥ Agent Profile Release）→ Distribution 全目标 package/gate → 原子 publish；
  它只编排已有 compiler，不成为第五个 authority，不新增编译层，也不让 `oc sync` 或普通业务 CRUD 隐式构建。
- **为什么现在不做**:materialize 退役正在改变编译器和 target adapter 的 owner/path；现在接总编排会把迁移过渡态
  固化成公共 API，并在目录收敛后立即返工。
- **重新启动条件 / 下一步**:上述实施计划的旧路径零命中、全域 gate、三端真实安装和文档验收全部通过后，重新
  调研 `oc-release` 的 CLI 契约、digest 增量图、CI/manual trigger、staging + atomic publish、Hermes reconcile
  与 CC/Codex `oc sync` 通知策略；届时另立实施计划，不直接照本条施工。
- **引用**:[Agent 接口终态关系与 Release 生命周期](design/agent-interface-release-lifecycle.md) ·
  [Agent 接口编译架构](design/agent-interface-compilation.md)

---

## workflow 退役留下的三笔欠账(ADR 0116 已执行)

- **状态**:🔴 ①已断②未做③过渡态 · **归属**:brain-mcp/execution + team ·
  **决定**:2026-08-14 创始人裁定「cron 可以先断掉」「不用把 10 个转为 skill,迁移留给 TODO」
- **背景**:[ADR 0116](adr/0116-workflow-retired-into-team-skill-sedimentation.md) 已落地 ——
  顶层 `workflows/`、两个 MCP 面(`oc-workflows`/`workflow-ops`)、`workflow-builder` 角色、
  10 个模板里的 9 个全部删除;引擎与 reflux/idea-top3 两条链搬到 `tools/script/`。

**① cron 触发链失效(已接受)**
`work_workflow_start` 仍在,但它能找到的模板只剩 reflux 一份 ——
**7 个 cron 流(notebook-gardener/synthesizer、github-trending、oc-self-evolution、
project-learner-review、team-builder-checkup、weekly-competitor-research)已无模板可跑**。
修的时候**别重建 workflow**:那条链真正扛事的三样与 DAG 编排无关 ——
① as-code 白名单(cron 是无人值守触发源,给不了任意 prompt);② `run_id` 幂等(重试不建两套活儿);
③ WorkItem + root 创建(否则周期性的活儿没有收口锚、没有验收、没有审计)。
**丢掉任一样,cron 就变成不可审计的黑盒。**
预期形态:`work_workflow_start(template,…)` → `work_scheduled_start(role, skill, run_id, inputs)`,
`workflow_adapter.py` 后半段(WorkItem 创建 + Runner kick)直接留用,只把"校验模板"换成"校验 role/skill 在 roster"。

**② 9 条流程知识未迁进 team**
那 9 个模板的 prompt(含 team-builder-checkup 2595 字、oc-self-evolution 1562 字、
oc-content-intel 1371 字、project-learner-review 1359 字)**只在 git 历史里**:
`git show ce972e1b:workflows/` 或 `git log --all -- workflows/`。
**别批量搬** —— 那违反 ADR 0116 自己的立场(系统只有"角色变强"这个动作,没有"新增流程")
与 `learn.md` 的边界("已在代码/历史里的,别记")。正确姿势:真要跑那个活儿时走 `/learn workflow`
按需沉淀。逐条判断与三类动作见 `docs/briefs/workflow-retirement-migration-worklist.md`,
两份写好的草稿在 `docs/briefs/workflow-retirement-drafts/`(含 A1 `notebook-gardening` 的
**过时路径修正**——那条是真 bug,与迁移无关,值得优先做)。

**③ reflux 仍依赖 workflow 引擎(过渡态)**
`reflux_adapter` 硬编码 `WORKFLOW = "oc-reflux-reflect-weekly"`,借道 `tools/script/workflow.py` 建图。
这是 `tools/script/` 里那套引擎唯一的存在理由。它真正需要的只是"建一个 WorkItem,
root 派给 team-builder,带 source_role + digest"。解耦后 `workflow.py` 与那份 yaml 一并删除。
**在此之前:不给它加新模板、不加表达力、不让新调用方依赖它。**

- **引用**:`tools/script/README.md`(退出条件)· `brain-mcp/app/reflux_adapter.py` ·
  `brain-mcp/app/workflow_adapter.py` · `brain-mcp/app/work_api.py`

---

## runlog 写侧导出与备份接线

- **状态**:⏸ 暂不做 · **归属**:context/memory · **决定**:2026-08-08 本轮先不施工,只留 TODO
- **当前事实**:`oc run` 已在每次 Hermes ACP run 完成时把 JSONL 写入本机
  `~/.oc/runlogs/<project>/<date>/`，写盘契约由 `selftest_runner.py` 守住；这解决的是**单机 runner
  运行记录**，还没有接入 Context 声明的中心 `runlog://` carrier。
- **剩余缺口**:① 本机 JSONL 如何汇入 Storage 中心 runlog；② 导入后 ref/owner/visibility 如何生成；
  ③ 保留与清理周期；④ `oc run logs --push`、集中备份和异机恢复。上述闭环完成前，
  `context/core/carriers.yaml` 里的 `runlog.status` 继续保持 `planned`，不得声称“自动归档 + 自动 Git”。
- **下一步**:以现有 JSONL 为唯一输入格式设计 central export/import → 接 `runlog://` 解析与权限 →
  实现 push/retention/backup → 空根恢复验收后再翻 carrier 状态。
- **引用**:`runner/oc_runner/runlog.py` · `brain-mcp/tests/selftest_runner.py` ·
  `context/core/carriers.yaml`

## Storage durable Git 异机备份接线

- **状态**:⏸ 暂不做,不阻塞首轮 Storage 切根 · **归属**:infra/storage ·
  **决定**:2026-08-12 创始人裁定先留 TODO
- **堵点/why**:`durable/git` 的 secret 扫描、单向 push、`ls-remote` 复验与 Doctor 回执机制已完成,
  但尚未指定独立远端与定时任务。首轮切根接受这项风险,严格
  `doctor.py --require-backups` 会继续保持红,不得伪造回执或把本地 commit 当异机备份。
- **本轮风险接受**:创始人选择 fresh cutover，旧 Memory/WorkItem/Kanban 业务数据不迁移、可删除，
  因而它们不再是备份门。**Hermes 启动必需的 config/credential/profile/cron 属 Provider 运行资产，
  不在“旧业务数据可丢”范围内**；切根必须保住它们，但首轮仍没有离机灾备。
- **下一步**:以后创建独立私有远端 → 配置单向 push/cron → 取得 verified receipt → 空目录 clone、
  schema/import hash 验收。新根在此之前的损坏/丢盘风险由本次决策显式接受。
- **引用**:`storage/storage-ops/backup_git.py` · `storage/storage-ops/doctor.py` ·
  `docs/briefs/storage-custody-convergence-spec-and-plan.md` §9

## Storage Desk / Provider 异机 snapshot 接线

- **状态**:⏸ 暂不做,不阻塞首轮 fresh cutover · **归属**:infra/storage ·
  **决定**:2026-08-12 创始人采纳建议,首切后再接
- **已有机制**:`backup_snapshot.py` 已提供 manifest、checksum、secret gate 与空根 restore；缺的是
  独立故障域的真实目标和周期任务，不得把 `$OC_STORAGE_ROOT` 内第二个目录冒充备份。
- **建议落点**:优先 S3-compatible object storage，启用服务端加密、版本化、生命周期与不可变/保留策略；
  若先用本机方案，只能是独立挂载卷，且仍不算异机恢复。
- **范围**:Central Desk 全量；Hermes Provider 只做白名单 snapshot，secret/登录凭据走独立加密恢复。
- **下一步**:配置 `OC_STORAGE_SNAPSHOT_ROOT` 或对象存储 adapter → 定时 snapshot → 空根 restore drill →
  给 Doctor 写 verified receipt 并恢复严格 `--require-backups` 门。
- **引用**:`storage/storage-ops/backup_snapshot.py` · `storage/storage-ops/doctor.py` ·
  `docs/design/1-storage/storage.md` §6

## `oc run` runner 的生产启用与在线故障演练

- **状态**:⚠️ 实现与故障矩阵已收口；只欠 Claude 周额度恢复后的单条生产重跑 · **归属**:execution/runner
- **当前事实**:顶层`runner/`已是唯一实现authority；Brain已在lease前执行`active + mode-a +
  execution_policy`门禁和容量截断；Supervisor提供跨项目有界并发、`work_alive/work_renew`、取消与pending背压；
  `oc.db.runner_execution`持久保存handle/cursor/attempt/HITL答复，支持热attach与404冷启动；代码任务默认
  每Card worktree。自动租约按`principal/runner_id/run_id`定序，重启时自有lease在容量截断前优先；
  Gateway已终结但Brain收卡瞬断时只重交持久终态，不重跑Driver。Brain/Cockpit已接Runner node/slot/
  renew error投影，`/do`经Brain best-effort kick。Hermes可用；CC/Codex同时有Gateway-v1与官方非交互
  JSON Driver，未启用/不可达时领卡前fail-closed。核心机`oc-runner-hermes`、`oc-run@claude`、
  `oc-run@codex`已显式启用并上报在线。Codex真实mode-a WorkItem的子卡/root均形成独立execution/session、
  进程重启后同卡续跑、worktree保持clean，最终WorkItem带Artifact Index正式`accepted`；Claude登录态Driver
  已真实精确回显并捕获session。该演练还修复了`work_context`迁移后只返`body`导致Runner收到
  `Context: None`的问题，Brain现编译DESCRIPTION+INHERITED+NOTES，Runner保留滚动升级回退。
  2026-08-12 又完成 Role execution placement：`labels.hand` 仍是原生能力轴，
  `execution.fallback_hands` 只提供显式有序降级；Brain 在 claim 前联算 WorkItem policy、Role placement
  与 `runner_node` freshness/health/capacity/project，鲜活自有 lease 不搬家。三个核心 Node 的在线投影
  已进入 Cockpit snapshot，Hermes Runner 同时消费 `one-creator` 与 `notebook-manager`。2026-08-13
  R0-R3/R10/R11 在线回归已过：含 mode 闸、容量、fencing、cron producer 幂等、Hermes fallback、
  preferred seat 与 owned lease recovery。期间修复 exact-board owner 过滤、Workflow 模板漂移重放、
  HITL 从已退役 comment 写面迁到 NOTES、pending 投影瞬断重跑 Driver，以及 stale execution 启动对账；
  核心机 Runner 已完整重铺，CC/Codex 均使用默认 checkout，CC 以显式 `allowed_tools`（非危险跳过审批）运行。
  R9 真 Codex 终验也已通过：Node 自主 claim、durable execution 与隔离 worktree marker 均有回执；Ubuntu
  AppArmor userns 只为 Codex 原生二进制加窄 profile，且 Runner 在 claim 前执行零模型 sandbox preflight。
  2026-08-13 的 R5A 在生产 TTL=2700 秒下运行 3083 秒、续租 10 次并跨过首次到期点；R4-R8、Hermes
  Gateway 长跑、三 Node 同时 active、精确 Codex Worker 故障、Runner 重启恢复与 R12 逐 Card 只读策略
  均形成可重复回执。`oc-reflux-reflect` 已迁为 active no-agent Workflow producer。逐 Card policy 已由
  Brain 编译并固化进 execution receipt；Claude/Codex/Hermes 分别收窄为原生工具参数、sandbox 或
  Gateway toolsets，不支持的维度明确记录 degradation。用户已明确排除额外容器级高风险隔离，不能再
  把它列成缺口。
- **唯一待复跑项**:`runner-full-20260813-fixed` 为 17 pass / 1 fail / 0 skip。失败项 F3_CONCURRENCY
  已证明三个正式 Node 同时 `active=1`、三个独立 worktree、Codex 精确故障被诚实隔离、Hermes marker
  与最终三 Node idle 全成立；Claude 官方订阅在执行时返回周额度 429（重置 2026-08-16 07:00
  Asia/Shanghai），因此该 lane 诚实 `blocked` 且没有 marker。额度恢复后只需在 clean checkout 重跑
  `bash e2e/runner/f3-concurrency.sh`，不需要新增实现或搬运凭证。
- **引用**:[ADR 0094](adr/0094-runner-acp-first-kanban-glue.md) ·
  [`automation-runner.md`](design/automation-runner.md) · `runner/oc_runner/` ·
  `brain-mcp/domains/work/runner_{policy,execution,node}.py`

## Claude Code 物化态与 CC05 盲测重新对齐

- **状态**:📌 旧故障已消失，剩余验证面收尾 · **归属**:core/e2e
- **当前事实**:本机 `~/.claude` 已有 OC commands、agents 与 hooks；`/work` 等命令存在，
  CC05 当前文件名探测也能命中。旧台账所写“四个目录全空 / Unknown command”不再成立。
- **剩余缺口**:最新 dry E2E 报告仍曾把 CC05 记成 skip，说明测试运行时的 HOME/profile
  与真实物化根可能不是同一个，或报告生成于物化之前；不能再把该 skip 解释成“声明在、现实没有”。
- **下一步**:在核心机以 E2E 实际 actor HOME 重跑 CC05 → 报告应 pass；若仍 skip，输出其解析到的
  `OC_CC_HOME`/HOME 与 hook 根（只报路径，不读凭证），修测试环境定位。
- **引用**:`e2e/cases/cc-collab.sh::tc_CC05` · `distribution/tests/selftest_native_install.py` ·
  `distribution/apply/package_applier.py` · `team/core/catalog.yaml`

## board-view 已修复，但完整守卫仍未进 CI

- **状态**:实现已绿，CI 覆盖待补 · **归属**:dev
- **当前事实**:`cockpit/web/e2e/board-view.spec.ts` 当前 19 条全绿；「卡可点开」与
  「后退再前进不复活旧抽屉」已不再落登录页。最新完整 Playwright 验收也已通过。
- **剩余缺口**:`cockpit-validate.yml` 只跑 contracts、`ui-actions` 与非创始人配置，
  没有把 `board-view.spec.ts` 纳入常驻 CI；守卫修好但回归仍可能无人看见。
- **下一步**:把 `board-view.spec.ts` 加进 Cockpit CI 的稳定离线组，或直接跑完整默认套件；
  保持失败即红，不降成 optional。
- **引用**:`cockpit/web/e2e/board-view.spec.ts` · `.github/workflows/cockpit-validate.yml`

## `profile_ask` 的 ADR 0111 Hand 迁移未收干净

- **状态**:🔴 自检真实红（18/19）· **归属**:team/brain-mcp
- **堵点/why**:ADR 0111 已把 `profile_ask` 作为 N=1、同步、不建卡的咨询原语开放到 Hand，
  `persona.py` 与主 persona selftest 也按此承重；但 `profile_ask.py` 仍有四组旧事实：
  ① 模块/工具文档称“座舱专属”；② prompt 把所有输入标成“座舱转发的公网来源”；
  ③ audit 硬编码 `principal=cockpit-bot`；④ 本模块 selftest 仍断言“不在手面”并失败。
  这会把本地 Hand 请求误标成公网输入，并让审计归属失真，不只是文案陈旧。
- **下一步**:让注册函数使用认证 `ctx` 派生 principal/source → prompt 按真实来源标记 →
  去掉 cockpit-only 错误/文案 → 翻转最后一条 selftest，并补 Hand 与 Cockpit 两类来源负例。
- **引用**:[ADR 0111](adr/0111-deliberation-synchronous-and-folded-into-ask.md) ·
  `brain-mcp/kernel/boundary/persona.py::CONSULT` · `brain-mcp/domains/team/profile_ask.py`

## 投影的板/图上限仍是静默截断

> 上一版这条标题是「Hermes 缺一个『看板回收』原语」,原文讲的是"板只增不减,Hermes
> 没有删除/归档看板的原语"——那是 Hermes 还是看板 authority 时的问题。ADR 0112 把
> Hermes kanban 整体退役后这个问题不存在了:板现在是 Backlog 里 `<project>/<unit>`
> 单元,关单会真的 `memory_space.archive_unit()` 把目录挪进 `_archive/`,不是"退出热路径
> 但仍无界增长"。旧内容删掉,只留下面这条与它无关、仍然成立的。

- `brain-mcp/app/adapters/kanban.py` 的 `boards_detail(max_boards=200)` 与 `graphs(max_graphs=200)`
  超限时不吭声。`probe()` 的 meta 只有 ok/error 两档,没有"部分"这一档,补它要动快照契约
  与前端。200 是"够用到该修它的时候",不是"够用"。
  状态:📌 已记 · 归属:dev · 下一步:给 `probe()` 加 partial 档,或在 sources 里补 `truncated`。

---

## Semantic Catalog 权限模型（待重新调研）

- **当前事实**:构建期已经只有一份 `core.v1.json` artifact，不存在 Founder/Partner 两份生成目录；
  但 Card schema 仍同时保留 `audiences` 与 `exposure(public/scoped/private)`，Panel 的
  `loadSemanticCatalog(audience)` 还会构造 founder/partner 两份**内存投影**并裁掉关系。
  Panel 本地 Function Calling 已退役后，这套 Catalog 当前主要由 health/eval/smoke 消费。
- **为什么仍需裁决**:ADR 0091 已规定“认证通过后能力无差别，声明期不分区；运行期数据按 owner/visibility
  隔离”。Semantic Card 是消毒后的静态声明 metadata，不是 Memory/runlog/Artifact 正文；继续按
  founder/partner 分 Catalog 可能是被 ADR 0091 取代的第二套边界，也可能仍有少量真正私密的系统实现细节。
  不能凭直觉删安全字段，也不能继续按已经不存在的“双 artifact”理由保留。
- **状态**:📌 待调研 · **归属**:创始人 + architect
- **下一步**:盘点 `private` 卡是否真含不可披露 metadata → 明确 Semantic 是否属于“声明期共享” →
  对比“单一 authenticated Catalog”和“运行时 audience 投影”的泄漏面与复杂度 → 用负例验证后写 ADR，
  决定删除、改名或保留 `audiences/exposure`；同时清理已退役 Partner 能力分级的术语。
- **引用**:[ADR 0091](adr/0091-authentication-as-the-only-authorization-boundary.md) ·
  [ADR 0078](adr/0078-cockpit-local-semantic-catalog-runtime-context-and-action-registry.md) ·
  `cockpit/panel/src/semantic/catalog.ts` · [`docs/design/5-surfaces/cockpit.md`](design/semantic-handbook.md)

---

## 目标层 / 组合层治理(ADR 0073-0075)

- **注意力配额与实际投入的错配待裁决(声明 amplifier 0% · 实际近 100%)**:`areas.yaml` 声明
  venture 50 / growth 30 / learning 20 / **amplifier 0**,而 `focus.yaml` 的 `main_thread`
  (「OC Cockpit Phase 1 落地」)与全部 3 条 `week_top` 都在 amplifier;venture 侧最重的目标
  `first-3-users`(horizon 2026-Q4,`why` 写明"外部用户是唯一能证伪这个命题的东西")没有任何
  已确认在产的自动线。唯一通向 venture 的 idea-top3→WorkItem，最后一次现场证据停在
  2026-06-15，当前远端是否恢复待复核(见本文件「idea-factory 数据通路」节)。仓内 workflow
  声明同向:7 条里 4 条指向 amplifier,0 条指向 `first-3-users`。
  ⚠️ **这次偏移在 `areas.yaml` 第 20-21 行被提前预言过**("amplifier 消耗最大而配额为 0,错配度
  会顶格 —— 这恰恰是 ADR 0073 建这一层要捞的那句话")。机器验收已经证明 S3 真板读数可用；
  但 S4 仍只有 cards-only 估算、没有 per-project token 源，阈值也未经过 4–6 周真实噪声校准。
  2026-08-02 的这次业务裁决仍由创始人手工完成，不能把机器通路绿等同于判断已经自动发生。
  **只有两条诚实解法**:(A) 承认当前就是要建工具 —— 手改 amplifier budget 到真实值,并同步处理
  `first-3-users` 的 horizon(改期 / 标 `dropped` / 承认不达成);(B) 维持 budget,把注意力真挪过去
  —— 先判 idea-factory 断线是修还是杀,再把自动化对准 venture 而非 OC 自身。
  **最糟是第三种:budget 写 0、注意力 100%、两边都不动** —— 那目标层退化成装饰,比 `areas.yaml`
  注释担心的"编一个数字"更糟(留一个永不被执行的数字,比编一个还糟)。
  状态:⏸ **创始人裁定 2026-08-02 本轮不做**(OC 本身尚需一段使用调试期,现在改配额等于按未成熟
  状态定基线)· 归属:创始人(`budget`/`status` 任何工具不可写,只能手改 —— Goodhart)·
  堵点:OC 未进入稳定使用期 ·
  下一步:待 OC 进入稳定使用期后在 A/B 间裁决。硬触发点 = `first-3-users` 的 horizon 2026-Q4
  到期强制复盘 —— ⚠️ **该纪律目前无执行者**,本条即是它的人工替身,别指望系统自己提醒 ·
  **一并挂起的下游**:2026-08-02 对照 `github.com/MaxMiksa/Auto-Company` 得出的一批提案
  (给 workflow 接回边使其读自己上一轮产出、把人在环从"闸"改成"舵"、接力棒事务性校验回滚、
  用产物合法性而非退出码判进展)。选 A 则整批有效;选 B 则须先重新对准 venture 再谈。
  ⚠️ 那批提案全部作用在 amplifier 域,**在本条裁决前推进等于给配额为 0 的域加料** ·
  🔺 **2026-08-03 更新 —— 本条被顶部「推进次序」逼到台前**:该次序的**阶段 2 就是要推进这批提案**
  (auto-company / graph engineer / loop engineer),即实质上走了 A 案的路,却没走 A 案的手续
  (手改 amplifier budget + 处理 `first-3-users` 的 horizon)。两份文字现在互相矛盾,必须有一份让步。
  **要么** 在阶段 2 开工前把 budget 改到真实值(= 正式选 A,本条随即关闭);
  **要么** 明确记一句"知情地在 0 配额域上推进,budget 暂不动",让它是一次**有署名的选择**
  而不是漂移。⚠️ 最坏仍是原来那个第三种:两份文字都留着、都不动 ·
  引用:`goal/core/areas.yaml` §20-21 · `goal/core/goals.yaml`(first-3-users)· `goal/core/focus.yaml` ·
  [ADR 0073](adr/0073-goal-layer-fifth-channel-attention-budget-truth-source.md) ·
  [ADR 0076](adr/0076-area-goal-two-horizons-content-domains-gap-cards.md)。

- **project-learner 的“判断质量”只剩人工 T2 验收**:B1(goal 声明层)· B2(project-ops 机械脊柱)·
  B3(角色 + SOUL + cron 哨兵)均已落地；核心机已运行完整机器验收，结果 **39 过 · 0 败 · 13 跳过**，
  T1-C 也已用 20 块真板验证，其中 11 块有 `last_move_at`。故“不曾跑过 profile/真数据”的说法已失效。
  仍未证明的是它**说得对**：该合并的是否合并、该沉默时是否沉默、六条判断质量特征是否成立。
  状态:待人工验收 · 归属:创始人 · 下一步:按 brief §9.9 只执行 T2 六条人工判断与浏览器观察，
  不重跑已绿的 T0/T1 当作进展 ·
  引用:[`docs/handoff/2026-07-27-goal-layer-acceptance/004-core-report.md`](handoff/2026-07-27-goal-layer-acceptance/004-core-report.md) ·
  [`docs/briefs/project-learner-spec-and-plan.md` §9.9](briefs/project-learner-spec-and-plan.md)
- **阻塞根源:全仓没有 per-project token 成本源**。B5 实施时核实:`team/governance/usage/sweep.py` 的两个探头
  (`hermes_usage_scrape` = skill 激活计数 · `gateway_scrape` = 网关 prometheus)与 `otel_ingest`
  (只折叠 skill 事件)**都不是 token、也都没有 project 维度**。
  所以 S4 的注意力份额现在只能跑 `cards-only` 基准(按卡动估算,已在输出里显式标明精度低),
  而不是设计的 `cost+cards`。
  状态:**⏸ 归入阶段 3(见顶部「推进次序」)** —— 技术上无堵点,但按次序不在阶段 1/2 做 ·
  归属:architect ·
  下一步(到阶段 3 再动;以下选层结论 2026-08-03 已取证,别重新调研):
  - **选手侧 OTLP**。网关排除(`external/gateway/agentgateway/config.yaml` 全是 MCP backend,零 LLM 流量,
    最细标签是 role 不是 project);router `cli-proxy-api` 只能覆盖大脑 `think`,**看不见 CC 手**
    —— 手是 `claude -p` 带 OAuth 直连 Anthropic(`team/core/hands.yaml:129-133` 那道 COST GATE 即为此存在),
    而手才是大头。
  - **消费端已建好在空转**:`oc_app/domains/project/ops/portfolio_sensors.py` 的 `cost+cards` 分支完整存在,
    归属函数 `brain-mcp/domains/project/project_scope.py::slug_from_path()` 也成熟。
    喂进 `cost.by_project`,**`sensors.py` 一行不用改**就活。
  - **动工前先 spike 两个未知量**:装着的 CC 版本 metrics 里有没有 token 字段;
    `OTEL_RESOURCE_ATTRIBUTES` 会不会挂到 metrics 上。当前 `otel_ingest.py:101` 只收 `/v1/logs`,
    且全仓**没有任何地方设过 `OTEL_METRICS_EXPORTER`** —— metrics 管道两头都没接。
  - 之后约六处窄改动:`hands.yaml` 加 metrics 导出 + 注入 project 属性 → `otel_ingest` 加 `/v1/metrics` 分支
    与 token fold → `team/usage.py::record()` 加 project/token 字段 →
    投影发 `cost.by_project`/`cost.unattributed` → `brain-mcp/kernel/boundary/egress.py` 白名单放行
    (construct 式,不列会静默丢)。
  ⚠️ 设计时一并考虑阶段 3 的另一个消费者(per-step / per-workflow),别建完 per-project 再返工 ·
  引用:[`docs/briefs/project-instance-attribution-spec-and-plan.md` §1.3](briefs/project-instance-attribution-spec-and-plan.md)。
- **阈值未经真实数据校准**:`oc_app/domains/project/ops/portfolio_thresholds.yaml` 的 7 个阈值是**拍的**
  (idle 30/90 · mismatch 15/30 · blocked 14 · 归属 20%)。第一版必然要么太吵要么太哑。
  状态:待观察 · 归属:创始人 · 堵点:B5 已落地,现在缺的是**时间** —— 核心机连续跑 4-6 周 ·
  下一步:按实际噪声率调一次(**改 yaml 不改代码**)。
  ⚠️ 判据要先定,否则"感觉太吵"会变成随手改阈值:
  **高频误报**(标了 high 但你看完什么都不做)→ 调松;**漏报**(你自己发现的问题它没标)→ 调紧 ·
  引用:ADR 0074 §五代价 3。

---

## 三套 domain 名称空间不对齐(Memory/Desk/Notebook/Execution 声明面悬空)

- **状态**:⏸ 等 Context 重构收口后由创始人重看 · **归属**:architect + 创始人 ·
  **决定**:2026-08-14 只记录,本轮(storage 专场)不动
- **当前事实**:仓内并存三套互不对齐的域名称空间 ——
  ① `storage/core/layout.yaml` 的 `authority` 13 个(oc·resources·recovery·project·memory·team·
  storage·provider-hermes·project-intent·principal·execution·derived·cache);
  ② 顶层一级公民 `*/domain.yaml` 8 个(architecture·context·goal·infra·project-intent·project·
  team·workitem);③ `brain-mcp/domains/` 14 个子域目录(agent·execution·goal·identity·infra·
  memory·notebook·project·project_intent·record·schedule·team·usage·work)。
  ①∩② 只有 project·project-intent·team;②③ 之间连命名都不一致(`workitem` vs `work`),
  且 ③ 有 9 个子域在顶层没有对应一级目录。
- **堵点/why**:Storage 已认账 `memory`、`execution`、`principal`(Desk) 三个 authority,它们却没有
  domain manifest。今天靠 `context/manager.py:222` 的 `extra_mutations` 把 10 条 Memory/Desk mutation
  挂在 Context 上 —— `context/manager.py:29-34` 的 docstring 写明这是**有意的诚实妥协**(正文没有
  declaration Citizen 也不该有,宁可 manifest 多说不少说);Notebook 则从来没有声明面。
  **Context 重构 P14 要删掉 ContextManager**,而它的完成门只检查六个符号全仓搜索为零,没有一条要求
  Memory/Desk 的声明已落到新载体 —— 届时这 10 条 mutation 的 approval/writes/validate_after/audit
  会一起消失,Capability Catalog 净少 10 条,是治理面倒退(Notebook 方向相反:它本来就没声明,
  不会更差,所以「不因 Notebook 拖延主链」那条只对 Notebook 成立)。
- **下一步**(等 Context 重构收口再动):① 给 P14 前置补一条门 —— Memory/Desk 声明先落到新载体,
  才允许删 ContextManager;② 裁「无 declaration Citizen 的 body authority」用什么 manifest 载体
  (各自最小 Manager,还是 `domain` 提供一类 body-authority manifest);③ 立
  `layout.authority ⊆ 已声明 domain ∪ 显式豁免表` 的 `--check` 闸,让缺口自动亮红而不靠人记得;
  ④ 一并裁 `brain-mcp/domains/` 是否要与顶层一级公民目录对齐。
- **引用**:`storage/core/layout.yaml` · `context/manager.py:222` ·
  `docs/briefs/context-protocol-object-db-spec-and-plan.md` P14 ·
  `docs/design/3-control/context.md` §12

## Memory 人侧正文读面与 Provider profile 记忆清理

- **人侧正文读面尚未建**:Memory 已不是“整体未建”。当前已经有 Storage 中心路径、
  `memory.global/project.memory/work.unit`、owner × project.members 可见性、Basic Memory 派生索引、
  `recall_memory/context_read` 读面和 `memory_doc_write/learn_deposit` 写面；Cockpit Snapshot 也会投影索引/ref。
  真正缺的是**给人看的正文面**：现有 UI 只能展示 ref，不能在授权后按需浏览/搜索正文。
  状态:待设计 · 归属:创始人 + architect · 下一步:在“独立 Memory 页”与“Project/WorkItem 横切抽屉”间
  选最小形态 → 正文仍经 Brain 权限读、按需取、不进快照 → 补跨 principal 同貌负例与浏览器 E2E ·
  引用:[`docs/design/2-citizens/memory.md`](design/memory-plane.md) §0/§6 ·
  `brain-mcp/domains/memory/memory_center.py` · `cockpit/panel/src/project.ts`

- **Provider profile 记忆缺少按来源清理机制**:Hermes CLI 调 profile 默认会写该 profile 的原生记忆；
  `profile_ask` 又已从“仅座舱”扩到所有 Hand。当前 `records_sweep.py` 只做 records 文档纪律与 substrate
  漂移检查，**不会也不应顺手修改 Provider 私有记忆**，旧 TODO 指向它是错层。
  状态:待设计 · 归属:architect/security · 堵点:先完成上面的 `profile_ask` principal/source 迁移，
  否则连来源都记不准 · 下一步:在 Provider adapter 边界盘点可用的 session/memory provenance 与删除原语 →
  定保留期和 dry-run 报告 → 人确认后再做最小清理；不能靠正文 LLM 猜来源。
  引用:[ADR 0075](adr/0075-cockpit-bot-synchronous-profile-ask-capability-gate.md) §6.2 ·
  [ADR 0111](adr/0111-deliberation-synchronous-and-folded-into-ask.md) ·
  `brain-mcp/offline/housekeeping/records_sweep.py` · `brain-mcp/domains/team/profile_ask.py`

---

## records 工作面收尾(ADR 0061)

- **CI 引用完整性检查常驻化**:G4 两次抓到"CI 引用了 install 没拷的文件"(0057 两件 + ops-doc.schema),
  该把"workflow 引用的每个脚本/schema 必须存在"做成 selftest/CI 常驻检查而非一次性回归。
  状态:**部分已做**(ADR 0086)—— `api.validation_errors()` 规则 8 已常驻:注册表声明的每个
  `schema`/`template` 必须出现在 `install-context.sh` 的 cp 清单里(红绿例在
  `validate_carriers.py --selftest`);另加了**自装件不漂门**(`context-validate.yml`)。
  ⚠️ **剩余缺口**:CI workflow 自己引用的脚本(如 `adr-validate.yml` 里的 `gen-*-index.py`)
  仍无存在性检查 —— 规则 8 守的是注册表→install 那条边,不是 workflow→脚本那条。
  归属:architect · 下一步:给 `adr-validate.yml` 模板里引用的每个脚本加一条存在性断言 ·
  引用:`context/api.py::validation_errors` 规则 8 · 狗粮 G4 完成记录(git 历史 docs/work/0061-records-work-plane/)。
- **docs/product/ 根出生**:spec 的 prd_ref 现为 warn 引导;首条 PRD(write-prd)立起后 validator 转硬门。
  状态:待做 · 归属:pm(创始人)· 引用:ADR 0061 后果/idp-standards-layer §3.1。
- **真孤儿检测(卡已关 work 文档还活)**:需联看板状态,gen-work-index/sweep 均只做本地可判定部分。
  状态:待设计 · 归属:architect · 引用:ADR 0061 ⑨/records_sweep.py docstring。
- **substrate 推导的"真相侧"问题**:registry 的 local_workdir 是容器句柄(/workspace/*、/one-creator),
  host 与容器视角都推导不出真相(live 实测:容器把 t2 的 one-creator 看成 t0)。现状:server 只信声明、
  host drift 检查对不可达路径跳过、本轮四项目人工取证写死。终态:推导跑在路径真实的一侧(容器内 ensure
  钩子或双句柄声明 host_workdir/container_workdir)。状态:待设计 · 归属:architect · 引用:reachability.py docstring。
- **存量项目补装 records 承载**:本机 creator-mesh/oc-e2e-demo/agentic-infra 未接入;容器侧项目逐个 install-context(幂等)。
  状态:待创始人拍板批量补装 · 引用:狗粮 G4 完成记录。

## idea-factory 数据通路

### idea-top3-to-cto 每日 cron(注册与否)
- **状态**:⏸ 等创始人拍板(A 先不注册 / B 照常注册 / C 先修北京)
- **归属**:创始人决策
- **当前可证事实**:W4 已按 payload date 生成稳定 run-id，同一份 payload 重试只复用同一 WorkItem，
  不会重复建卡。仓库**不能证明**北京当前榜是否仍停在 2026-06-15；那只是最后一次现场证据。
- **下一步**:先在北京侧只读核对最新 payload 日期 → 若仍陈旧，在 A/C 间定；若已恢复，
  再决定 B 并注册 `idea-top3-cron.sh`。不要在未核当前数据前继续按“必然陈旧”推理。
- **引用**:`workflows/scripts/idea_top3_to_workitem.py` · `workflows/scripts/idea-top3-cron.sh`

### 北京侧 top-3 生成 cron 恢复
- **状态**:☐ 历史故障待现场复核
- **归属**:创始人 / 北京暴露机(CC 够不到)
- **堵点/why**:最后一次现场证据显示当天榜生成 cron 未运行；远端运行态不在 Git 中，当前是否仍坏未知。
- **下一步**:登北京暴露机核 job 定义、最近成功时间与最新 payload → 若仍坏再拉起并观察下一轮；
  若已恢复，本项删除并回到上条注册决策。
- **引用**:`docs/briefs/dify-integration-draft-design.md` §4a

---

## L3 / 安全分区

### L3 proxy 主机防火墙 egress-only(可选加固)
- **状态**:☐ 未做(非阻塞,纵深加固)
- **归属**:创始人(需 root/网络权限:动网络栈)
- **堵点/why**:主隔离声明由 tailnet ACL 提供(`L3→大脑` default-deny)；“L3 ufw inactive”是历史现场事实，
  当前需先复核。加主机层 egress-only(只准出向北京、deny 核心内部)是纵深加固，但错规则会锁死 SSH。
  真 IP/端口走 gitignored baseline.local。
- **下一步**:先只读核 `ufw status`/nftables 与回滚通道 → 若仍未加固，按 runbook §3c 配白名单 + 负向验证。
- **引用**:`docs/l3-dmz-proxy-deployment-runbook.md` §3c · `docs/core-zone-firewall-baseline.local.md`(gitignored)

### 私域 Dify 去留
- **状态**:⏸ 等创始人拍板
- **归属**:创始人决策
- **堵点/why**:它当初为"安全中转"引入,但该角色已归瘦 Python 消毒代理(小 TCB 更安全)。私域 Dify 只剩"叶子 LLM 工作流→MCP tool"这一甜区价值(可视化调 prompt / RAG / 分支)。有此类叶子流需求→留并正名为"核心区叶子工具工作室";无→下线(canary 已证接线,flows 在 git,重起成本低)。
- **下一步**:定"近期有没有一条要用可视化/RAG 的单工具流";据此留/下线。
- **引用**:memory「DMZ消毒proxy的安全边界」· `docs/briefs/dify-integration-draft-design.md` §4

### notebook / studio 暴露形态按穿透分级复核(ADR 0082)
- **状态**:☐ 未做(判据已立,现存暴露未逐条对齐)
- **归属**:创始人 + architect
- **堵点/why**:ADR 0082 按「写入内容可控性」判档。notebook 的笔记正文**无中介**地被大脑/手直接读取(= 向 agent 注入指令),且 Space Lua = 代码执行 → 当前落**私域不可控面**;studio 是大脑完全控制台,同档。`docs/remote-access.md` 现行程序给的是「应用密码 + IP 白名单/mTLS」的**补偿控制**。需核实 `notebook.enjoyapier.cloud` 当前是否仍启用,再决定:退回 tailnet-only、还是补齐前置(关 Lua / 只读暴露 + `approvals.mode: manual`)后降到可控面。
- **下一步**:①在核心机核 `nginx -T` 实际启用的 site 清单 ②按判据逐面记档 ③不满足即下线站点(保留 conf 可回滚)。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) · [`docs/design/6-infra/infra.md`](design/system-topology.md) §7 · [`docs/remote-access.md`](remote-access.md)

### Hermes cron 的 job payload 锁成模板闭集(ADR 0082 前置)
- **状态**:🟡 业务自动化链已收口；通用 cron CRUD 自由 prompt 仍待封闭
- **归属**:architect
- **当前事实**:2026-08-12 已盘点并迁移运行态。业务 Agent cron 不再携带自由 prompt 或在 Profile 内直跑；
  六条根级 no-agent wrapper（含 reflux）只提交仓库固定 Workflow 名、稳定周期 run id 与已声明 inputs，Brain
  `work_workflow_start` 只接受校验通过的 `mode-a` 模板，并在 Storage authority 内落 WorkItem/DAG。
  当前根级 9 job = 8 active（6 Workflow producer + learning report + idea top-3 Lark）和 1 paused
  （idea factory）；失效 backup/watcher 已删除，Notebook 两条 Profile cron 已删除。
- **剩余堵点**:Hermes 通用 `cron_create/update` 与原生 job schema 仍允许自由 `prompt`；虽然当前业务集合
  已安全收口，能力面本身还不是模板 enum，因此 ADR 0082 的一般性前置尚未完全满足。
- **下一步**:把 Brain cron 写面改成具名模板/脚本闭集或只允许已安装 no-agent script，拒绝自由 prompt；
  在此之前不把通用 cron 写面开放到公网 Bot。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) §4

### 私域不可控面(chat / founder-ambient / 记忆写入)—— 本轮只标记不做
- **状态**:📌 已记·创始人裁定本轮不做
- **归属**:创始人
- **堵点/why**:这些面的写入是**自由文本、即时、无中介**地成为 agent 的指令与身份。一次成功的 prompt injection 会污染此后**所有**任务的行为,且事后极难发现与回滚。**不接受「先开着以后再收窄」**。
- **下一步**:不做。将来要做的前置 = 把写入从「自由文本直连上下文」改造成「经中介的可审写入」(提案 → 人确认 → 落盘的两段式,或对外来内容做出处标注与信任分层)。
- **引用**:[ADR 0082](adr/0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) §8

---

## 议事面（ADR 0032 + ADR 0111，同步 `/ask`；产物形态待重设计）

### 议事产物从「纪要」改成「待裁决分歧清单」(核心,等创始人定 schema)
- **状态**:☐ 已调研·待拍板
- **归属**:创始人(定 schema)→ architect/dev
- **堵点/why**:现产物是三节自由文本 markdown(`## 共识 / ## 分歧 / ## 建议`),而且**那三节只活在 prompt 里**——无解析、无校验、无结构。这违反 OC 第一性:docs/design/README.md 要求给人的分辨率是"exception-first、一眼可决",但一份纪要**把提炼工作留给了带宽最贵的接收者**(创始人还得读完全文再自己想"我要拍什么板")。
  改成结构化分歧清单后,动作从"读一篇文章"变成"在 N 个二选一上打勾";每条含:争点 / A 方主张+理由 / B 方主张+理由 / 影响面 / 选错的代价。
  ADR 0111 后议事已同步返回、**不建卡、不 reflux、不自动留痕**；断链的准确形状变成：人看到 memo 后，
  仍要手工把选中的分歧翻成 `/do`/`team_commit` 输入。结构化结果可以缩短这一步，但不能破 `/ask` 零存储不变量。
- **下一步**:定 JSON schema → 改 `_CHAIR_SYNTH` prompt + 解析校验 → `team_discuss` 同时返回 typed decisions
  与人读 memo → `/ask` 只展示/复制，不自行落卡；真执行由人的后续明确动作触发。
- **引用**:[ADR 0032](adr/0032-deliberation-plane-thin-council-primitive-not-autogen.md) ·
  [ADR 0111](adr/0111-deliberation-synchronous-and-folded-into-ask.md) ·
  `brain-mcp/offline/dispatch/oc-discuss.py`

### 议事机制的四处次要问题(与上条一并重设计,别单独动)
- **状态**:☐ 已记·待上条定调后一起改
- **堵点/why**:
  1. **终止目标仍不对题**:chair 只在 `CONSENSUS`/`DEADLOCK` 两档早停；真需要开会的议题，
     “达成共识”可能只是收敛太快，“僵局”也不等于分歧已被提炼。chair 更该判“分歧是否已清晰到可拍板”。
  2. **transcript 全量重喂**:`_PANELIST` 每轮塞 `_render(transcript)` 全文,轮数一多后发言者读到的是流水账而非"当前争点"——正是使命里说的"给太多会捞不到核心意图"。应由 chair 每轮维护**当前争点摘要**喂下一位(= 在议事内部做上下文编译,与第一性同构)。
  3. **成本结构不划算**:`rounds=4` + `check_each_round` = 1 开场 + 4 发言 + 4 判终止 + 1 纪要 = **10 次 profile 调用,40% 是纯管理开销**,且判终止和发言一样贵。可合并进发言轮或隔轮判。
  4. **`mode` 是死参数**:`_select_speaker(mode, panel, rnd)` 完全不看 `mode`,两个 CLI choice
     返回同一个东西。要么删到只剩一个,要么补 ADR 说的 `mode=auto`(chair 看 transcript 选下一个)。
- **引用**:`brain-mcp/offline/dispatch/oc-discuss.py`(`_select_speaker` / `_PANELIST` / `_CHAIR_CHECK`)

### 议事记忆污染(ADR 0032 a 案的定时炸弹)
- **状态**:☐ 已记·不急(低频时确实无害,变高频即需处理)
- **堵点/why**:`skip_memory=False` 让每个 panelist 把辩论写进自己的长期记忆。ADR 0032 的理由是"低频开会无害"——但议事只要好用就会变高频,那时 architect 的记忆里会塞满"我在某场会上说过什么",正是 team/core/skills/oc-memory-tiering.md 点名的反模式③(项目细节污染全局记忆)。且该 a 案是被 CLI 限制**逼出来的**("CLI 无 skip-memory flag"),不是主动选择。
- **下一步**:给议事配专门的 ephemeral profile,或等上游给 skip-memory flag。
- **引用**:[ADR 0032](adr/0032-deliberation-plane-thin-council-primitive-not-autogen.md) Consequences §记忆模型

---

## team 注册表清理

### `deploy-beijing-exposed` 是否入 active registry
- **状态**:☐ skill 本体已在仓，待 owner/scope 与硬门裁决
- **归属**:team-builder / security / devops / 创始人
- **当前事实**:`claude-code-sanitize` 已注册、绑定 security、进入 `.gen`，且
  `validate_roster.py --regen` 当前通过；旧台账所写 `.gen` root-owned/旧 security 生成物已失效。
- **堵点/why**:`deploy-beijing-exposed` 是部署类手艺，触碰硬门⑦；需决定是否绑定 `devops`、
  是否限定 `project:idea-factory`，以及北京 EXPOSED 区运行栈变更是否每次都要人工 YES。
- **下一步**:定 owner/scope/approval → 若批准，在 `team/core/catalog.yaml` 注册并在 roster 绑定 →
  跑 `validate_roster.py --regen` → 经硬门确认后物化；若不批准，删除孤立 skill 本体，不长期悬空。
- **引用**:`team/core/skills/deploy-beijing-exposed.md` · `team/core/catalog.yaml` · `team/core/roster.yaml`


### canary 接线验证件下线(throwaway,验完删)
- **状态**:☐ 未做(接线已验完,可清)
- **归属**:CC(创始人确认后)
- **堵点/why**:`mcp-canary` 角色 + `dify-canary` 资源 + agentgateway `/mcp-canary` 路由 = 当初验"网关→L3 私域 Dify"接线的一次性件,已验通。留着是注册表噪音。**但**若"私域 Dify 去留"定为保留,dify-canary/mcp-canary 可能转正,故先等那条决策。
- **下一步**:待"私域 Dify 去留"定案 → 删 canary 三件(roster 角色 / catalog 资源 / config.yaml 路由)+ 重生成 .gen。
- **引用**:`team/core/roster.yaml`(mcp-canary)· `team/core/catalog.yaml`(dify-canary)· `external/gateway/agentgateway/config.yaml`(/mcp-canary)

---

## 从 research 归档收割的待办(ADR 0057 P3.4)

### （条件性）notebook-fold 无人值守自动化的合规执行后端
- **状态**:⏸ 冻结；当前决定是纯按需，不挂自动 cron
- **归属**:创始人 / architect
- **当前事实**:2026-06-18 已从 Hermes 调度器移除 `notebook-fold`，当前唯一受支持路径是人主动运行
  `notebook-fold-now.sh`。所以“先续 OAuth 凭证、再挂 cron”不再是当前硬前置。
- **激活条件**:只有创始人重新决定恢复无人值守 fold 时才启用本项。届时不得靠周期复制
  订阅 OAuth `.credentials.json` 维持自动化；应选择明确允许无人值守的计量 API/ACP 后端，
  再设计 secret 生命周期、预算闸、401/配额告警与停机回退。
- **下一步**:保持按需路径；若激活，先写后端/合规裁决，再接低频 cron 与 `wiki-ingest/save`。
- **引用**:`docs/research/notebook-learning-loop.md` §Phase A/2026-06-18 修订

### (条件性)迁 Mac 本地部署的一次性待办
- **状态**:⏸ 冻结(当前决策=暂不迁,见 `docs/research/deployment-mac-local-migration-assessment.md`)
- **堵点/why**:仅当"24×7 在线"约束改变、决定迁 Mac 时才激活;当前不适用。
- **下一步**:若将来决定迁移,按该评估档 §八 清单执行。

> 注(P3.4 triage):`docs/research/super-team-blueprint.md` 里的 seat-validator/gen-profiles.py 待办**已过时**；
> seat-validator 方案与旧 Team profile generator 均已退役，不收割。

---

## 基础设施外部运行态复核

### 飞书 lark-refresh token 过期(refresh token expired)
- **状态**:☐ 历史故障待现场复核(2026-07-03 曾实测过期；仓库无法证明当前 token 状态)
- **归属**:创始人(需重新授权)
- **堵点/why**:历史执行曾返回 `code=20037 The refresh token has expired`；但授权可能已在仓外更新，
  不能继续把旧结果写成当前事实。该脚本未在仓内声明为自动 cron。
- **下一步**:在核心机只看退出码/错误码运行一次 refresh（不打印 token）→ 若仍为 20037，重新授权并更新
  Storage Provider secret → 再跑一次确认；若已绿，本项直接删除。是否挂定时刷新另行按真实使用需求决定。
- **引用**:`external/tools/lark/lark-refresh.sh` · 根 `.env`(LARK_*)· docs/hand-lark.md
