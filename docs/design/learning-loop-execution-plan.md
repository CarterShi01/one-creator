---
doc: design
title: "学习环可观测性 — 执行计划(ADR 0056;修通 → 装表 → 周报+心跳 → 借力收尾)"
adrs: ["0056", "0021", "0053", "0055"]
last_reconciled: "2026-07-03"
---

# 学习环可观测性 — 执行计划

> 模型/结论见 [`learning-loop.md`](learning-loop.md) §观测与度量;决策档 ADR 0056。
> 本文只管"怎么落、什么顺序、验收是什么"。做完一步删一步,全部做完本文整体退役(历史在 git)。

## 排期硬约束(与 ADR 0055 的关系)

- ✅ **已满足**:ADR 0055 已合入 master(merge 3f8e90f),Phase 1–3 代码基于其后实施(2026-07-03)。
- **一切 import 经唯一公共门**:`from materialize import api` → `api.usage.record(...)` / `api.paths`。
  绝不 sys.path 深捅 `resolve/`、`state/`。
- Phase 0(live 修通)与 0055 正交,归属仍待定(见拍板记录)。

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

## Phase 1 — 装表 ✅ 已落地(2026-07-03)

| # | 事 | 落点(实际) | 状态 |
|---|---|---|---|
| 1.1 | 五埋点:`learn_deposit`(reflux.deposit)· `reflect_run`(reflect 编排器,成/败 outcome 都记;空队列也记 ok=心跳可判活)· `skill_candidate`(_record_candidates)· `skill_promoted`(learn-skill 单点,outcome=来源 session/candidate/reverse-import,/learn 与搬运两路都经它)· `skill_activated` 已有(CC otel) | `brain-mcp/bridge/sourcing/{reflux,oc-reflux-reflect,learn-skill}.py`,经 `api.usage.record`,全 fail-safe | ✅ selftest_reflux 18/18 |
| 1.2 | 读端 kind 过滤:`usage_counts` 默认排除 `FUNNEL_KINDS`(消费者零改动防污染)+ `kinds=` 白名单 + 新 `read_events(since_ts/kinds)`;`OC_USAGE_LEDGER` env 隔离口(e2e/沙箱防污染真账本) | `materialize/state/oc_usage.py`(经 api 门暴露) | ✅ selftest 全绿 |
| 1.3 | 脑侧激活 adapter:扫 base+各 `profiles/<role>/skills/.usage.json`(原生用量边车),(use+view) delta 镜像成 `kind=skill, hand=hermes`;`usage_entries()` 供周报复用 | `team/team-ops/usage/hermes_usage_scrape.py` | ✅ selftest 全绿;live 首扫待部署 |

## Phase 2 — 周报 + 心跳 ✅ 代码落地(2026-07-03;注册=live 运维)

| # | 事 | 落点(实际) | 状态 |
|---|---|---|---|
| 2.1 | `learning_report.py`:漏斗(按 role/project)+ 复利榜(北极星=30 天激活率;零激活点名)+ curator 代谢(state/pinned)+ 健康(reflect 最近成功、pending 最老年龄、备份 commit 年龄);默认打印,`--deliver` 投递 | `team/team-ops/learning_report.py`(与 checkup 同级;measure/ 目录不存在,原计划位置修正) | ✅ selftest 全绿 + live 只读冒烟(准确点名当前三病灶) |
| 2.2 | 投递:写 `<notebook>/reports/learning-weekly-*.md` + `lark_notify` 摘要;周 cron 命令已写脚本头(先 hermes_usage_scrape 再 report --deliver) | 复用 `brain-mcp/bridge/housekeeping/lark_notify.py` | ✅ 代码;🔲 cron 注册(live,随 Phase 0) |
| 2.3 | 心跳 `learning-heartbeat.sh`:日检三年龄(备份 commit >1h / pending 最老 >8d / 账本 `reflect_run` >8d),超限 lark 告警;`OC_HB_DRY=1` 干跑;crontab 行在脚本头 | `scripts/learning-heartbeat.sh`(宿主件) | ✅ 双向干跑验证(live 三连告警/健康 home OK);🔲 宿主 crontab 注册(创始人已 opt-in) |

## Phase 3 — 借力收尾 ✅ 代码落地(2026-07-03)

| # | 事 | 状态 |
|---|---|---|
| 3.1 | promote 审批面使用证据:portal 候选带 `usage` 字段(读所在 skills 树原生 .usage.json 的 use+view;无数据=null) | ✅ gen-portal-view + .gen 重生成;e2e LN07 过 |
| 3.2 | curator 状态入报(周报代谢段);**确认 `curator.enabled` 且真在跑**(挂 gateway ticker,受 Phase 0 排障影响) | ✅ 入报;🔲 live 确认(随 Phase 0) |
| 3.3 | reflect 脚本单源部署:install-team.sh 每次刷 `$HERMES_HOME/scripts/oc-reflux-reflect.py`(源=repo;live 副本已实测漂移过一次,引用中间态 materialize/model 路径) | ✅ 焊进 install-team.sh;🔲 live 跑一次 install 生效 |
| 3.4 | e2e `learn-lines.sh` 补漏斗断言(LN01 promote 事件 / LN03 搬运事件,OC_USAGE_LEDGER 隔离) | ✅ LN01/LN03/LN07 全过 |
| 3.5 | 文档同步:learning-loop.md §观测与度量 · learning-lines.md 路径止血 · 本计划状态更新 | ✅ check_doc_drift 绿 |

## 剩余待办(全部 live 运维,等 Phase 0 归属定夺后一并做)

1. Phase 0.1–0.3:cron 调度器排障 + 清 39 条积压 reflect + 修 wf-resume-watch 路径 bug。
2. 注册两条 cron:周报(hermes cron,周一)+ 心跳(宿主 crontab,每日)。
3. live 跑一次 install-team(单源刷新 reflect 部署副本)+ hermes_usage_scrape 首扫。
4. 确认 curator.enabled 真在跑;飞书收到第一份真周报(端到端验收)。

## 度量定义(周报口径)

- **北极星**:近 30 天内被激活(CC otel 或脑侧 adapter 任一来源)的已 promote skill / 全部已 promote skill。
- 支撑:周 deposit 数(role/project 分布)· reflect 成功率(成功周/应跑周)· 候选→promote 转化率 · pending 队列最老年龄。
