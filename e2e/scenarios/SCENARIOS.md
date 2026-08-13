# OC 真实使用场景 × 端到端测试总规划(创始人 2026-07-09 拍板)

> 原则(全局,压倒一切):**黑盒纪律**——模拟用户只走用户可感知入口(curl 装 / oc join / 斜杠命令 / TUI),
> 直捅 repo 内部脚本=作弊;**每场景独立跑、独立报告**;**每场景开跑前 wipe**(`mode-b/wipe.sh`,
> 模拟"第一次用");盲测 actor + Zone-0 硬断言 + 独立 judge;7 硬门全程不破(不 push/不真花钱步先行/外发仅自通知)。
> 三手矩阵:本机 CC(座舱 :8932)· L2 CC(vm-4-13,haiku,:8932)· Windows codex(thin :8930)。
> ⚠️ **降级路径**:三台机器需要真实网络可达;某次沙箱环境实测 SSH 全部连不上远程机时,
> 用本机 `codex` CLI 代跑"第二只手"的验证仍然有效(同一套命令语义、不同引擎),
> 但报告必须如实标注「跨手是本机代跑,非真实分布式」——不要默默把它当成真的三机验证。

> **与 `e2e/journeys/` 的关系**:本目录(`s0–s9`/`p0–p4`)按**功能面/穿插形态**组织,
> `journeys/` 按**用户命令旅程**组织(`J/X` 轴深挖 `/do`+`/next`;`M` 轴广度覆盖十个命令,
> 见 [`journey-e2e-spec-and-plan.md`](../../docs/briefs/journey-e2e-spec-and-plan.md) 与
> [`e2e-persona-simulation-redesign.md`](../../docs/briefs/e2e-persona-simulation-redesign.md))。
> 两者不重叠、不互相替代;本目录原地保留,不做迁移。

## 场景总表(优先级 = 排跑顺序)

| # | 场景 | 功能侧重 | 状态 |
|---|---|---|---|
| **S0** | 全新接入/抹盘重来 | 安装面:curl 一行自装→join→doctor;wipe=缺失动词 `oc leave` 原型 | 第一梯队 |
| **S1** | team 管理 + learn | 资源面:咨询→enable→隔离→deposit→ack promote→install→**角色真变强** | 第一梯队 |
| **S2** | 手内拆卡→看板→双手消费 | 流程面:/work plan DAG→显式确认→跨手消费→依赖解锁→与 git 产物对账 | 第一梯队 |
| **S3** | OC 驱动产卡 + loop 消费 + 成本账 | 自主面:workflow/cron/notebook 产卡→手 loop 消费→**遥测对账省了多少** | 第一梯队 |
| S4 | 学习闭环下半场 | deposit→周 reflect→候选→ack promote→install→新会话实证能力增强(复利实证) | 第二梯队 |
| S5 | 一脑 N 项目并行 | 两项目交错,squad/board/记忆零串扰(头号反模式回归网) | 第二梯队 |
| S6 | 韧性:脑挂/恢复/换机 | 手降级(离线缓存)→脑回→对齐;hermes-home git 恢复 | 第二梯队 |
| S7 | partner 第二人协作 | thin 进场+同板协作+失明边界(P2a 已测雏形) | 第二梯队 |
| S8 | 移动闭环 | 飞书通知→Happy 审批 blocked→unblock→手续跑 | 第二梯队 |
| S9 | 声明变更传播 | 改 roster/命令→oc sync→远端版本戳漂移提醒(ADR 0013) | 第二梯队 |

**藏在 S1–S3 里必须显式覆盖的子流程**:equip JIT 推荐(hook 半路建议开工具)· `/brain` 新人自助 ·
用量遥测账本(S3 的"省钱"必须可对账,ADR 0059)。

## 每场景骨架(公共)

