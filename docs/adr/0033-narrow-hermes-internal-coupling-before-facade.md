---
id: "0033"
title: "先收窄对 Hermes 内部接口的强耦合(消私有面 + 转公开 CLI),避不开的再用 facade + 契约测试兜底"
status: accepted
date: 2026-06-19
decision: "OC 的 glue 直连 ~38 个 Hermes 内部符号(hermes_cli.kanban_db/kanban_decompose/config + run_agent.AIAgent),且 Hermes 无任何 semver/稳定性/弃用契约。先做结构性降耦合(按杠杆排序):① 删 6 个私有 kanban_decompose 符号——OC 不在自己这边复刻原生路由,让原生经公开 decompose_task 拥有拆卡;② 把 run_agent.AIAgent 路径(reflux + 议事 ADR-0032)转成公开 CLI `hermes chat -p <profile> -q`(同时丢掉 _model_kwargs hack);③ config.load_config 改直接读 yaml;④ upstream 那 1 个 kanban_db 补丁。残留的 ~29 个【全公开命名、且事务/run-id 绑定必须进程内】kanban_db 函数,再收进一个 `hermes_native.py` 反腐层(import 站点 8→1)+ 一条契约 selftest(存在性 + 参数名 + claim→run-id→complete 事务冒烟 + `hermes chat` CLI 冒烟),挂 CI、bump pin 必跑、漂移即硬红。"
why: "Hermes 不暴露任何稳定公开 API 覆盖 kanban/decompose/profile 调用:CLI 的 stdout 无格式契约、:8642 /v1/* 耦合内部默认值(reflux v1 已因此被判锁死、README 明令别绕)、hermes mcp serve 只给 10 个 messaging 工具。所以『公开 API ≠ 自动更稳』——把 Python 签名耦合换成无契约的 stdout/HTTP 默认值,只是把强契约换成更难测的弱契约。正确判据=依赖『最稳 + 最可契约测试 + 最集中』的面,逐簇判断:profile 调用→公开 CLI 确实更稳(且 CLI 自己解析 profile 配置,免 hack);kanban 事务→契约测试过的进程内 import 反而比解析 CLI 文本更安全,留进程内收进 facade。先消除最脆的(6 私有 decompose)和最新最承重的(AIAgent),把敞口缩到最稳的核,再上 facade + 契约测试,比直接给 38 个符号兜底更省、更对。深耦合 Hermes 不违背『不锁死』——使命的可换层是手(L2),脑(L1)是 OC 自有 fork、完全掌控,耦合是架构代价非供应商锁定;但必须焊牢。"
design_refs: ["interfaces"]
deciders: [founder, architect]
tags: [architecture, coupling, anti-corruption-layer, hermes-internal-api, build-vs-buy, contract-test, glue-only, fragility]
project: "one-creator"
depends_on: ["0016", "0029"]
related_to: ["0021", "0032", "0031"]
agent: architect
model: claude-opus-4-8
session: "2026-06-19 Hermes 内部接口耦合脆弱性评估 + 降耦合策略"
trigger: "创始人:直连 Hermes 内部接口(AIAgent + brain-mcp L3 原生面)是否特别脆弱、升级即 bug?这是系统最大漏洞,要评估并先降耦合再兜底"
---

# 0033. 先收窄对 Hermes 内部接口的强耦合

> **一句话(Y-statement)**:在"OC 的 glue 直连 ~38 个无稳定契约的 Hermes 内部符号、且 bump pin 时大面积断裂会在运行时而非 CI 静默暴露"的背景下,面对"怎么降低这个强耦合"的问题,我们决定**先做结构性降耦合(消私有面 + 转公开 CLI + 直读 yaml + upstream 补丁),把敞口缩到最稳的核(~29 个公开命名、事务绑定的 kanban_db 函数),再用一个反腐层 facade + 契约测试兜底**,放弃"无脑把所有内部 import 转成 CLI/HTTP 公开面"(因其 stdout/默认值同样无契约、更难测),以达成**最脆的两簇物理消除 + blast radius 8 文件→1 + 静默运行时断裂→bump pin 时 CI 硬红**,接受**保留对自有 fork 脑的进程内深耦合(架构代价,非锁定)**。

