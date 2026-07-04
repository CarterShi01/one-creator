---
doc: plan
title: "存量文档重构合并地图(创始人拍板固化 + 逐域手术计划)"
status: done
owner: architect
card: "design-docs-restructure"
harvest:
  - "design: 34 篇现状文档即积分产物(38→34;路径锚点警告清零;5 口径冲突按拍板统一;5 僵尸退役/改现状)"
  - "adr: 无新决策(沿 0057/0061 既有机制;创始人拍板 8 项固化于 plan.md,随单元退役历史在 git)"
  - "learn: 锚点存在性检查已常驻 validator+selftest(机制自执行);教训『改文档顺手验存量锚点』见批5 commit"
  - "todo: 无新增活项"
summary: "8 项拍板结果 + 5 批逐域手术顺序;分批试点,一域一 commit"
---
<!-- source: 台账 report-audit.md + 创始人 2026-07-04 拍板;本 plan = 第二步(拍板)产物,喂第三步手术 -->

# Plan:存量文档重构合并地图

## 1. 拍板结果(创始人 2026-07-04)

| # | 决策点 | 拍板 |
|---|---|---|
| ① | 执行范围 | **分批逐域,先试点**;一域一 commit,可回滚 |
| ② | 5 篇僵尸计划 | **追认 workdoc,按积分边退役**(不是简单删/改二选一):4 篇纯计划/报告收割残余后删除,1 篇混合(cap-materialization)动手术刀拆 |
| ③ | K4 命令数 | **4 条一等命令**(/work /team /learn /brain);command-surface §0"只有 2 条"改口 |
| ④ | K5 激活判据 | **锚驱动**(.oc/project 存在即激活);interaction-alignment §1"board 有活卡"改口 |
| ⑤ | K2 dify 状态 | **已部署运行**(vm-4-13);dify-integration 文首"尚未实现"过时,status draft→current |
| ⑥ | K3 portal 状态 | **前端已部署可看**;team-portal-ui header"未实现"过时,status draft→current |
| ⑦ | K1 7硬门 | 按代码真相修:capability-map 落点 brain-mcp/gate→CC session-hook(gate-discipline.sh),ADR 0050→0038 |
| ⑧ | 机制改进 | **做,这次顺带**:扩 validator 抽 design 路径锚点校验存在,做成常驻 CI(治本) |

## 2. 逐域手术顺序(分批)

| 批 | 内容 | 篇数 | 目的 |
|---|---|---|---|
| **批 1 · 试点** | 学习域(learning-loop / learning-lines) | 2 | 小、canon 已对、漂移轻;走完整流程校准 agent 手术质量 |
| **批 2 · 僵尸退役** | core-field-alignment、rnd-team-buildout、team-builder-agent、team-ops-glue(删)+ capability-materialization(拆) | 5 | 验证退役死门;追认 workdoc 走积分边 |
| **批 3 · 口径冲突** | K1(7硬门)、K4(命令数)、K5(激活)、K2(dify)、K3(portal) 涉及的篇 | ~7 | 消解内容矛盾,按拍板统一口径 |
| **批 4 · team 重灾区** | 先修根 team-layout,再连锁 paradigm/core-protocol/roster 降指针 | 6 | 最难;13 条重复矩阵,先修 canonical 再连锁 |
| **批 5 · 批量刷新 + 机制** | 其余路径漂移 sed(§1 映射表)+ workflow 行号 + 锚点 CI(决策⑧) | 剩余 | 机械修 + 治本机制 |

## 3. 每批积分边(退役/收割纪律)

- **批 2 退役**:删前收割——现状→对应 canon design 章节(如 core-field→resource-model §10 已覆盖=直接删;team-builder/team-ops-glue 有效洞察→收割进 team-layout 或 ADR);决策→已在 ADR;历史在 git。
- **每域手术**:改完刷 last_reconciled=手术日;跑 `validate-adr.py`(strict 绿)+ 三索引再生成无 diff;一域一 commit。
- **批 4 连锁**:team-layout 是重复链根(前提全假),必须先修/重写它,否则下游指针指向失效路径。

## 4. 关联

- 台账:report-audit.md(证据 + 重复矩阵)· spec.md(需求)· 上游 ADR 0057/0061
- 路径映射表:report-audit.md §1(sed 用;已逐条核实 2026-07-04:team/roles→team/core/roles、team/skills→team/core/skills、project.sh→materialize/compile/dispatch.sh、brain-mcp 扁平→registry/intent/native/gate/tests、learning-loop-execution-plan.md=死链不存在)
