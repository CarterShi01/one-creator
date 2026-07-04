---
doc: report
title: "存量设计文档漂移审计台账(38 篇 · 七域并行只读审计)"
status: done
owner: architect
card: "design-docs-restructure"
harvest:
  - "design: 34 篇现状文档即积分产物(38→34;路径锚点警告清零;5 口径冲突按拍板统一;5 僵尸退役/改现状)"
  - "adr: 无新决策(沿 0057/0061 既有机制;创始人拍板 8 项固化于 plan.md,随单元退役历史在 git)"
  - "learn: 锚点存在性检查已常驻 validator+selftest(机制自执行);教训『改文档顺手验存量锚点』见批5 commit"
  - "todo: 无新增活项"
report_kind: audit
summary: "七域漂移审计全汇总(38篇):1 系统性根因(两轮重构)+ 5 僵尸计划 + 重复矩阵 + 5 处口径冲突;供创始人拍板合并地图"
---
<!-- 审计法:38 篇按 canon 域分 7 组,Explore 只读 agent 并行扇出;每 agent 验 file:line 锚点 + 对照代码标三态 + 找域内重复。本台账=主控汇总。基线 HEAD=49b499c(2026-07-04)。 -->

# 存量设计文档漂移审计台账

> **审计员**:7 个只读 Explore agent(architect profile 被 squad 门拦=OC 门正常起作用)· **只读,零文件改动** · **七域 38 篇全部完成**。

## 0. 执行摘要 — 好消息比想象的多

**结论先行:38 篇里真正需要"内容级重写"的是少数,大多数是一次机械刷新。** 怕大改的恐惧现在有了边界。

- **1 个系统性根因,不是 38 处独立病**:两轮大重构(见 §1)让路径锚点成批失效,但**符号绝大多数存活**——批量改路径即可,非逐篇重写。
- **5 篇僵尸计划**(§4):已完成的计划/报告靠 `status:current/draft` 赖在 design/,是 ADR 0057 审计所指"已完成计划永生"的活体样本。2 篇该退役、3 篇该从"提案"改写为"现状"。
- **13 条重复矩阵**(§3),集中在 team 域;canon 分配已由 frontmatter 定好,多数只需把附属篇的越界重述**降为指针**。
- **5 处实质口径冲突**(§2),非路径可机械修,**需创始人拍板**。
- **1 处"最新 reconcile 却仍漂移"警示**:onboarding.md 昨/今日(07-04)刚复核,却仍带 team/bridge 死路径——复核只校了脑侧符号、漏了 team 目录重排。证明 `last_reconciled` 日期不可全信、`check_doc_drift` 覆盖有洞(见 §5 B 域)。
- **健康样板**:`usage-telemetry`(零漂移)、`idp-standards-layer`(17/18,刚校准)、`flat-artifact-kinds`(已自我对账)——证明机制работает,只是没被普遍执行。

## 1. 系统性根因:两轮重构,锚点失效但符号存活

| 文档里的旧路径(锚点) | 现真实路径 | 波及 |
|---|---|---|
| `team/scripts/*` | `team/materialize/{model,compile,state}/*` | 全 team 域 + install/per-project |
| `team/bridge/{cc,codex}/apply.sh`、`render/*` | `team/materialize/compile/{cc,codex}/apply.sh` | platform-projection、flat-artifact、cap-materialization |
| `team/bridge/hands.yaml` / `render/hands.yaml` | **`team/core/hands.yaml`**(六篇没一篇说对) | team 全域 |
| `team/bridge/hooks.yaml` | **已退役**(intent 迁 resources.yaml 内嵌) | platform-projection、flat-artifact |
| `team/bridge/commands/`、`team/schema/` | `team/core/commands/`、`team/core/*.schema.json` | paradigm、core-protocol |
| `brain-mcp/*.py`(扁平) | `brain-mcp/{registry,intent,native,gate,tests}/*.py` | system-model、control-plane、per-project-home |
| `project.sh` | `dispatch.sh`;`plan_commit`→`team_commit`;`ORCHESTRATOR_ONLY`→`COCKPIT_ONLY` | control-plane、platform-projection |

