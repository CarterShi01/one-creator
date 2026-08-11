---
doc: design
title: "学习回流 — reflux v2(记忆按项目共享 / skill 按职责私有)+ 学习漏斗观测(ADR 0056)"
canon: learning-loop
status: current
adrs: ["0113", "0112", "0098", "0021", "0005", "0024", "0056"]
last_reconciled: "2026-08-11"
---

# 学习回流

> 当前状态。嘴搬到手(CC)后,Hermes 的学习闭环(只被人↔Hermes 交互轮喂)会断粮;reflux 把手执行学到的东西回流回脑。
> 决策史:ADR 0021(学习面回流)、0005(记忆联邦:全局 + 每项目)。设计深挖:`docs/research/oc-1n-modeling/reflux-v2-design.md`。

## 两半,清楚切开

| 半 | 谁做 | 何时 | 落哪 | 共享性 |
|---|---|---|---|---|
| **记忆**(项目结论/事实) | `learn_deposit` 默认 destination=project-memory | 人/手明确上报 | Storage `project.memory`(scope=project),durable Git 备份/可移植 | 同项目所有角色可见 |
| **资料**(项目长文 / 通用 resource) | `learn_deposit(destination=project-doc|project-note|project-resource|resource)` | 人明确分流时 | Storage `project.docs/notes/resources` 或 `resource.common` | 项目内 / 跨项目 |
| **skill 自进化**(可复用做法/坑) | `brain-mcp/offline/sourcing/oc-reflux-reflect.py`(agent 容器,每周 cron) | 每周 | **该角色** profile 的 `skills/`(原生 `skill_manage`)| **不互通**(按职责) |

- 默认 `learn_deposit` 给每条带 `[slug][role]` 标签,供 reflect 按角色确定性分组;`role` = 卡的 assignee。
- 非 memory destination 不进 reflect 队列:写文档/资源不等于"炼成 skill"。
- reflect:在 Storage `provider.hermes.home/profiles/<role>` 的**每个角色 profile 下**跑 `hermes chat` → 让 Provider 用原生 `skill_manage`
  把该角色本周 procedural 学习沉淀成**该角色自己的 skill**,再登记为 `team_resource_draft(source=reflux_reflect)` 等人审。
- **USER.md / 用户模型谁都不碰**(语义错配:手干的≠你说的)。

## 诚实边界(批判)
- **设计层面已闭合**:端到端、无人值守、零 patch、记忆按项目共享 / skill 按职责私有。
- **运行层面已实证会静默断供**(2026-07-02 取证):原生 cron 调度器曾停摆,deposit 队列只进不出 10 天、39 条积压,同期旧 Provider Home 备份任务一并停——**"没学到东西"和"学习环坏了"外观完全一样**。现在 reflux 队列归 Storage `ledger.reflux`,durable Git 备份与 Provider cron 是两条独立通道;该事故仍是 ADR 0056 观测门的直接动因。
- **本质边界**:自进化 ⊆ deposit 纪律 —— 入口靠手**自愿**上交一句话结论;OC 不再装自定义提醒 hook,不自动深度蒸馏执行痕迹。
- promote 门当前只有安全 regex 否决;LLM 5 维质量门(ADR 0052)留 backlog,先用**使用证据**(见下节)+ 人审。

## 观测与度量 — 学习漏斗(ADR 0056)

> 北极星:**复利率 = promote 出去的 skill 在 30 天内被真实激活的比例。** 引擎(上两节)已建,本节给它装表:
> 漏斗账本 + 学习周报 + 独立心跳。全部骑现有件,零新模块;代码落点见下 ①-④
> (原 execution-plan 已按 0057 纪律退役删除,历史在 git)。

**① 漏斗账本(骑 ADR 0053 中性事件账本,经 `api.usage.record`,ADR 0055 唯一门)**:

```
learn_deposit → reflect_run → skill_candidate → skill_promoted → skill_activated
(reflux.deposit)  (reflect 编排器,     (_record_candidates)  (promote-learned +   (已有:CC 侧 otel_ingest;
                   成败 outcome 都记)                          learn-skill/Line A)   脑侧 = 下条 adapter)
```

- 事件仍是 metadata-only(`{name, kind, hand, outcome, ts}`);读端 `usage_counts()` 补按 `kind` 过滤,防学习事件混进资源 popularity。
- **脑侧激活 adapter** = 补齐 ADR 0053 层③ 的 Hermes 格子:扫各 `profiles/<role>/skills/.usage.json`(**原生**用量边车,`skill_view`/`skill_manage` 自动 bump),delta 镜像成 `kind=skill, hand=hermes` 事件(样式同 `gateway_scrape.py`)。

**② 学习周报**(`team/team-ops/learning_report.py`,周 cron,零前端):本周漏斗数(deposit 按 role/project、reflect 成败、新候选、promote 数)+ **复利榜**(已 promote skill 的激活数;零激活点名;北极星=30 天激活率)+ **代谢**(原生 curator 的 state/pinned 计数)+ **健康**(上次 reflect 成功时间、pending 最老条目年龄、备份 commit 年龄)。投递 = notebook(`reports/`)+ `lark_notify`(零 token)。