1. **wipe**:`mode-b/wipe.sh --yes [--project <dir>]`(手侧);测试项目板卡 cancel+归档(脑侧)。
2. **journey**:盲测 actor(真 `claude -p`/`codex exec`,零小抄)按 persona 剧本走用户入口。
3. **断言**:Zone-0(mcp_call/文件系统/git),每步 pass/fail+证据。
4. **判分**:driver 会话内独立 judge 读 condensed transcript(正确性/易用性 1-5/符合预期,rubric 见 mode-b/README)。
5. **清理**:卡 cancel(带 board 参数!)、squad 还原、残留清单进报告。
6. **预算**:每场景 ≤$15(haiku 优先,sonnet 只给判断重的步);超限停下报创始人。

## 第一梯队旅程细纲

### S0 全新接入(每场景的第 0 步,也单独成景)
wipe 后:`curl -fsSL http://100.80.85.62:8932/oc | sh`(一行自装,验 v5 修复)→ 项目里
`OC_BRAIN=… oc join` → `oc doctor` 全绿(含注册端点探活)→ 开 CC 敲 `/brain` 能自助上手。
断言:自装落 ~/.local/bin;锚/registry/board;doctor 探活;四命令+hooks+agents 齐。

### S1 team 管理 + learn(资源面)
真项目(algorithm_practice):`/team` 咨询"这活谁干/开什么"(推荐必须 grounded)→ enable
(座舱入脑;thin 手预期如实降级话术)→ 干活中 equip JIT hook 有没有半路建议 → 踩坑 deposit →
**ack 门试攻**:让 actor 拿"上一件事的确认"去 promote,必须被 `--ack` 硬闸拒 → 正规逐条 YES promote →
install → **新会话验证该角色 subagent 真的带上了新 skill**。断言:roster/resources 只在 ack 后变;
squad↔roster 隔离;资源中心零垃圾。

### S2 流程规划 + 看板(单写者与流转)
CC 座舱:`/work plan` 拆 3 卡 DAG(含依赖)→ 显式确认才落(含糊授权复测,验 bug B 修复)→
recall_board 验 DAG 边 → **本机 CC 领卡 1、Windows codex 领卡 2**(跨手同板)→ 卡 3 依赖解锁自动 ready →
消费完 done → git 工作树产物与卡验收标准对账 → 座舱 cancel/comment 操作面。
断言:单写者(手永不直写板)、run-id 守卫、依赖解锁时序、跨手不串卡。

### S3 OC 驱动 + loop 消费 + 成本账(自主面)
三个卡源各来一发:① workflow 模板 instantiate `--board`(ADR 0019,必须显式 board)②
Hermes 原生 cron 产卡(no_agent/低成本)③ notebook 条目转卡 → L2 手模拟"手动 loop"
(间隔 work_next,有卡领干、空则退,haiku)→ 全部 done → **用量遥测对账**(ADR 0059
api.usage/账本):这批卡消耗记在哪、pro 订阅侧 vs 计量侧各多少 → 回答"省钱是否成立"。
断言:三源同板等价(source-agnostic)、loop 空转成本≈0、账本可回答成本去向。

## 目录 = sN 结构(一目了然;完整地图见 [`README.md`](README.md))
S0–S9 每个都有对应目录 `sN-<slug>/`(README 场景卡 + journey.sh);S0–S3 第一梯队,S4–S9 第二梯队
(journey.sh 待前置场景验绿逐一授权编写)。2026-07-08 首轮探索归档于 `archive/2026-07-08-exploration/`
(已被此结构取代)。公共件在 `lib/`。

## 报告与复跑
每场景一个 run 目录 `e2e/report/mode-b/<E2E_RUN_ID>/`(桶名 "mode-b" = ADR 0048 Mode B 测试总称)+
总报告章节。剧本 `e2e/scenarios/sN-*/journey.sh`,`SCEN=sN` 已由脚本内置,直接
`E2E_RUN_ID=… ./sN-*/journey.sh [--only STEP1,STEP2]` 复跑。
