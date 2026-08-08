---
doc: plan
title: "Domain Resource Protocol 落地计划"
status: in-progress
owner: architect
summary: "把一级资源管理协议从设计落到机器可校验的 domain manifest、validation gate 和 disclosure 输入层。"
design_refs: ["domain-resource-protocol", "disclosure-plane"]
last_reconciled: "2026-08-08"
---

# Domain Resource Protocol 落地计划

目标:每个一级资源只有一份协议事实源。`team` 决定谁能管,`brain-mcp` 决定怎么暴露,
但资源本身的 truth / ref / resource / mutation / ops / manager / command / disclosure
都由各自目录下的 `domain.yaml` 声明。

## 验收标准

1. 六个当前一级声明域都有 `domain.yaml`: `team/project/goal/infra/context/workitem`。
2. `context/core/domain-manifest.schema.json` 描述 manifest 的稳定形状。
3. `context/context-ops/validate_domains.py` 能在无外部服务环境下校验:
   - `domain` 与 `truth.owner` 唯一且一致。
   - `truth.paths`、`public_read_boundary`、`resources.providers`、`api_bindings` 指向存在的文件。
   - 已实现 resource `uriTemplate` 能在 provider 或 context registry 中找到。
   - mutation 都声明 `writes`、`approval`、`implemented_by`、`validate_after`。
   - 已实现 manager profile 存在于 `team/core/roster.yaml`,其 skill 存在于 `capability/core/catalog.yaml`。
   - command 存在于 `team/core/commands/<name>.md`,且 command resource 已登记;
     command frontmatter `argument-hint` 与 `capability/core/catalog.yaml` 注册值一致。
4. `brain-mcp/run-selftests.sh` 的 vendor-free 子集会跑 domain manifest gate。
5. Progressive Disclosure 不再把自己当资源名录事实源;本阶段先用校验门约束输入,下一阶段再做生成。

## 执行步骤

### 当前进展

- P1 已落地:六份 `domain.yaml`、schema、`validate_domains.py`、vendor-free selftest gate。
- P2 已落地: `.gen/domain-capabilities.v1.json` 由 `gen-domain-capabilities.py` 生成,
  `selftest_domain_manifests.py` 会用 `--check` 守 catalog 同步。
- P3 已落地: `brain-mcp/app/disclosure_catalog.py` 作为 disclosure 读层消费 catalog,
  `.gen/disclosure-plane.v1.json` 由 `gen-disclosure-plane.py` 生成,
  disclosure 自测不再直接解析 domain 源文件。
- P4 已落地: manager profile 从各 domain manifest 追到 `team/core/roster.yaml` 和
  `capability/core/catalog.yaml`;`profile_ask` 的同步管理面仍只开放 manifest 显式允许的 manager。
- P5-b 已落地: `mutation_contract.execute/execute_async(...)` 统一读取 manifest contract,
  校验 approval policy 闭集,并为声明写入与 WorkItem 写入记录 mutation audit;审计不记录参数正文。
- P6-a 已落地: domain command 的 manifest/resource/frontmatter 一致性进入 `validate_domains.py`,
  `/team`、`/work`、`/project`、`/ocgoal` 不再只靠人工同步。
- P6-b 已落地: Capability Catalog 的 source digest 纳入 `capability/core/catalog.yaml` 与 domain command 本体,
  L1 disclosure bundle 带 `description`、`argument_hint`、`command_file`。
- P5-c 已落地可机检部分:若 domain command 的 L3 tools 暴露
  `explicit-human-confirmation` mutation,命令本体必须包含明确人类确认标记;当前 wrapper 仍只承载
  manifest 声明的 approval policy 与写入审计,不在 MCP 工具层伪装弹窗审批。
- P5-d 已落地审计承载位:mutation audit 可经 contextvar 记录具体
  `approval_ref`/`approval_choice`/`approval_source`,并在调用后自动 reset。
- P5-e 已落地: `agent_run_approve` 与 `work_respond` 的 ACP 热恢复 approval resolution
  调用点会包进 `mutation_contract.approval_context(...)`。
- P5-f 已落地:声明写工具与 WorkItem 写工具接受可选
  `approval_ref`/`approval_choice`/`approval_source`,后续实际 mutation write 可引用已 resolved
  的 durable approval 记录。