**③ 独立心跳**(宿主 crontab,~30 行零 LLM,**刻意在 Hermes/OC 调度体系之外**——看门狗不与被看的狗共用调度器):每日查三个年龄(备份 commit >1h / pending 最老 >8d / 账本最新 `reflect_run` >8d),超限 `lark_notify` 告警。

**④ 借原生"越用越聪明"的另一半**:候选区本来就是 `created_by:agent` 的 per-role skill → 日常保洁(stale 30d→archive 90d、pin、合并)**直接交原生 curator**,OC 只在周报晒它的状态;promote 审批面(portal/周报)给每个候选标注原生 `use_count` 作**使用证据**。

**Non-goals**:不写 USER.md(ADR 0021 红线)· 不上 Honcho(Grade 2)· 不建独立 dashboard(周报 md + 飞书 + portal 红点够)· 不自建 LLM 质量门(ADR 0052 留 backlog)· 不碰 materialize 内部(一切经 `api` 门)。

## 记忆分层(联邦,ADR 0005 / CLAUDE.md)
- **OC 全局**(Storage `memory.global`):跨项目高层事实 + **指针**,有界精选。Provider 原生 MEMORY/USER 是另一份私有记忆,不持续双向同步。
- **每项目**(Storage `project.memory`):短项目结论,reflux 默认落点。
- **每项目资料**(Storage `project.docs/notes/resources`):项目学习整理、资料、复盘。
- **共享 resource**(Storage `resource.common`):跨项目工具/API/会议/第三方资料,不进 team/。
- 冲突时项目层优先;**引用而不吞并**(大脑记忆 POINT 到 repo 的 ADR/设计文档,不复制)。详见 `docs/design/README.md` 四工件定位。
- **deposit 判据 / raw 不过界 / 注入频率⇄门槛**(手↔脑记忆边界的操作纪律,2026-07-04 定)——该段的
  canonical 在 [`learning-lines.md`](learning-lines.md) §记忆边界与档案纪律,此处不复述。

## 能力分层 — 项目域落 profile 轴,skill/MCP 随 profile(精化 ADR 0024)

> **演进说明**:ADR 0024 原把项目域设计成"skill/MCP/agents 三轴各自联邦";复盘后收敛为**单轴** —— **项目域只落 profile/角色,skill/MCP 是它的装备随它走**(skill/MCP 从不被独立派卡,只在 agent loop 内消费;派活/路由的颗粒是 profile)。脊柱框架见 [`system-model.md`](system-model.md)。ADR 0024 已补 2026-06-16 修订对齐。

- **单位 = profile/角色**:项目专属能力 = **roster 里打 `project: <slug>` 标签的角色**(+ 共享的全局角色);skill/MCP 挂角色下、随它进项目。**联邦,非每项目克隆整队**;skill 内容住共享 registry(`team/core/skills/`),roster 按 slug **分配**给角色(零重复)。
- **统一管理 + 部署(OC 全程不感知具体项目、不碰项目 repo)**:
  - 定义:`team/core/roster.yaml`(角色 + `project:` 标签)+ `team/core/roles/<role>.md`(SOUL),单一真相源。
  - `gen-profiles` → `install-team` → Storage `provider.hermes.home/profiles/<role>` = 真 Hermes profile(**chat 可选**)。
  - `team/materialize/compile/dispatch.sh cc --apply` **项目感知**:按活动 slug(`OC_PROJECT` 或 cwd 经 brain-mcp `slug_from_path`)部署 `{全局角色 ∪ project==活动slug 的角色}` 到**执行器** `~/.claude/agents/<role>.md`,**prune 掉别项目的角色**。远程 Codex 同套(`OC_CC_HOME` + git 契约)。
  - ✔ 首例:**ruthless-vc**(`project: idea-factory`,毒辣投资人)——进 idea-factory 才部署、别处自动 prune(`brain-mcp/tests/selftest_projector.py` 含此校验)。
- **区分两类(别再混)**:**OC 团队角色**(如 ruthless-vc:可复用、跨执行器)→ 归 OC 团队、投影到执行器;**随仓走、仓主自管的 skill**(如 idea-factory 的 `run-llm-batch` build 工具)→ 才住项目 repo 的 `.claude`。
- **不再做**:独立的"项目 scope skill/mcp"机制(原型 `oc-workspace-skills.py`/external_dirs **已删**);给 CC 另造脱离原生的管理器(违 glue-only)。
- **限爆炸**:角色只带被分配的 skill/MCP + projector 只部署该项目的角色 → 单个工作现场天然瘦;全局超集再大也不撑爆任何一次上下文。
- **scoping 边界(诚实)**:CC 执行器**严格 scoped**(按项目 prune);Hermes chat 的 profile 下拉**全局可见**(原生无按项目过滤,严格隐藏需改 webui,暂缓)。

## 关联
- ADR 0021(学习面回流回脑)· 0005(可插拔个人上下文 + 三层记忆联邦)· 0024(能力三面联邦分层 + scoping)。
