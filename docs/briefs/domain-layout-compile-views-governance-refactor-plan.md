---
doc: plan
title: "一级公民目录职责收敛与 materialize 退役实施计划"
status: completed
owner: architect
summary: "保留 <domain>-ops 作为一级公民的机械契约层，把机器合同、读取视图、深度治理和目标端安装分别收敛到 compile、views、governance 与 Distribution；先迁薄域，再专项审查 Team/Infra 两个厚域，最终删除现役 materialize 目录与代码路径。"
design_refs: ["top-level-module-architecture", "citizen-object-model", "agent-interface-compilation", "install-architecture"]
last_reconciled: "2026-08-16"
---

# 一级公民目录职责收敛与 materialize 退役实施计划

> **实施状态（2026-08-16）：已完成。** Wave 0–6 已全部落地，七个一级公民的
> `materialize/` 代码与兼容目录已退役，Team/Infra 厚域边界已分拆，Project 目标端适配已归
> Distribution，Domain compiler 已收敛到 `domain/compiler/`。最终结构门、Tier 0、统一离线门禁
> 与 Claude Code/Codex/Hermes 三端原生安装测试全部通过。

## 0. 决策结论

本轮不是重做 Domain Kernel，而是把上次 Distribution、Agent Profile、Team 大迁移后留下的目录与责任回归
重新收干净。最终统一语言如下：

```text
<domain>/
├── core/                  人工维护的事实声明
├── model.py               对象、字段、约束与不变量
├── manager.py             领域公开操作
├── <domain>-ops/          机械校验、漂移门、契约自测
├── governance/            可选：体检、建议、评估、治理编排
├── compile/               可选：生成机器行为合同
├── views/                 可选：生成只读视图、索引、摘要
├── templates/             可选：该域拥有的模板
└── .gen/
    ├── contracts/         compile 的可重建产物
    └── views/             views 的可重建产物
```

`<domain>-ops/` 是保留并强化的统一命名，不改成泛化的 `ops/`：目录名在跨域搜索、CI 命令和诊断收据里直接
携带 owner，且现有 Architecture、Goal、Infra、Project、Project Intent、WorkItem 已大体采用这套形状。

四个容易混淆的责任按下列判据切开：

| 责任 | 回答的问题 | 允许做什么 | 不允许做什么 |
|---|---|---|---|
| `<domain>-ops/` | 声明和合同机械上是否合法、是否漂移 | validate、selftest、schema/contract gate | 做 LLM 判断、给治理建议、安装到 Hand |
| `governance/` | 这个域是否健康、该怎么治理 | checkup、sensor、recommend、evaluation、operator pipeline | 绕过 Manager/Store 另写事实 |
| `compile/` | 机器以后按什么合同执行或校验 | 生成 schema、IR、contract、state-machine artifact | 生成 Hand 路径或目标原生文件 |
| `views/` | 人和查询怎样更方便地看到事实 | 生成 index、summary、portal、graph/read model | 成为第二真相、决定行为是否合法 |

一句话判据：**compile 产物决定机器行为，views 产物只描述现状；ops 判断合同是否成立，governance 判断该
如何经营这个域。**

## 1. 范围与硬边界

### 1.1 本轮覆盖

- 退役现役代码中的 `materialize/` 万能目录；
- 把混在 `materialize/`、`<domain>-ops/` 里的 compile、view、governance、install 责任归位；
- 保留并统一七个一级公民的 `<domain>-ops/` 机械契约层；
- 把 Project 的 Hand/target 适配迁回 Distribution；
- 把 Goal 与 Project 当前共用的派生视图拆回各自 owner；
- 更新代码 import、CI、active docs、Agent Profile skill、Distribution entrypoint 与真实安装路径；
- 删除迁完后的旧代码、旧目录、空目录和仅含 `__pycache__` 的壳。

### 1.2 本轮不覆盖

- 不改变 `Citizen`、`Document`、`Store`、`Manager.invoke()`、`OperationSpec` 的调用语义；
- 不改变 CRUD、CAS、状态机、审批、审计与 rollback；
- 不改变 Team selector、routing、usage、eval 的算法；
- 不改变 Infra doctor、build、compose、deploy 的行为；
- 不改变 Brain MCP tool/resource wire、用户命令语义和三端安装终态；
- 不借目录移动解决 Project repo YAML 与中心 Object DB 的最终权威收敛；
- 不修改冻结 ADR、历史 handoff 或归档 brief 中的旧路径文字；
- 不为对称创建空 `compile/`、`views/` 或 `governance/`。