- P5-g 已落地:cockpit 的 intent/project/workitem/team-draft approve 写入口会在调用
  explicit-human-confirmation mutation 时自动填充 `approval_ref`/`approval_choice`/`approval_source`;
  team draft approve 也透传到最终 `team_upsert` writer。
- P5-h 已落地: `/project`、`/ocgoal`、`/do`、`/work new`、`/next` 的命令文档统一说明
  explicit-human-confirmation mutation 在用户点头后必须带本次确认的
  `approval_ref`、`approval_choice="once"`、`approval_source="command:/..."`。
- P5-i 已落地可机检部分: `validate_domains.py` 会拒绝暴露
  explicit-human-confirmation mutation 但没写 `approval_ref`/`approval_choice`/`approval_source`
  约定的 domain command;`/team` 补明 team draft approve 与 squad enable 的边界。
- P5-j 已落地:新增 `approval_prepare` 窄工具,为 command 入口写入 metadata-only approval
  receipt 并返回后续 mutation 要透传的 `approval_ref`/`approval_choice`/`approval_source`;
  手面只拿到这个 helper,不开放通用 `record_append/list`。
- P5-k 已落地:command 文档中的 `confirmation_id` 规则已明确:
  声明草案用排序 JSON 参数的 SHA-256 前 12 位,WorkItem create 复用 `request_id`,
  `/next` 复用 `<wi_id>-r<revision>-<action>`,team draft approve 复用 `draft_id`。
- P5-l 已落地: `approval_prepare` 支持 `confirmation_prefix + draft_payload` 模式,
  工具端统一做草案归一化与 `draft_hash12` 计算,并修正同一确认重试的幂等返回;
  `/project` 与 `/ocgoal` 已改为传 draft payload,不再由 command 自己实现 hash。
- P5-m 已落地: cockpit 的 domain mutation 写入口收敛到 `approval_prepare` receipt
  形态: intent/project/workitem/team-draft approve 在调用 explicit-human-confirmation
  mutation 前先落 `records://approval:cockpit:*` 确认记录,再透传返回三元组。
  `agent_run_approve` 与 `work_respond` 保留 Gateway/Kanban pending 的原生 approval ref,
  因为那两条的事实源是运行时待人项,不是 domain mutation 草案确认。
- P5-n 已落地: `domain-resource-protocol.md` 与 `disclosure-plane.md` 明确
  `records://approval:<surface>:<name>:<confirmation_id>` 只属于 domain mutation 草案确认;
  Progressive Disclosure 只消费 manifest 的 approval policy 并列出前置 helper,不拥有审批事实;
  Gateway/Kanban 运行时待人项继续保留原生 pending ref。
- P5-o 已落地: `cockpit/contract/receipt.ts` 声明 `ApprovalPrepareRequest/Response`,
  panel server 改用该公开类型;`cockpit-records-authority.md` 补明 `approval_prepare`
  wire payload、返回三元组、幂等与运行时 approval 边界。
- P5-p 已落地:旧测试里的 domain mutation 占位 approval ref 已迁到
  `records://approval:command:*` / `records://approval:cockpit:*`;运行时 Gateway/Kanban
  approval (`agent-run`、`work-respond:acp`) 保留原生 ref,并用注释钉明边界。
- P5-q 已落地: `validate_domains.py` 不只检查 approval 三元组,还要求暴露
  explicit-human-confirmation mutation 的 command 文档包含
  `approval_prepare(source="command:/<command>"...)`,防止复制错 command source。
- P5-r 已落地: `concept.task.record` semantic card 与 handbook/dist 已补明
  Records 索引 domain mutation approval receipt,但不复制源正文或 draft payload;
  handbook 旧 `projection/semantic` 路径同步改为当前 `app/semantic`。
- P5-s 已落地:清理/修正当前 CI、runbook、contract 注释、Infra 声明和 Brain MCP
  运行说明里仍指向旧 `brain-mcp/gate` / `projection` / `native` / `intent/control`
  / `serve` 的入口路径;历史说明只在明确标注“改造前”的位置保留。
- P5-t 已落地:新增 `selftest_restructured_paths.py` 并接入 `run-selftests.sh`,
  覆盖 GitHub Actions `paths`、Infra doctor check、Cockpit source refs、Brain MCP
  当前 runbook/源码入口和旧目录 `sys.path` 注入;同时修正迁目录后仍靠旧上溯层级
  计算 repo 根的 `cockpit_routes.py` / `audit.py`。
