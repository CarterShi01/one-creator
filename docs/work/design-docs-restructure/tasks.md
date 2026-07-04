---
doc: tasks
title: "存量设计文档重构任务表(七域审计 → 拍板 → 逐域手术)"
status: in-progress
owner: architect
card: "design-docs-restructure"
summary: "Phase1 七域漂移审计并行扇出(进行中)→ Phase2 创始人拍板合并地图 → Phase3 逐域手术"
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

- [ ] T001 [P] 七域审计 agent 扇出(已发,后台跑)
- [ ] T002 汇总七域报告 → report-audit.md(台账:漂移清单 + 重复矩阵 + 僵尸计划 + 建议合并地图)
- [ ] T003 台账交创始人

### 完成记录(执行手回填)

- **完成说明**:_(审计回来填)_
- **坑**:architect profile 未在本项目 squad,被"用什么开什么"门拦 → 改用内置 Explore(物理只读)扇出;这是 OC 门正常起作用的一次实证。

## Phase 2:拍板合并地图(P1,创始人)

- [ ] T010 创始人逐 canon 域裁决(合并/降指针/退役)→ 落 report-audit.md 或新 plan.md

## Phase 3:逐域手术(P2)

- [ ] T020 试点小域(学习域 2 篇)走完整流程,校准手术质量
- [ ] T021 逐域手术(域按拍板优先级),一域一 commit + validator 绿 + 索引再生成
- [ ] T022 收尾:全量 last_reconciled 核对;本单元 done→harvest→退役

## 依赖与并行

- Phase 1 七域并行(无依赖);Phase 2 依赖 Phase 1 台账;Phase 3 依赖 Phase 2 裁决。
