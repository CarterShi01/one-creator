---
id: "0061"
title: "records 第二平面:工作面(workdocs)—— 两面一协议 + 文种注册表 + per-division 文种包 + miner 机制推广到 records/reference"
status: proposed
date: 2026-07-04
decision: "给 records 标准加第二平面「工作面」,治『长程任务多 session/多手/多角色协作时,卡间瞬时信息(handoff summary)装不下任务的权威状态』:①分界线=文档描述「系统的状态」(知识面,存量)还是「一次改变的状态」(工作面,流量);判据一句话=任务结束后这份文档还成立还被引用吗;0057 审计抓到的『5 篇 done 执行计划赖在 design/』即工作文种无户口寄生知识面的实证。②工作面住 <project>/docs/work/<卡号-slug>/{spec,plan,tasks,report-*}.md;卡=控制面只带 artifact 指针,文档=载荷;生命周期 draft→approved→in-progress→done→integrated,退役必经积分边(残余收割:决策→ADR、现状变化→design 章节、教训→/learn、活 TODO→docs/TODO.md),integrated 后滞留 work/ 即 CI 红。③不加第二个一级目录:workdocs 是 records 标准的平面不是兄弟标准——两面共享机器(frontmatter 语法/validator/install/CI/索引生成),不同的只是文种数据和生命周期矩阵;平面=kind 的派生属性,活在 schema 枚举里不配目录;records 名不动(ISO 15489 里工作底稿同是 record)。④genres.yaml 文种注册表=文种自身的出生控制:声明 plane/模板/schema 指针/默认 owner 角色/division/external(对外文档过硬门);validator 三条机检=文种在册、owner↔roster bind 一致、work 文档 genre 合法。⑤文档↔团队按三层切:协议层(一个,永不随团队增长)/文种层(per-division 文种包=纯数据,摩擦驱动升格,同 skill 升格纪律)/绑定层(住 roster):知识面六文种普适不随职能增长(法务的决策也是 ADR),职能多样性落工作面 report 族;绑定三档=records-protocol 读面纪律 skill@tier:0 共享货架(全员零绑定)+ division 文种包走 selector 组级 binding + 文种 owner 个体绑 write-* skill,O(文种) 条绑定而非 O(role×文种)。⑥借用=形状进数据、拒绝引擎:模板 vendor 自 spec-kit(spec/plan/tasks,GitHub 官方多手支持)+ BMAD story 上下文内嵌契约(tasks 条目内嵌执行者所需上下文切片,治传话失真)+ deanpeters prd-development(write-prd 蓝本,idp-standards-layer §9 对账已钦定);两家的工作流引擎(spec-kit CLI/slash、BMAD persona 编排)明确拒绝——撞 team/kanban/Hermes 编排 moat;上游连接经 idp-standards/records/reference/ 照抄 team/reference 的 miner 机制(sources.yaml 注册表+submodule 镜像+learn-from-<id> miner skill+sync-source.sh),不再发明 drift-check;双面源(BMAD)物理镜像一份、逻辑登记分治。⑦劳动层进 team/core:新增 write-prd/write-spec/write-plan/write-tasks/write-report + records-protocol(tier:0)+ learn-from-spec-kit/learn-from-bmad;write-design-doc/write-adr-from-decision 不动。⑧install-records 一次装两面并纳入 oc-init 关键路径(顺修 CI 模板引用了 selftest_doc_lifecycle.py/gen-design-index.py 但 install 漏拷的分发 bug)。工作面出生阈值:预估多 session 或多角色接力的卡必开 work dir,单 session 小卡豁免(只用卡内 handoff)。⑨分级底座与可达性协调(治『OC 不要求项目上 git』与『文档五性质靠 git』的冲突):五性质拆分级底座=T0 裸目录(持久/可寻址/模型无关)→T1 本地 git(+可版本化/可 diff/可审历史;免费/离线/无托管)→T2 git+remote(+跨机,兑现 cc-codex 铁律『跨机介质=git』);**文档标准地板=T1**——积分边『退役删除,历史在 git』本身依赖 git,T0 上退役=永久丢失且误覆盖无 undo;oc-init 惰性确保 `git init`(与建锚/registry 同一动词)。substrate 从事实推导(.git/remote 有无)入项目 registry(hermes-home/projects/<slug>/project.yaml,已有 local_workdir/remote 字段)成可机检声明,doctor 校验声明↔现实漂移;**派发可达性硬门**(确定性规则非 LLM,挂 dispatcher 现有缝):手的机器×项目 substrate——同机多手 T1 路径共享放行,跨机协作⇒T2,远端手+无 remote=拒派并说明;enforcement 分级不依赖 GitHub:手侧 skill 写完就地跑 validator(repo 相对路径零网络)+ 脑侧 sweep 兜底(借 0059 单采集模式,doctor/checkup 扫 registry 全部本机项目跑各 repo 内 validator),GitHub CI 仅为 T2 加强层;远端手回写通道(受限 push 工作分支 / 产物经卡回传)按项目入 registry 声明,派发门一并查。"
why: "第一性:长程任务的权威状态必须外置到所有参与者可读写、且比任何 session 长命的介质;同时满足持久/可寻址/可版本化/人可审/模型无关五性质的只有 git 里的结构化文档。业界重度收敛佐证:MetaGPT 奠基论点=角色间经结构化文档交接而非对话(防传话游戏逐跳失真);2025-26 SDD 浪潮(spec-kit/BMAD/OpenSpec/Kiro)把 spec/plan/tasks 文档链立为事实标准;生产复盘=活下来的多 agent 协作都用 phase gates+shared artifacts 约束。OC 侧实证:0057 审计的 5 篇 done 执行计划赖在 design/=工作文种在实践中早已存在只是无户口;卡 handoff summary(build_worker_context 一句话交接)装不下 spec 级载荷。异步多 agent 共改同一工件是业界未解难题→不解决而绕开:每文种单写者(owner 字段+roster bind 对齐,机检)。角色对齐不按 role 按职能=ISO 15489 记录管理分类法(部门会重组、职能不会);per-division 扩展包形状=BMAD expansion packs/Backstage scaffolder 先例。"
prd_ref: []
design_refs: ["idp-standards-layer"]
deciders: [founder, architect]
consulted: [dev]
informed: [pm, qa]
tags: [architecture, docs, records, workdocs, spec-driven, idp-standards, team-binding, glue-only, lifecycle]
project: "one-creator"
agent: claude-code
model: claude-fable-5
session: "2026-07-04 创始人发起文档体系大升级设计对话:分界线→从零通盘设计→role×doc 三层切→借用机制对齐 miner→目录定稿"
trigger: "创始人定文档为 agent 时代最重要的事(文档=上下文本身);复杂 team 多 session/多手长程协作依赖卡间传递不够,需成熟文档体系;要求 glue-only + 借影响力最大的上游"
supersedes: null
superseded_by: null
depends_on: ["0057", "0049", "0026", "0052", "0034", "0051"]
related_to: ["0022", "0027", "0036", "0046", "0058", "0059"]
kanban: ""
---