- P5-u 已落地: `selftest_appliers_locking.py` 的并发 project upsert 改到临时
  `OC_PROJECT_CORE`,只复制真实 `labels.yaml` 作为值域输入;`_apply_project`
  默认仍写真实 `project/core`,但测试不再污染真实声明源或 `project/.gen/projects.v1.json`。
- P5-v 已落地: `OC_PROJECT_CORE` 只在同时设置 `OC_ALLOW_PROJECT_CORE_OVERRIDE=1`
  时生效,否则 fail-closed;`selftest_appliers_locking.py` 覆盖该负例,
  `selftest_restructured_paths.py` 额外扫描生产 compose/runbook/Infra 声明不得设置它。
- P5-w 已落地:审查 `brain-mcp` / `project` / `context` / Infra / Cockpit 的
  `OC_*` 环境覆盖后,当前只有 `OC_PROJECT_CORE` 属于“可能改写 repo 真相源位置”的
  测试专用入口,已由 P5-v 加 allow-gate 与生产面扫描。`OC_PROJECTS_ROOT`、
  `OC_MEMORY_ROOT`、`OC_DB_PATH`、`OC_RECORDS_DB`、`OC_SESSIONS_DB`、
  `OC_PLATFORM_ROOT` 等是既有运行根、运维逃生阀或测试隔离根,本轮不在协议层额外加
  allow-gate。
- P5-x 已落地第一段: `domain-manifest.schema.json` 与 `validate_domains.py` 新增
  `write_authorities` 校验,默认要求 mutation writes 落在本 domain `truth.paths` 内;
  `team_upsert` 写 `capability/core/catalog.yaml` 时必须显式标为 `capability-catalog`,
  避免把全局能力目录继续误认为 Team truth。
- P5-y 已落地:当前运行面、命令本体、team materializer、team-ops、Cockpit evidence、
  workflow path 与 fixture 中仍把 `team/core/resources.yaml` 当现行事实源的残留已改为
  `capability/core/catalog.yaml` / capability catalog;`selftest_restructured_paths.py`
  扩展扫描 Team/Capability 旧路径,只允许明确 legacy fallback。
- P5-z 已落地:审查 `team_upsert(scope=resource)` 后,结论是不立即新增裸
  `capability_upsert` MCP 工具;因为 Capability 还没有独立 domain contract,直接拆工具会制造
  “有 mutation、无 domain”的新事实源刺。当前做法是把 `scope=resource` 明确标为 compatibility
  facade,manifest note 与 API docstring 都钉明它写的是 `capability/core/catalog.yaml` authority。
- P6-d 已落地: `validate_domains.py` 不再只检查 manager profile 与 manager skill 的名字存在,
  还会复用 `roster_resolver.resolve_resources()` 确认 `manager.skills[]` 已被对应 profile 实际解析到。
  这把 domain manifest 的 manager contract 与 Team roster 的真实能力绑定收成一条机器门。
- P6-e 已落地: `validate_domains.py` 现在要求每个 `mutation.validate_after[]` 必须已声明在同一
  domain 的 `ops.validate[]` 中。当前六个一级资源已满足这个规则,mutation 不能再自带一份游离校验清单。
- P6-f 已落地: generated catalog/disclosure 已是 `domain.yaml -> .gen/domain-capabilities ->
  .gen/disclosure-plane` 单向派生;真正的双清单在 provider `templates()`、API binding
  `@mcp.resource()` 与 `resources.read[]` 之间。`validate_domains.py` 现在要求 provider
  模板与 implemented read 集合完全一致,且每个 provider 模板必须被 api binding 注册。binding
  仍可额外暴露 index/list 类运行期清单资源,但不能悄悄扩张一级资源协议读面。
- P6-g 已落地: mutation schema 增加 `tool` 与 `api_binding`,区分 L3 暴露入口与
  `implemented_by` 的领域实现。`validate_domains.py` 现在验证 mutation tool 名必须等于
  mutation 名、api binding 必须实际暴露该工具、并且 binding 内必须通过同名
  `MUTATION.execute(_async)` 执行;同时反向扫描 `brain-mcp/app` 与 `brain-mcp/domains`
  中所有 mutation contract 调用,发现未声明名称即红。Capability catalog 的 mutation index
  也携带 `tool/api_binding`,供 disclosure/control plane 后续派生。