### 1.3 两个厚域例外

Team 与 Infra 是相对特殊的厚域。统一只约束它们的**对外责任边界**，不拍平内部已经成立的抽象：

```text
Team 保留：eval/ · reference/ · governance/{pipeline,mcp,methodology,routing,recommend,usage}
Infra 保留：build/ · compose/ · deploy/ · governance/{doctor,health}
```

任何 Team/Infra 文件在移动前都必须先回答三问：

1. 它校验静态合同，还是经营运行中的系统？
2. 它产生 view、machine contract，还是直接执行安装/恢复？
3. 它的调用方是域内模块、Brain、Distribution、宿主 cron，还是已发布 wire？

回答不清楚就不移动，不能为了目录整齐改变 ownership。

## 2. 现状判断

当前 `materialize` 至少混用了四种责任：

| 当前路径 | 实际责任 | 结论 |
|---|---|---|
| `architecture/materialize/compile/model.py` | 生成全系统读取图 | 是 view，不是 compile |
| `project/materialize/compile/views/gen-projects-view.py` | Project/Goal 聚合读取模型 | 拆为 Project view 与 Goal view |
| `project/materialize/model/validate_projects.py` | 声明机械校验 | 归 `project-ops/` |
| `project/materialize/compile/{projector,apply}.py` | Hand target plan/render/apply | 归 Distribution |
| `project-intent/materialize/hermes/*` | 治理 prompt + Hermes cron adapter | 拆为 governance + Distribution |
| `workitem/materialize/compile/gen-contracts.py` | 机器合同 | 归 `compile/` |
| `workitem/materialize/create-context.py` | 管理员确定性修复工具 | 归 `workitem-ops/` |
| `workitem/materialize/templates/` | WorkItem 文档模板 | 归 `templates/` |
| `project/documents/materialize/` | Project 文档标准安装器 | 正名为 `install/` |

因此应保留 materialization 这个架构概念，但退役 `materialize/` 这个万能目录名。

## 3. Wave 0：建立可归因基线

### 3.1 进入门

```bash
git status --short --branch
git ls-files | rg '/materialize/|/(architecture|goal|infra|project|project-intent|team|workitem)-ops/'
python3 tools/verification/agent_interface_gate.py offline
python3 tools/verify_goal_layer.py --tier 0
python3 distribution/tests/selftest_native_install.py
```

保存以下生成物的 bytes/digest，作为迁移后等价性基线：

```text
architecture/.gen/system-model.v1.json
project/.gen/projects.v1.json
team/.gen/roster.v1.json
team/.gen/portal.json（存在时）
workitem/.gen/workitem-contract.v1.json
.gen/domain-surfaces.v2.json
```

本轮目录重构不需要跑 Team 的 26/624 次真实 LLM routing probe。没有修改 routing 算法却产生真实费用，
既不能增加证明力，也会污染行为归因。

### 3.2 退出门

- 工作树 clean；
- offline gate 与 Tier 0 基线有可复核收据；
- 所有旧路径调用方已分类为 code / CI / active docs / generated / external install / history；
- Team、Infra 的外部 cron、Docker mount、MCP wire 与 Agent Profile consumer 单独列出。

## 4. Wave 1：Architecture、Goal、WorkItem 薄域归位

### 4.1 Architecture

```text
architecture/materialize/compile/model.py
  → architecture/views/gen_system_model.py

architecture/architecture-ops/validate_model.py
  → 保持 architecture/architecture-ops/validate_model.py

architecture/.gen/system-model.v1.json
  → architecture/.gen/views/system-model.v1.json
```

`system-model` 只服务 `map/locate/impact` 读取面，不决定系统能否执行某个操作，所以它属于 views。同步更新：

- `architecture/api.py`；
- `architecture/README.md` 与 active design；
- `agent-profile/system/skills/system-architecture.md`；
- `tools/verification/agent_interface_gate.py`；
- 生成物内的 source/path 元信息。

验收：节点、边、counts 与迁移前一致，只有 generator/output path 允许变化。

### 4.2 Goal

`goal/goal-ops/` 保持原名和机械职责，不为 Goal 创建空 compile。

新增：

```text
goal/views/gen_goals.py
goal/.gen/views/goals.v1.json
```