# 0061. records 工作面(两面一协议)

> **一句话(Y-statement)**:在"知识面治理已一流(0022→0057:status/canon/生成索引/CI)但工作文种无户口
> (done 计划寄生 design/、卡间 handoff 装不下载荷、多 session/多手长程协作无持久权威状态)"的背景下,
> 面对"工作面独立成第二标准模块 / 整体采纳 spec-kit 或 BMAD / 继续只靠卡间传递 / 文种 per-role"等路,
> 我们决定**给 records 标准加第二平面(两面一协议)**:同一台生命周期机器换第二个刀头
> (work 面 status 矩阵 + 积分边收割 + genres.yaml 出生控制 + 三档 roster 绑定 + miner 机制借上游模板),
> 以达成**卡=指针、文档=载荷,session 死而状态不死,任何手任何项目经 tier:0+install 生效,
> 可达性经 substrate 分级(地板 T1 本地 git)+ 派发硬门机检**,
> 接受**~10 个模板/1 注册表/1 schema/2 脚本的新维护面 + vendor 模板经 miner 有门吸收上游(不自动跟随)**的代价。
> **硬边界:知识面六文种与 0057 机制零改动;两家上游的工作流引擎不引入。**

## 为什么 / 取舍

| 选项 | 为什么不 |
|---|---|
| A(选中)两面一协议:records 内加工作面 | — |
| B 工作面独立成 `idp-standards/workdocs/` 兄弟标准 | 两面共享的是机器(validator/install/CI/索引),按平面切目录=一台机器劈两半,全要双份或互相 import |
| C 整体采纳 spec-kit 或 BMAD | 两家主体都是工作流引擎(CLI/slash、persona 编排),撞 team/kanban/Hermes moat;为 ~10 个模板引一整套编排=真锁死;没有任何上游 own「agent 公司的文档治理」这个问题 |
| D 不立标准,继续卡间 handoff | 载荷装不下(一句话 summary vs spec);session 边界丢状态;0057 审计已实证工作文种在野蛮生长 |
| E 文种 per-role 对齐 | O(role×文种) 爆炸;ISO 15489:按业务职能分类不按部门(部门重组、职能不变);知识面文种本就普适 |