- P6-h 已落地: mutation schema 增加 `command_exposure: l3|hidden`,把“这个 mutation 是否属于
  该 domain command 的 L3 工具包”移到 mutation 本体。`validate_domains.py` 现在要求
  `command_exposure=l3` 的 mutation tool 必须出现在 `disclosure.l3.tools`,hidden mutation
  不得混入,并确认 `disclosure.l3.tools` 中的非 mutation 工具也确实由该 domain 的 API binding
  暴露。WorkItem 因此可以明确表达 `workitem_get/list` 是非 mutation L3 工具,
  `workitem_cancel/ledger` 是已实现但不进 `/work` command bundle 的 mutation。
- P6-i 已落地: `brain-mcp/kernel/disclosure_catalog.py` 新增 `mutation_tools(...)` 运行期 helper。
  `persona.DECLARE` 与 `persona.WORKITEM_MUTATIONS` 改为从 capability catalog 读取 mutation 工具事实;
  `HAND/BOT/COCKPIT` 等权限分层仍留在 persona,因为那是控制策略而不是资源事实。新增自测确认
  persona 与 catalog 的 mutation tool 集合一致。
- P6-j 已落地: `tools/gen-cockpit-artifacts.py` 现在从
  `.gen/domain-capabilities.v1.json::indexes.mutations_by_name` 派生
  `cockpit/contract/mutation-approvals.gen.ts`。Panel 的 `approval.ts` 不再手写
  explicit-human-confirmation mutation tools,只消费生成物并透传 `approval_prepare` 三元组。
- P6-k/final sweep 已落地:远端 context-layers 合并后一级资源从 6 个扩到 8 个
  (`memory`、`execution` 加入 manifest gate)。`gen-domain-capabilities.py` 已改为复用
  `validate_domains.DOMAIN_DIRS`,不再维护第二份 domain 列表。最终静态扫描确认:
  domain 列表、catalog/disclosure、mutation approval、Panel contract 四条链路均由
  domain/capability catalog 派生或由 validator 约束;剩余手写工具名属于具体 wire contract
  或测试断言,不是资源事实第二清单。

### P1. Manifest 和校验门

- 新增 schema: `context/core/domain-manifest.schema.json`。
- 新增八份 manifest。
- 新增 `validate_domains.py` 和 `brain-mcp/tests/selftest_domain_manifests.py`。
- 把 selftest 加入 `brain-mcp/run-selftests.sh` vendor-free 集合。

### P2. Capability Catalog 编译器

- 从八份 manifest 生成中间 catalog,字段覆盖 domain summary、refs、resources、mutations、commands、managers。
- 先输出只读 JSON 到 `.gen/domain-capabilities.v1.json`。
- 校验 `team/core/commands/README.md` 中的资源/工具清单与 catalog 一致,暂不反写。

### P3. Disclosure Compiler

- 用 catalog 生成 L0 domain summary 与 L1 command bundle。
- 把现有 `selftest_disclosure_resources.py` 中手写 URI 清单改为读 manifest/catalog。
- 保留 Brain MCP 现有注册代码,但加“注册表与 manifest 不一致即红”的测试。

### P4. Manager Profile 收口

- 把 `profile_ask.py` 的管理 profile 白名单改为从 manifest 的 `manager` 派生。
- 新建或拆分 `project-manager`、`goal-manager`、`context-manager`、`workitem-manager`。
- `project-learner` 保持只读组合诊断,不升格为 Project 写 manager。

### P5. 写路径协议化

- 现有 `declare_api` 保持作为 `project/goal/team` mutation facade。
- 为 `infra` 和 `workitem` 补齐明确 mutation contract 或声明为 external/runtime owner。
- 每个写动作进入统一 approval/audit 包装,但底层仍调用各 domain 现有 ops/service。
- 本阶段 mutation wrapper 只做 contract preflight、approval policy 闭集与参数无关审计;
  实际 HITL approval resolution 归 command/run 层后续接入。

## 非目标

- 本轮不新增单独的 Capability domain;`capability/core/catalog.yaml` 作为全局能力目录,
  由 domain manifest 与 Team materializer 显式消费或声明写入 authority。
- 本轮不改 WorkItem 的 SQLite 事务模型。
- 本轮不让 planned manager 假装已可用。
- 本轮不把 Brain MCP 变成新的业务事实源。