**关键洞察(C 域)**:team-layout 设计的目标目录 `materialize/{resolve,check,assemble,render}` **从未被采纳**——实际落地是 `model/`+`compile/`,那四个目录成了空壳。所以 core-protocol/paradigm 引用的"materialize 子路径"锚点是"指向一个未实现方案"的双重失效。**team-layout 是重复链的根,且其根前提("落地未做")本身已假**——修它之前,所有下游指针都指向失效路径。

## 2. 实质口径冲突(需创始人拍板,非机械可修)

| # | 冲突 | 三方说法 | 代码真相 |
|---|---|---|---|
| K1 | **"7 硬门"落点 + ADR 号** | capability-map §3:brain-mcp/gate + ADR 0050 + 🟢LIVE;control-plane:业务门已移除;两者矛盾 | 7 硬门实为 CC session-hook `team/materialize/compile/cc/hooks/gate-discipline.sh`(ADR **0038**);brain-mcp/gate 只剩 persona/surface。**capability-map 落点、ADR、状态三者皆错** |
| K2 | **dify 实现状态** | dify-integration 文首"尚未实现"(draft);§4/§5"已建(vm-4-13,Dify 1.15 live)/已实测" | infra 侧似已部分推进,文首状态未同步。需对齐 |
| K3 | **team-portal-ui 实现状态** | header"从0重设计,未实现";§7"P1-P4 全部代码完成待 deploy" | 数据层已实现(portal.json 已生成);前端在 webui fork 外仓。header 过时 |
| K4 | **手侧命令总数(2 还是 4)** | command-surface§0:"只有两条命令(/team,/work),没有第三条";interaction-alignment§4:"四轴正交基 /work /team /learn /brain" | `team/core/commands/` 确有 4 个(brain/learn/team/work)。command-surface§0 需收编 /learn /brain |
| K5 | **项目激活判据(board 有活卡 vs 锚驱动)** | interaction-alignment§1:门=board 有活卡,`.oc/project` 是 legacy"不再当激活信号";onboarding§3/§7:`.oc/project` 锚=唯一 opt-in 真相/激活判据 | onboarding§6 自陈在取代旧"board 可达"软判据;interaction§1 未跟进锚驱动改造。两篇给读者矛盾心智,需统一到锚驱动 |

## 3. 跨文档重复矩阵(合并地图,供拍板)

### team 域(canon 已分配:meta-model=team-abstraction canonical;resource-model=resource-model canonical;paradigm/core-protocol/roster=附属各持一轴;layout=无 canon 目录契约)

| 重复概念 | 涉及篇 | 应 canonical | 处置 |
|---|---|---|---|
| 正交轴+硬轴判据 | meta-model§2 / paradigm§1 / core-protocol§3.2 / roster / resource-model§10.3 | **meta-model§2** | paradigm§1 降指针(且现状已失真) |
| selector 语法+就近覆盖 | meta-model§3 / core-protocol§3.1 / paradigm§3 | **meta-model§3** | core-protocol 已正确指回;paradigm§3 压缩 |
| labels/kind/硬轴显式 | core-protocol§3 / paradigm§3 / meta-model§2 | **core-protocol§3** | paradigm§3 高度重叠→降指针 |
| **物化两性质(三名一物)** | core-protocol§3.4.2(内容搬运) / paradigm§2(标准件) / resource-model§2(内容件) | **resource-model§2** | ★统一术语(最大认知税)+ 其余留指针+命名映射 |
| 物化管线五段 | layout§4 / core-protocol§4 / meta-model§8 / paradigm§4 | **layout§4** | 都引未落地目录名;修 layout 后连锁刷新 |
| kind 收敛(删 toolset/cli) | resource-model§10 / paradigm§2 / core-protocol§3.3 | **resource-model§10** | paradigm§2 现状段直接矛盾→删,指回 |
| A2A card/descriptor 派生 | meta-model§5 / paradigm§6 | **meta-model§5** | paradigm§6 把已实现列"待办"→改 |
| team↔brain-mcp 边界 | layout§1+附录B / paradigm§10 / resource-model§1 | **layout§1** | layout 锚点已失效,先修根 |
| slash 命令=糖 | paradigm§7/§10 / layout§5.3 / core-protocol§1 | **core-protocol§1** | paradigm 未同步 kind:command 取代 |

