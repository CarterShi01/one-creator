---
doc: tasks
title: "存量设计文档重构任务表(七域审计 → 拍板 → 逐域手术)"
status: done
owner: architect
card: "design-docs-restructure"
harvest:
  - "design: 34 篇现状文档即积分产物(38→34;路径锚点警告清零;5 口径冲突按拍板统一;5 僵尸退役/改现状)"
  - "adr: 无新决策(沿 0057/0061 既有机制;创始人拍板 8 项固化于 plan.md,随单元退役历史在 git)"
  - "learn: 锚点存在性检查已常驻 validator+selftest(机制自执行);教训『改文档顺手验存量锚点』见批5 commit"
  - "todo: 无新增活项"
summary: "五批手术全毕:38→34 篇、路径锚点警告清零、僵尸退役、口径统一、锚点CI常驻;单元退役"
---
<!-- source: spec-kit@bba473c + bmad story 契约;本单元 /goal 直驱无看板卡 -->

# Tasks:存量设计文档重构

**输入**:spec.md + docs/design/README.md 生成索引(canon 域划分)。

## Phase 1:漂移审计(P1,进行中)🎯

38 篇按 canon 域分 7 组,只读 agent(Explore,物理只读)并行扇出;每 agent 验 file:line 锚点 + 对照代码标三态 + 找域内重复。主控汇总成 report-audit.md 台账。

### 内嵌上下文(执行手所需切片)

- **分组**:A 系统总览(4:system-model/capability-map/system-topology/control-plane)· B 执行交互命令(6:execution-model/card-sources/command-surface/interaction-alignment/onboarding/workflow)· C team 核心(6:team-roster/team-meta-model/team-paradigm/team-layout/team-core-protocol/resource-model,**重复重灾区**)· D team 扩展(5:capability-materialization/flat-artifact-kinds/team-builder-agent/team-ops-ecosystem-glue-plan/team-suggestions,**查僵尸计划**)· E 信息交互(5,4 篇同 canon 域)· F 平台学习(5,查 learning-loop↔lines、l2↔platform-projection 重复)· G 安装遥测UI报告(7,查 core-field-alignment/rnd-buildout 是否已完成计划)
- **三态判据**:✅一致 / ⚠️漂移(引原句+代码 file:line)/ ❓不可验证(目标态/无锚)
- **测试标准**:台账 38 篇齐、每篇三态、重复矩阵、失效锚点清单;零文件改动

### 任务

- [x] T001 [P] 七域审计 agent 扇出(7 个 Explore 只读并行,全部完成)
- [x] T002 汇总七域报告 → report-audit.md(台账:根因+分级漂移+重复矩阵+僵尸清单+5口径冲突+合并地图)
- [x] T003 台账交创始人(待第二步拍板)

### 完成记录(执行手回填)

- **完成说明**:七域 38 篇全审完,report-audit.md 台账成形。核心产出:①1 个系统性根因(两轮重构=路径失效符号存活,可批量 sed)②5 篇僵尸计划(2 退役 3 改现状)③重复矩阵(team 域 13 条 + 其他域若干,canon 分配已定,多数降指针)④5 处需拍板的口径冲突(7硬门落点/dify状态/portal状态/命令数2vs4/激活判据)。健康样板:usage-telemetry 零漂移、idp-standards-layer 17/18、workflow 纯行号。
- **坑**:①architect profile 未在本项目 squad,被"用什么开什么"门拦 → 改用内置 Explore(物理只读)扇出;OC 门正常起作用的实证。②审计打脸:onboarding.md 我 G4 刚更新(07-04)却仍留 team/bridge 死路径——更新时只加新内容没查存量锚点。教训=改一篇文档要顺手验它的存量锚点。③check_doc_drift 有洞(不查跨目录路径搬家),已建议扩成常驻锚点 CI(台账 §6)。

## Phase 2:拍板合并地图(P1,创始人)✅

- [x] T010 创始人 2026-07-04 逐点拍板(8 项)→ 固化进 plan.md §1;逐域手术地图 plan.md §2(五批)

## Phase 3:逐域手术(P2,五批,等 goal 开工)

**内嵌上下文**:真相源 = plan.md(拍板+地图)+ report-audit.md(证据+§1 路径映射表,已逐条核实 2026-07-04)。纪律:一域一 commit + 每域跑 validate-adr strict 绿 + 三索引再生成无 diff + 刷 last_reconciled;审计已完成不重做。

- [x] 批1·试点 学习域 2 篇(learning-loop/lines):修锚点+canon 交叉指针+死链 learning-loop-execution-plan.md 删(不存在,正文已含代码落点)。做完停,交创始人校准手术质量。
- [x] 批2·僵尸退役 5 篇:core-field/rnd-buildout/team-builder/team-ops-glue 追认 workdoc→收割残余→删;capability-materialization 拆(现状留、僵尸提案段退)。
- [x] 批3·口径冲突 ~7 篇:K1 7硬门(capability-map 落点→CC hook,ADR 0050→0038)、K4 命令 4 条(改 command-surface§0)、K5 锚驱动(改 interaction§1)、K2 dify current(改文首)、K3 portal current(改 header)。
- [x] 批4·team 重灾区 6 篇:先修根 team-layout(前提全假,重写为现状 model/compile),再连锁 paradigm/core-protocol/roster 降指针(13 条重复矩阵,report-audit§3)。
- [x] 批5·批量刷新+机制:其余路径漂移 sed(report-audit§1 映射)+ workflow 行号;决策⑧扩 validator 抽 design 路径锚点校验存在→常驻 CI(治本)。
- [x] 收尾:本单元 done→harvest→integrated→退役;push master。

## 依赖与并行

- Phase 1 七域并行(无依赖);Phase 2 依赖 Phase 1 台账;Phase 3 依赖 Phase 2 裁决。
