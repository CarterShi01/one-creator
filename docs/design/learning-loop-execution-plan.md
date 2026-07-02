---
doc: design
title: "学习环可观测性 — 执行计划(ADR 0056;修通 → 装表 → 周报+心跳 → 借力收尾)"
# 注:本计划还依赖 ADR 0055(在 feat/adr-0055-install-plane 分支,尚未入 master);合入后把 "0055" 补回本列表
adrs: ["0056", "0021", "0053"]
last_reconciled: "2026-07-02"
---

# 学习环可观测性 — 执行计划

> 模型/结论见 [`learning-loop.md`](learning-loop.md) §观测与度量;决策档 ADR 0056。
> 本文只管"怎么落、什么顺序、验收是什么"。做完一步删一步,全部做完本文整体退役(历史在 git)。

## 排期硬约束(与 ADR 0055 的关系)

- **Phase 1–3 的代码等 `feat/adr-0055-install-plane` 合入 master 后动工**(或直接基于该分支开工)。
  理由:本计划要改的文件(`oc-reflux-reflect.py`/`promote-learned.py`/`checkup.py`/`otel_ingest.py`/
  `gateway_scrape.py`/`resource_pk.py`/`gen-portal-view.py`)全在 0055 阶段1/2 的 rewiring 名单上,
  且 `oc_usage`/`oc_paths` 已迁 `materialize/state/`。
- **一切 import 经唯一公共门**:`from materialize import api` → `api.usage.record(...)` / `api.paths`。
  绝不 sys.path 深捅 `resolve/`、`state/`。
- Phase 0(live 修通)与 0055 正交,可即刻做。

## 创始人拍板记录(2026-07-02)

- ✅ 总体设计同意(修通/装表/周报/心跳/借原生)。
- ✅ 清积压的一次性 reflect(LLM 成本)opt-in。
- ✅ 心跳落宿主 crontab(系统外依赖,刻意)。
- ✅ 周报投递 = notebook + 飞书(lark_notify)。
- ⏸ **待定**:Phase 0 live 排障在主窗 session 还是本 session 做(live 容器与主目录 worktree 由主窗占用中)。

## Phase 0 — 修通(运维前置;部分动 live,须按上面待定项归属)

| # | 事 | 验收 |
|---|---|---|
| 0.1 | 排障:原生 cron 调度器为何 2026-06-23 起停摆(伴生线索:dispatcher "ready 非空 0 worker" 警告;`wf-resume-watch` 报 per-profile 脚本路径 Script not found) | `hermes cron list` 各任务恢复正常 last-run;备份 commit 恢复每 10 分钟节奏 |
| 0.2 | 一次性 reflect 清 39 条积压(已 opt-in) | `memories/.reflux/shipped/` 出新档;pending.md 清空;新候选进 `.oc-candidates.json` |
| 0.3 | 顺手修 `wf-resume-watch` 的脚本路径注册 bug | 该任务 last-run 无 error |

## Phase 1 — 装表(~150 行 + selftest)

| # | 事 | 落点 | 验收 |
|---|---|---|---|
| 1.1 | 五埋点:`learn_deposit`(reflux.deposit)· `reflect_run`(reflect 编排器,成/败 outcome 都记)· `skill_candidate`(_record_candidates)· `skill_promoted`(promote-learned + learn-skill 区分 from=candidate/session)· `skill_activated` 已有(CC otel) | `brain-mcp/bridge/sourcing/*` 各 +1~3 行,经 `api.usage.record` | 每类事件在 `resource-usage.jsonl` 可见,metadata-only |
| 1.2 | 读端 kind 过滤:`usage_counts(kinds=...)`,`resource_pk`/checkup 排除学习事件 | `materialize/state/oc_usage.py`(经 api 门暴露) | 学习事件不再可能污染资源 popularity;selftest 断言 |
| 1.3 | 脑侧激活 adapter:扫 `profiles/<role>/skills/.usage.json`,delta 镜像成 `kind=skill, hand=hermes` 事件(样式照 `gateway_scrape.py` 的 side-state) | `team/team-ops/usage/hermes_usage_scrape.py`(新,~50 行) | 在某 profile 手动 `skill_view` 一次 → 账本出现对应事件 |

## Phase 2 — 周报 + 心跳(~180 行)

| # | 事 | 落点 | 验收 |
|---|---|---|---|
| 2.1 | `learning-report.py`:漏斗数(按 role/project)+ 复利榜(promote 后激活数;4 周零激活点名)+ curator 代谢(pinned/stale/archived)+ 健康(reflect 最近成功、pending 最老年龄、备份 commit 年龄);`--now` 可手跑 | `team/team-ops/measure/` | 手跑产出一份真周报 md |
| 2.2 | 投递:写 notebook + `lark_notify`;挂周一 cron 族 | 复用 `brain-mcp/bridge/housekeeping/lark_notify.py` | 飞书收到第一份周报 |
| 2.3 | 心跳 `learning-heartbeat.sh`:日检三年龄(备份 commit >1h / pending 最老 >8d / 账本 `reflect_run` >8d),超限 lark 告警;**注册宿主 crontab**(零 LLM) | `scripts/`(宿主件) | 负验证:人为造超龄 → 收到告警 |

## Phase 3 — 借力收尾(~50 行 + 文档)

| # | 事 | 验收 |
|---|---|---|
| 3.1 | promote 审批面标注使用证据:候选条目带原生 `use_count`(portal 视图;落 0055 阶段2 后的 views 新位置) | portal.json 候选项带 usage 字段 |
| 3.2 | curator 状态确认与入报:确认 `curator.enabled` 且真在跑(它挂 gateway ticker,受 Phase 0 排障结果影响) | 周报代谢段有真数 |
| 3.3 | reflect 脚本单源部署:repo → hermes-home/scripts 的拷贝收进 `api.deploy(hermes)` applier(替代旧 install-team.sh 途径) | 双份漂移消除;deploy 后 diff 为空 |
| 3.4 | e2e `learn-lines.sh` 补漏斗断言(deposit→事件、promote→事件) | e2e 绿 |
| 3.5 | 文档已同步:`learning-loop.md`(本 PR 已更)、`learning-lines.md` 路径止血(本 PR 已更) | check_doc_drift 绿 |

## 度量定义(周报口径)

- **北极星**:近 30 天内被激活(CC otel 或脑侧 adapter 任一来源)的已 promote skill / 全部已 promote skill。
- 支撑:周 deposit 数(role/project 分布)· reflect 成功率(成功周/应跑周)· 候选→promote 转化率 · pending 队列最老年龄。