## 为什么 / 取舍

**事实**(2026-06-19 调研,见 session):OC glue 直连 ~38 个 Hermes 内部符号,无一是官方公开 API;Hermes 无 semver/稳定性/弃用政策;其中 11 个下划线私有,最承重的 `run_agent.AIAgent` 路径(reflux + 议事)最新、零契约。bump pin 时只有 4 个路由符号有逐字契约测试,其余 ~34 个只在调用到那行才暴露断裂,补丁失败只 warning 不 fail。

**关键判据(反直觉):公开 API ≠ 自动更稳。**

| 候选"公开面" | 是否更稳 | 为什么 |
|---|---|---|
| `hermes kanban` CLI(stdout) | ❌ 不更稳 | 输出格式无契约、更难 contract-test、还慢;`build_worker_context` 根本无 CLI |
| `:8642 /v1/*` HTTP | ❌ 更糟 | 耦合 `api_server.py` 内部默认值;reflux v1 已因此被判"重造轮子+锁死",README 明令别绕 |
| `hermes mcp serve` | ❌ 不够 | 只暴露 10 个 messaging 工具,不含 kanban |
| `hermes chat -p <profile> -q`(profile 调用) | ✅ **更稳** | 公开 CLI;且 CLI 自己完整解析 profile 配置 → 免 `_model_kwargs` hack |
| 契约测试过的进程内 kanban_db import | ✅ **可接受** | 强类型签名可 contract-test;事务/run-id 语义 CLI 给不了 |

→ 目标不是"最大化公开 API 用量",是**依赖最稳 + 最可契约测试 + 最集中的面,逐簇判断**。

**逐簇降耦合(按杠杆排序,做在 facade/契约测试之前):**

1. **消除 6 个私有 `kanban_decompose` 符号**(最脆,下划线=可无预警改):它们只为在 OC 侧**复刻**原生路由 prompt。按 `card-sources.md`,源① 落卡本就由原生 `decompose_task`(公开)拥有、源② 由 CC Opus 自拆——**复刻层可删**,贴合 ADR-0016 原生对齐。`selftest_routing` 逐字比对随之退役(它本就在给一个该删的耦合兜底)。
2. **AIAgent → 公开 CLI `hermes chat -p`**:`run_agent.AIAgent` 最新最承重(reflux + ADR-0032 议事),且 `_model_kwargs()` 是"裸 AIAgent 不解析 profile 配置"的脆弱补丁。转 CLI subprocess 后用公开面 + CLI 自解析 profile + 丢 hack。**待核实** `hermes chat` 的 `-p/-q/--skip-memory` flag。
3. **config.load_config → 直读 yaml**(reflux-reflect 已这么干),消 1 个。
4. **那 1 个 kanban_db 补丁**(`_default_spawn`/`_handoff_worker_argv`,handoff worker):**留作本地 tracked patch**
   (`hermes-patches/0001`,钉上游 + 重克隆 `git apply`)。upstream PR **可选、不阻塞**——它设计上 no-op-unless-configured、
   随时可提;merged 后才谈得上删 patch。契约门已把其符号纳入(没打即红),所以本地保留也不会静默漏。

**残留 ≈ 29 个全公开命名的 kanban_db 函数**(读 + 事务,事务/run-id 绑定**必须**进程内)——最脆的 6 私有 + 最新的 AIAgent 已物理消除。这才轮到兜底件。

## 后果