把目前寄居在 `project/.gen/projects.v1.json` 的 `areas`、`goals` 拆回 Goal。Project governance、Brain 或
Cockpit 需要组合时显式读取两个 view，不再让 Project view 持有 Goal 的派生副本。

验收：

```bash
python3 goal/goal-ops/validate_goals.py
python3 goal/goal-ops/validate_goal_objects.py
python3 goal/views/gen_goals.py --check
```

### 4.3 WorkItem

```text
workitem/materialize/compile/gen-contracts.py
  → workitem/compile/gen_contracts.py

workitem/materialize/create-context.py
  → workitem/workitem-ops/create_context.py

workitem/materialize/templates/single/
  → workitem/templates/single/

workitem/workitem-ops/
  → 保持原名

workitem/.gen/workitem-contract.v1.json
  → workitem/.gen/contracts/workitem-contract.v1.json
```

同步修改 WorkItem workflow、Project documents installer、Storage seam selftest、Team 写作 skills、
`ValidatorSpec`、README 与 active design。

验收：

```bash
python3 workitem/workitem-ops/validate_workitems.py --selftest
python3 workitem/compile/gen_contracts.py --check
python3 workitem/workitem-ops/selftest_workitem_docs.py
python3 workitem/workitem-ops/create_context.py --check
```

## 5. Wave 2：Project 拆开机械校验、治理、view 与 Hand 安装

### 5.1 Project 自己保留的责任

```text
project/materialize/model/project_resolver.py
  → project/declarations.py

project/materialize/model/validate_projects.py
  → project/project-ops/validate_projects.py

project/materialize/compile/views/gen-projects-view.py
  → project/views/gen_projects.py

project/project-ops/{validate_project_objects,selftest_*}.py
  → 保持 project/project-ops/

project/project-ops/{checkup,sensors,thresholds,fixtures}
  → project/governance/

project/.gen/projects.v1.json
  → project/.gen/views/projects.v1.json
```

`project/declarations.py` 暂时只是现有 repo declaration 兼容读层，不在本轮决定它与 Object DB 的终态。
新的 Project view 只包含 Project，不再混入 Goal/Area。

### 5.2 Distribution 接回 target-specific 责任

```text
project/materialize/compile/projector.py
  → distribution/plan/project_context.py
    + distribution/render/project_context.py

project/materialize/compile/apply.py
  → distribution/apply/project_context.py

原 apply.py --selftest
  → distribution/tests/selftest_project_context.py
```

责任链固定为：

```text
Project target-neutral identity view
  → Distribution plan(target strategy/path)
  → Distribution render(project.json / managed rules block bytes)
  → Distribution apply(idempotent filesystem transaction)
```

Project 的物化漂移检测归：

```text
project/governance/materialization_drift.py
```

它比较 Project identity 与已安装副本，不拥有 Hand capability matrix。

验收必须证明：

- Claude Code 仍只写 `.oc/project.json`；
- Codex 仍按显式 `--rules` 写 AGENTS.md 托管块；
- Hermes 仍不写 Provider Home 业务副本；
- marker、幂等、未知 target 报错和块外内容保留行为不变；
- Distribution target descriptor 仍是端差异的唯一来源。

### 5.3 Project documents installer

```text
project/documents/materialize/
  → project/documents/install/
```

它安装的是目标无关的 Project 文档标准，不是 Agent Hand package，因此留在 Project documents 内正名为
install。已安装项目内的 `docs/adr`、`docs/design`、`docs/work` 路径不变。

## 6. Wave 3：Project Intent 归位

```text
project-intent/project-intent-ops/validate_project_intent.py
  → 保持 project-intent-ops/

project-intent/project-intent-ops/selftest_manager.py
  → 保持 project-intent-ops/

project-intent/project-intent-ops/dream.py
  → project-intent/governance/dream.py

project-intent/materialize/hermes/dream-prompt.md
  → project-intent/governance/dream_prompt.md

project-intent/materialize/hermes/install-dream-cron.sh
  → distribution/lifecycle/hermes/install_project_intent_dream.sh
```

fixture 按真正使用者拆进 `project-intent-ops/fixtures` 或 `governance/fixtures`。Project Intent 最终没有
materialize、compile 或 views，因为当前没有这些真实责任。

## 7. Wave 4：Team 厚域专项收敛

### 7.1 目标内部结构