### 其他域

| 重复 | 涉及篇 | 处置 |
|---|---|---|
| learning 机制双写 | learning-loop(canonical)↔ learning-lines(canon_ref) | 方向对;lines 的机制/代码表降为指向 loop 的指针;"记忆边界(07-04)"段认 lines 为 canonical 反向指 |
| (kind×hand)物化 | capability-materialization§5 ↔ flat-artifact-kinds 全文 | 同一机制两面,合并或互引 |
| team-ops 重组两视角 | team-builder-agent§4 ↔ team-ops-glue 全文 | 同一重组两视角,高度重复 |
| profile 三轴 | system-model§脊柱 ↔ capability-map§4 | capability-map§4 收为纯指针 |
| 控制面落脑/单写者 | system-model§一页心智 ↔ control-plane 全篇 | system-model 3 bullet 降一句指针 |
| core-field 字段律 | core-field-alignment ↔ resource-model§10 | core-field 退役后消解 |
| 看板只在跨边界出现(三象限) | card-sources§0(canonical)↔ command-surface§1/§3 | command-surface 降指针 |
| source-agnostic 执行后端/bridge 代持 | execution-model§2(canonical)↔ interaction-alignment§10 ↔ card-sources | interaction§10 是动态展开,card-sources 引用式,可留 |
| 源头②/单写者落卡(team_commit) | card-sources§源头②(canonical)↔ command-surface ↔ interaction§5 | 三篇讲同一落卡,command-surface/interaction 降指针 |
| squad 门(全加载+PreToolUse 选B) | command-surface§4(canonical)↔ onboarding§6 ↔ interaction§10表B | 后两篇降指针 |

## 4. 僵尸计划清单(0057"已完成计划永生"活体)

| 文档 | 体裁 | 完成证据 | 建议 |
|---|---|---|---|
| **core-field-alignment.md** | 决策+执行计划(标"landed") | 现状已归 resource-model§10;`materialize.py` 死锚 | 🧟 **退役**:决策→ADR,现状留 resource-model,删(历史在 git) |
| **rnd-team-buildout-phase1.md** | Phase1 报告(标"未部署/已回退") | 18 资源已入 resources.yaml、组级 binding 已入 roster 并已演进;数字 55→73 过时(实 109/22) | 🧟 **退役**:收割"§1 拆分触发表"后删 |
| **capability-materialization.md** | 现状+提案(§5"待ADR不实现") | plugins.py+projector:182+install-team:141 全落地 | 改写为现状:物化器已建,仅 cc-workflow 一格待真资源 |
| **team-builder-agent.md** | 提案(draft"待评审/请拍板") | team-ops-mcp 8 工具+目录重组+情境感知全落主干 | 整体降为现状记录,退役施工计划段 |
| **team-ops-ecosystem-glue-plan.md** | 方案(draft"不进 master") | D1-D3 已落 pipeline/;"不进 master"横幅最大漂移 | 改写为现状,退役 D1-D3 计划段 |

## 5. 逐篇速览(38 篇 · 处置分类)