- **正**:依赖面 ~38→~29 且全公开命名;最脆两簇(私有 decompose / AIAgent)物理消除;耦合从架构债收敛为"一个 facade 后、有契约测试、bump pin 时硬红"。
- **兜底件(做在降耦合之后)**:
  - **`hermes_native.py` 反腐层(anti-corruption layer)**:`kanban_db` 现散在 5 文件(kanban_tools/plan_tools/bridge/housekeeping/workflow)→ 收进 1 个 facade,import 站点 8→1。瘦的是 **blast radius 不是符号数**——上游一改只修这一个文件。routing.py 的 `_native()` 是其雏形。
  - **契约 selftest**:断言 ~29 函数存在 + 参数名 + `claim→run-id 守卫→complete` 事务行为冒烟 + 一条 `hermes chat -p test -q ping` CLI 冒烟(给第 2 条新公开依赖兜底);挂 CI、bump pin 必跑、漂移即 exit(1) 硬红;补丁失败也改硬 fail。
- **负 / 接受**:保留对 fork 脑的进程内深耦合(`kanban_db` 事务面)——这是"OC=Hermes 上一层薄 glue"的架构代价,且脑是自有 fork(非供应商锁定);用 facade + 契约测试把它焊牢,而非消除。
- **不变量**:① 外部手(CC/Codex)永不直连 Hermes 内部,只经 brain-mcp(已然);② 所有 `kanban_db` 进程内调用经 `hermes_native.py` 单门;③ profile 调用走公开 CLI 不走 `run_agent`;④ bump pin → 契约 selftest 必跑必绿才提交。
- **执行顺序**:本 ADR 的降耦合(第 1–4 条)先行;facade(#3)+ 契约测试(#1)兜底其后;ADR-0032 讨论机制(`team_discuss`)即第 2 条转换的首个消费者(`oc-discuss.py` 一开始就走 `hermes chat -p`,不 import AIAgent)。
- 改了设计章节(=`design_refs`):accept 时在 `docs/design/2-interfaces/interfaces.md` 补"对 Hermes 内部面的耦合边界 + 反腐层"节;或新建 `docs/design/hermes-coupling.md`。

## Verification — ✅ 已落地验证(2026-06-19,Phase A–E + 契约门)

- ✅ **`hermes chat` flag 核实**(实测 codex 侧 + 容器 hermes 0.x):支持 `-q <prompt>` + `-Q`(quiet/programmatic)
  + `--max-turns`;profile 经顶层 `-p <role>` 或 `HERMES_HOME` 选定 → 步② reflux + ADR-0032 议事原语地基成立。
- ✅ **降耦合后重数**:依赖 `kanban_db` 面 = 24 函数 + 2 patch 符号(≤30 ✓);`kanban_decompose` 私有 import = 0
  (步①删,routing.py/score_native.py 清);`run_agent`/`AIAgent` import = 0(步②转公开 CLI `hermes chat`);
  `config.load_config` import = 0(步③直读 yaml)。所有 `kanban_db`(含私有 `_append_event`)收进反腐层
  `brain-mcp/hermes_native.py` **单门**(production import 站点 5→1);残留 1 个 patch(步④ = 留作本地 patch,契约门已兜底;upstream PR 可选、不阻塞)。
- ✅ **契约 selftest 双档**(`brain-mcp/selftest_hermes_contract.py`,进 run-selftests + CI):vendor 在场跑全集
  (签名 + claim→run-id 守卫→complete 事务冒烟 + `hermes chat` CLI flag);裸 CI 跑静态子集(单门 + 去脆耦合不变量)。
  **实测漂移门有效**:故意要求一个被 rename 的参数 → exit(1) 红。补丁失败也硬 fail(PATCH_SYMBOLS 缺即红)。
- 现状设计落 `docs/design/2-interfaces/interfaces.md`「对 Hermes 内部面的耦合边界 + 反腐层」节(本 ADR `design_refs`)。

> 注:**accepted(2026-06-19 落地)**。耦合边界**现在**怎么设计看 `docs/design/`;本文是决策档案,过期会被加历史 banner。