```text
team/
├── core/
├── model.py
├── manager.py
├── resolver.py
├── team-ops/                   机械合同层
├── views/                      roster / portal
├── governance/
│   ├── pipeline/
│   ├── mcp/
│   ├── methodology/
│   ├── routing/
│   ├── recommend/
│   └── usage/
├── eval/                       工作交付核验，继续独立
└── reference/                  外部学习源
```

### 7.2 初步文件归属

```text
team/ops/{validate,check_doc_drift}.py
  → team/team-ops/

team/ops/views/*
  → team/views/

team/team-ops/{validate_orchestration,selftest_schema_coverage}.py
  → 保持在 team/team-ops/

team/team-ops/{checkup,learning_report,pipeline,mcp,methodology,routing,recommend,usage}
  → team/governance/

team/team-ops/write_team_suggestions.py
  → team/governance/write_team_suggestions.py

team/team-ops/write_project_suggestions.py
  → project/governance/write_project_suggestions.py
```

`selftest_lifecycle.sh` 不能整文件按名字猜归属：验证 core/contract 的部分拆进 `team-ops/`，验证治理
pipeline 的部分进入 `governance/tests/`。

### 7.3 Team `.gen` 清点

逐个证明 producer 与 production consumer：

```text
TEAM.md · roles.tsv · roster.v1.json · portal.json · hands/ · profiles/
ruler/ · bundles/ · agent-cards/
```

- Team read model → `.gen/views/`；
- 已被 Agent Profile/Distribution 接管 → 删除；
- 无生产 consumer → 删除；
- 不因“以前生成过”而保留。

Team 不重新建立 compile，除非审查发现真正的 target-neutral Team machine contract。Role/Profile 与
Hand-native 文件继续分别由 Agent Profile、Distribution 编译。

`team-ops-mcp` 等已发布 wire identity 不随目录机械改名；只有确认没有外部持久消费者并具备版本迁移后，
才另开接口改名。

## 8. Wave 5：Infra 厚域专项收敛

### 8.1 目标内部结构

```text
infra/
├── core/
├── model.py
├── manager.py
├── infra-ops/                  机械合同层
├── views/                      README system view / cockpit read model
├── governance/                 doctor / health / heartbeat
├── build/
├── compose/
└── deploy/
```

### 8.2 初步文件归属

```text
infra/infra-ops/{validate,selftest_*}.py
  → 保持 infra/infra-ops/

infra/infra-ops/gen-system-view.py
  → infra/views/gen_system_view.py

infra/infra-ops/infra_view.py
  → infra/views/infra_view.py

infra/infra-ops/doctor.py
  → infra/governance/doctor.py

infra/infra-ops/learning-heartbeat.sh
  → infra/governance/learning_heartbeat.sh

infra/infra-ops/up.sh
  → infra/deploy/up.sh

infra/infra-ops/ensure-api-server.sh
  → infra/deploy/ensure_api_server.sh
```

Infra 专项验收额外包含：

- `infra_view` 经明确 import 复用 doctor，不再依赖同目录 `sys.path` 偶然命中；
- 宿主 crontab 中 learning heartbeat 的绝对路径同步迁移并留下收据；
- `infra/core/components.yaml` 的 `declared_in`、doctor、recovery 命令同步更新；
- active runbook、Agent Profile infra skill 与 Docker/compose 引用同步更新；
- 当前物理存在但只含 cache 的 `infra/ops/` 壳删除。

## 9. Wave 6：Domain Meta Compiler 正名

`domain/` 是元协议，不是业务一级公民，因此不强行命名成 `domain/domain-ops/`。它继续保留 `domain/ops/`
作为元协议机械门，只把编译实现正名：

```text
domain/surface_compile/
  → domain/compiler/

domain/ops/compile-surfaces.py
  → domain/compiler/build_surfaces.py

domain/ops/check-surface-drift.py
  → domain/ops/check_surface_drift.py
```

实施审计发现 `domain.compile` 已是 concrete Manager 广泛使用的公开操作装饰器；Python 加载同名
`domain/compile/` 子包会覆盖该属性并破坏 `from domain import compile`。因此终态使用名词
`domain/compiler/`，职责不变且不增加兼容层。

根级 `.gen/domain-surfaces.v2.json` 与 `.gen/mcp-client-manifest.v1.json` 本轮不移动。它们是跨 Domain、
Brain、Agent Profile、Distribution 的 release artifact；迁移它们属于 release protocol 变更，不应混进
一级公民内部目录整理。