**A 系统总览(4)**:system-model⚠️(brain-mcp 路径+plan_commit 更名,06-19)· capability-map⚠️(roster 33→36、K1 冲突,06-27)· system-topology✅轻(doctor.sh→.py,07-03)· control-plane⚠️重(路径全失效+符号更名,06-20 最旧)
**C team 核心(6)**:team-layout🔴(前提全假=重复链根,07-01)· team-meta-model✅(最健康,07-03)· resource-model✅(canon 准,唯§9 表失效,06-30)· team-paradigm🔴(重复×漂移双灾,06-30)· team-core-protocol⚠️(materialize 子路径,07-03)· team-roster⚠️(§维度一全旧,06-21 最旧)
**D team 扩展(5)**:capability-materialization🧟· flat-artifact-kinds✅(样板,唯§11 旧尾巴,07-03)· team-builder-agent🧟· team-ops-glue🧟· team-suggestions✅轻(06-23)
**E 信息交互(5)**:info-interaction⚠️(connectors 空壳)· inbound⚠️(路径+recall_inbound"退役"不实)· gateway✅(最健康)· officer🔴(漂移最重:路径+labels+bind+字段名四重)· content-intel⚠️(evolve 角色错+缺 canon_ref)
**F 平台学习(5)**:platform-projection🔴(漂移最重,06-21)· l2-platforms⚠️(唯一硬锚消失)· dify-integration⚠️(K2 冲突,draft)· learning-loop✅(canon,唯 exec-plan 死链)· learning-lines✅(最干净)
**G 安装遥测(7)**:install-architecture⚠️(计划已兑现但语气/路径未转,07-02)· per-project-home⚠️(纯路径漂移,06-22)· idp-standards-layer✅(17/18,07-04)· usage-telemetry✅(零漂移,07-03)· core-field-alignment🧟· team-portal-ui⚠️(K3 冲突,draft)· rnd-team-buildout🧟
**B 执行交互命令(6)**:execution-model⚠️(bridge.py 路径+行漂+缺失 doc `oc-cc-bridge-mechanism-choice.md`,06-15 最旧)· card-sources⚠️(plan_commit→team_commit,06-16)· command-surface⚠️(§8"防漂移证据"段整段失效+K4 命令数冲突,06-22)· interaction-alignment⚠️(路径漂但符号命中率最高,K5 激活判据冲突+team_api 已拆,06-18)· onboarding⚠️(07-04 最新却漏 team 目录+oc-init.sh 自指死路径,--refresh/--fresh 混用)· workflow✅(唯一未受两轮重构波及,纯行号腐烂+20~60,符号全在,最省力,06-18)

## 6. 建议试点顺序(供第三步)

1. **学习域 2 篇**(F:learning-loop/lines)——小、canon 关系已对、漂移轻,走完整手术流程校准 agent 质量;
2. **僵尸退役 2 篇**(core-field-alignment、rnd-team-buildout)——纯删除+收割,验证退役死门;
3. **team 重灾区**(C:先修根 team-layout,再连锁 paradigm 降指针)——最难,放校准之后;
4. 其余路径漂移批量刷新(可脚本辅助:统一 sed 映射表 §1);**workflow.md 是最省力样本**(纯行号腐烂,符号全在)。
5. 补或删缺失文件 `docs/oc-cc-bridge-mechanism-choice.md`(execution-model 引 2 次的死链)。
6. 消解 5 处口径冲突(§2,需你拍板)——这几处不能机械修,是内容矛盾。

**顺带机制改进(供考虑)**:onboarding 案例证明 `check_doc_drift` 有洞(只查文档↔代码引用死人,不查跨目录路径锚点是否搬家)。可扩一档:validator 抽 design 文档里的 `path/to/file` 锚点,校验文件存在——把这次审计的锚点验证做成常驻 CI(治本,防三个月后复发)。

## 7. 关联

- 上游:ADR 0057(生命周期/canon)· ADR 0061(工作面)· spec.md(本单元)
- 明细:七域原始报告在审计 agent 输出(git 历史/session);共性根因映射见 §1
