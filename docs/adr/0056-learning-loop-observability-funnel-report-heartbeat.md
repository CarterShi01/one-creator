---
id: "0056"
title: "学习环可观测性:漏斗账本(经 api 门骑 oc_usage)+ 学习周报 + 宿主独立心跳 + 借原生 usage/curator"
status: superseded
date: 2026-07-02
decision: "给学习环(reflux v2,ADR 0021)装表而非重建:①五个漏斗事件(learn_deposit/reflect_run/skill_candidate/skill_promoted/skill_activated)全部经 materialize 唯一公共门 api.usage.record 落 ADR 0053 中性账本,读端补 kind 过滤;②补齐 0053 层③ Hermes 格子 = 读原生 profiles/<role>/skills/.usage.json 的 delta 镜像 adapter(脑侧 skill 激活真值);③每周学习周报(漏斗+复利榜+curator 代谢+健康),notebook + lark_notify 投递;④独立心跳落宿主 crontab(刻意在 Hermes/OC 调度体系之外),日检备份 commit/pending 队列/reflect_run 三个年龄,超限飞书告警;⑤候选区日常保洁交原生 curator,promote 审批面标注原生 use_count 使用证据。北极星指标 = promote 的 skill 30 天内被激活的比例。"
why: "OC 使命第一条'能力持续放大=复利积累'的引擎(学习环)是全系统唯一无度量的关键链路:deposit→候选→promote→被复用全程无账,候选 promote 后即删、历史不可恢复。2026-07-02 现场取证坐实风险:原生 cron 调度器 6-23 起停摆,39 条 deposit 积压 10 天无人察觉,连每 10 分钟的 hermes-home 备份 commit 都一并静默停——'没学到东西'与'学习环坏了'外观完全一样。同时 Hermes 原生'越用越聪明'的另一半(skill 用量边车 .usage.json、curator 生命周期治理)现成却从未被接,接上即闭合'promote 的 skill 有没有让你变强'这最后一环,几乎零新代码。"
design_refs: ["knowledge"]
deciders: [founder, architect]
consulted: [dev]
informed: [pm, qa, devops]
tags: [architecture, learning-loop, observability, usage-telemetry, curator, glue-only]
project: "one-creator"
agent: claude-code
model: claude-fable-5
session: "2026-07-02 OC 整体架构审查 → 学习环产品化设计(建议1)→ 创始人拍板"
trigger: "创始人采纳架构审查建议1(给学习闭环装转速表),要求复用 Hermes 原生越用越聪明能力;取证发现学习环 live 断供 10 天无人知晓"
supersedes: null
superseded_by: "0121"
depends_on: ["0021", "0053", "0055"]
related_to: ["0052", "0041", "0005"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0121](0121-learning-governance-and-core-system-schedule-ownership.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0056. 学习环可观测性(漏斗账本 + 周报 + 独立心跳 + 借原生 usage/curator)

> **一句话(Y-statement)**:在"学习环(reflux v2)管道已建但全链路零度量、且已实证会静默断供 10 天无人察觉"的背景下,
> 面对"重建学习管线 / 建独立 dashboard / 还是给现有引擎装表"的选择,我们决定**装表**:五个漏斗事件经 `api` 门
> (ADR 0055)落 ADR 0053 中性账本、补 Hermes 侧激活 adapter(读原生 `.usage.json`)、每周学习周报(notebook+飞书)、
> **心跳落宿主 crontab(唯一在 Hermes/OC 调度体系之外的件,刻意为之)**,候选保洁交原生 curator;
> 放弃独立 dashboard、现阶段的 LLM 质量门(ADR 0052 留 backlog)与 Honcho(Grade 2),
> 以达成**复利可测量(北极星=promote skill 30 天激活率)+ 断供当日可知 + 零新模块(~350 行薄 glue)**,
> 接受**埋点散在 5 个既有文件 + 周报有每周一次的低频 LLM/零 LLM 混合成本 + 宿主 crontab 一条系统外依赖**的代价。

## 为什么 / 取舍

**问题**:学习环 = 使命"复利"的引擎,但(2026-07-02 实测)①无任何漏斗计数(deposit/候选/promote/复用全无账,
`.oc-candidates.json` promote 即删);②断供不可见(原生 cron 停摆 10 天,`memories/.reflux/pending.md` 积压 39 条,
备份 commit 同停,零告警);③原生"用"的信号(`skills/.usage.json`)与"代谢"(curator)从未被消费,
"promote 的 skill 被用了没"无法回答。

**考虑过的选项**:

| 选项 | 为什么不 |
|---|---|
| A(选中)装表:账本+周报+独立心跳+借原生 | — |
| B 独立 dashboard(webui 新面板) | 违 glue-only;周报 md + 飞书 + 既有 portal 红点已覆盖消费场景;先证明有人看再谈面板 |
| C 现在就上 LLM 5 维质量门(ADR 0052) | promote 是低频人工门,先用使用证据+人审,便宜且诚实;门留 backlog |
| D 心跳挂 Hermes cron / brain-mcp housekeeping | 本次事故的直接教训:调度器自己死了,挂在它身上的看门狗一起死。心跳必须调度独立(宿主 crontab,ADR 0021 本就预留过此口子) |
| E 重建 sourcing 管线为单体服务 | 管道语义没坏,坏的是可见性;重建=推翻已实测的 reflux v2,高风险零增益 |

**关键复用决策(创始人本质诉求:复用 Hermes 越用越聪明)**:
- reflect 骑 `hermes chat` + `skill_manage`(v2 已对)不动;
- **新借**:① `skills/.usage.json`(原生 per-skill `use_count/view_count/last_activity/state`,`skill_view`/`skill_manage` 自动 bump)= 脑侧激活真值,50 行 delta adapter 即接;② curator(只治理 `created_by:agent` skill、stale 30d→archive 90d、从不硬删)= 候选区免费保洁,OC 只晒状态;
- **明确不借**:background_review 无公开投喂口(只从活会话 nudge 触发),不 hack;MemoryProvider/Honcho 留 Grade 2。

## 后果

- **好**:复利首次可测(北极星+漏斗四率);断供当日告警;promote 审批有使用证据;全部埋点/新脚本经 `api` 门,
  materialize 内部重排(ADR 0055 阶段2+)零感知。
- **代价**:宿主 crontab 一条系统外依赖(接受,刻意);账本新增 5 个 kind,读端聚合须 kind-aware(一次小改)。
- **实施顺序硬约束**:代码在 `feat/adr-0055-install-plane`(api 门)合入后动工;一切 import 走 `from materialize import api`;
  reflect 脚本向 hermes-home 的单源部署焊进部署入口(0055 后 = install-team.sh 的 bundle/部署原子刷新段;
  它日后若溶解进 `api.deploy()`,该步随之迁移);portal 使用证据落 views 现位置。
- **运维前置(非本 ADR 内容,已另行处置)**:live 原生 cron 调度器停摆的排障与 39 条积压的一次性 reflect 清欠。
- 改动的设计章节:`docs/design/7-selfcheck/learning.md` §观测与度量(同 PR 更新);实施步骤见
  `docs/design/learning-loop-execution-plan.md`。

## Verification

- 漏斗可查:一条命令(checkup 或周报脚本 `--now`)输出本周 deposit/reflect/候选/promote/激活五个数。
- 心跳负验证:人为把 pending 最老条目造成 >8d(或停备份 cron >1h)→ 飞书收到告警。
- 复利闭环:任一已 promote skill 在 CC(otel)或脑侧(.usage.json adapter)被激活后,周报复利榜计数 +1。
- 回归:`selftest_reflux` 等既有 selftest 全绿;e2e `learn-lines.sh` 补漏斗断言后过。