## 10. 引用迁移纪律

每个 Wave 必须原子更新六类引用：

1. Python import、同目录 import 与 `sys.path.insert`；
2. shell、workflow、Docker mount、host cron；
3. `ValidatorSpec`、Infra `declared_in/doctor/recovery`；
4. Agent Profile skills、Distribution entrypoint specs；
5. active README、design canon、runbook；
6. 生成 release、hash content 与 drift fixture。

历史内容规则：

- `docs/adr/**` 不改旧路径；
- `docs/handoff/**` 与归档 brief 通常不改；
- active README/design/skills/workflow 必须改；
- 历史文档若被活跃真相扫描器命中，明确标注“历史路径/已退役”，不伪造成当前路径。

最终不保留 symlink、旧路径 wrapper、转发脚本、空目录或只有 `__pycache__` 的壳。为了让每个 commit 可
bisect，按 Domain 原子移动并同步消费者，不靠长期双路径兼容。

## 11. 验证矩阵

### 11.1 局部验证

| 域 | 必跑门 |
|---|---|
| Architecture | view drift + `architecture-ops/validate_model.py` |
| Goal | declaration + Object DB validator + Goal view drift |
| Project | declaration validator + governance checkup selftest + Distribution project-context selftest |
| Project Intent | protocol validator + Manager selftest + Dream packet test |
| WorkItem | contract、docs、Manager、context repair tests |
| Team | roster、doc drift、orchestration、governance lifecycle、views |
| Infra | declaration validation、四组 selftest、doctor selftest、view build |

### 11.2 集成验证

```bash
python3 domain/ops/selftest_domain_kernel.py
python3 domain/ops/selftest_write_kinds.py
python3 domain/ops/selftest_context_protocol.py
python3 domain/tests/selftest_surface_v2.py

python3 agent-profile/ops/compile.py --check
python3 brain-mcp/ops/compile-client-manifest.py --check
python3 distribution/tests/selftest_v2.py
python3 distribution/tests/selftest_native_install.py
python3 runner/tests/selftest_release.py

python3 tools/verification/agent_interface_gate.py offline
python3 tools/verify_goal_layer.py --tier 0
```

### 11.3 结构退出门

最终结构检查：

```bash
git ls-files | rg '/materialize/'
find architecture goal infra project project-intent team workitem \
  -type d -empty -print
```

预期：

- 七个一级公民没有 tracked `materialize/`；
- `<domain>-ops/` 全部存在且只承担机械合同；
- 不存在 `team/ops/` 或其他与 `<domain>-ops/` 平行的第二机械目录；
- 旧路径只允许出现在冻结历史文字中，不得出现在生产代码、CI、active docs、skills 或 runbook。

## 12. 最终验收标准

全部满足才算完成：

1. 七个一级公民下没有现役 `materialize/` 代码或目录；
2. `<domain>-ops/` 是唯一机械合同层；
3. `compile/` 只生成机器合同，`views/` 只生成读取模型；
4. target、Hand、安装路径与目标原生 bytes 不进入 Domain compile；
5. Team、Infra 的厚域内部抽象保留，没有为表面对称而拍平；
6. Project 的目标端适配已经进入 Distribution；
7. Goal 与 Project 不再共用一份派生 view；
8. 所有旧命令路径从 active code、CI、skills、runbook 消失；
9. 历史文档可以保留旧路径，但不会被当成现状；
10. 生成物、安装物、MCP wire 和用户命令语义等价；
11. 所有局部与集成门绿色；
12. 不留下兼容壳、空目录和无 consumer 的旧 `.gen` 产物。

## 13. 建议提交顺序

1. `refactor(architecture-goal): separate domain views from mechanical ops`
2. `refactor(workitem): split contracts templates and repair ops`
3. `refactor(project): separate views ops and governance`
4. `refactor(distribution): absorb project and hermes target adapters`
5. `refactor(project-intent): separate governance from target lifecycle`
6. `refactor(team): converge mechanical ops views and governance`
7. `refactor(infra): preserve thick internals under explicit boundaries`
8. `refactor(domain): normalize the shared compiler package`
9. `chore(generated): regenerate artifacts and retire materialize paths`

每个提交必须自身可运行、可回滚。Team 与 Infra 只有在各自专项依赖审查完成后才落，不与前五个薄域绑成
一个无法归因的大提交。