**机制细节的单一真相源 = `docs/design/idp-standards-layer.md`(落地时新增工作面章节,本 ADR 只记决策与取舍)。** 要点索引:分界线与积分边(decision ①②)、目录组织(③,标准侧 genres.yaml/templates{knowledge,work}/schema/scripts;项目侧 docs/work/<卡号-slug>/)、文种注册表机检(④)、三层切与三档绑定(⑤)、借用与 miner 推广(⑥)、劳动层 skill 清单(⑦)、分发闭环(⑧)。

## 后果

- **好**:多 session/多手接力有了持久、可审、版本化的权威载荷;done 的工作文档无法永生(integrated 滞留即红);
  `prd_ref` 强制边倒逼 `docs/product/` 根出生(治"why 每 session 重新发明"的总根因);文档↔团队经绑定正交缝合
  (加 division=一行 selector+一个数据包,协议层零改动);上游漂移经 sources.yaml ref + sync-source 可见、经 miner skill 有门吸收。
- **代价**:新维护面=1 注册表+1 schema+~10 模板+2 脚本;vendor 模板断上游自动跟随(刻意:模板是承重 prompt,
  静默跟随危险,同 0046 入册评估门逻辑);work dir 出生阈值需人判断(多 session/多角色必开,小卡豁免)。
- **落地时再定的细节**:`validate_roster` 4e 的 provenance FK 靶扩到两个 sources.yaml 或双登记;
  BMAD 双面源 team 侧逻辑登记指向 records/reference 同一物理路径;工作面索引(gen-work-index)落项目侧 `docs/work/README.md`。

## Verification

- 机制:validator 对 work 面每条规则各有红绿例(status 矩阵越界 / genre 不在册 / owner↔bind 漂移 / integrated 滞留);
  gen-work-index 幂等 + 孤儿检测(卡已关文档还活→红);selftest 进 CI。
- 分发:install-records 装进 throwaway 项目端到端绿(两面 scaffold 齐 + CI 引用的脚本齐全=顺带回归 0057 分发 bug);
  oc-init 接入新项目后 docs/work/ 即可用,且无 .git 项目被惰性 `git init`(T1 地板)。
- 可达性:派发门红绿例(远端手+无 remote 项目=拒派;同机手+T1=放行);registry substrate 与事实(.git/remote)
  漂移被 doctor 抓红;脑侧 sweep 对一个无 GitHub 的 T1 项目真跑出 validator 结果。
- 行为:第一张多 session 卡真跑通 spec→plan→tasks→report→integrated 收割全链;
  存量 37 篇设计文档重构的"合并计划"作为工作面第一批住户吃狗粮。
