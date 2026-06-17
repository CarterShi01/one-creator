---
id: "0021"
title: "学习面回流回脑:嘴在手上时,把记忆/skill/用户模型的喂养闭合回大脑(可移植),不让思维资产锁进 CC"
status: accepted
date: 2026-06-13
design_refs: ["learning-loop"]
deciders: [founder, architect]
consulted: [dev]
informed: [pm, qa]
tags: [architecture, learning-loop, memory, skills, user-model, honcho, portability, brain-mcp, claude-code, anti-lock-in]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-13 ADR 0020 对偶:学习面回流(嘴在手 → 学习闭合回脑)"
trigger: "创始人发现 ADR 0020 把交互搬到手后,Hermes 的核心护城河(学习闭环+用户模型,只被人↔Hermes 交互轮喂)会断粮,且交互沉淀进 CC 本地存储=撞使命'不锁死'"
supersedes: null
superseded_by: null
depends_on: ["0020", "0009", "0011"]
related_to: ["0005", "0007", "0016"]
kanban: ""
---

> 🔧 **工具名注(2026-06-18)**:本 ADR 的 `reflux_deposit` MCP 工具已重构为意图名 **`learn_deposit`**(三层纵切;`/learn` 命令底层、`learn_api.py`)。机制(reflux v2、reflect cron)不变。映射见 [`docs/design/interaction-alignment.md` §9](../design/interaction-alignment.md)。

# 0021. 学习面回流回脑(ADR 0020 的对偶)

> **Y-statement**:在"ADR 0020 已把**发起/交互闭合在手**(CC 主座舱)、而 Hermes 的公网核心价值
> (Nous:'唯一有内建学习闭环的 agent——从跟你对话里造 skill、深化你是谁的模型')**只被人↔Hermes 主交互轮喂**
> (源码:cron/delegate/batch/看板 worker 全 `skip_memory=True`,记忆 nudge 与 background_review 一并关闭)"
> 的背景下,面对"嘴搬到手上会饿死这条护城河,且交互沉淀进 CC 本地 `~/.claude` 存储(非 git 备份、CC 专有)
> = 撞使命'不锁死=思维资产可移植、执行层随时可换'(CC 正是要能换的手)"的张力,
> 我们决定:**把学习面回流闭合回脑**——CC 仍是嘴+手(0020 不动),但凡"会改变未来跨任务决策"的高价值
> 学习(记忆/教训/偏好/用户模型/可复用 skill)必须**经桥(brain-mcp)沉到大脑可移植存储**(`hermes-home` git 备份)
> 或 **one-creator repo 的 as-code 层**,**绝不只留在 CC 本地**;放弃"靠 Hermes 自动 nudge 喂养"(主交互没了就不触发),
> **接受**用三档旋钮 + 桥回流纪律手动顶替自动闭环,以达成**嘴在手上(0020)与思维资产可移植(使命)同时成立**。

## Context and Problem Statement

ADR 0020 之后,创始人日常跟 CC 说话、连 brain-mcp 座舱,**几乎不直接跟 Hermes 对话**。考证(源码 + Nous 公网文档)发现:

1. **Hermes 护城河 = 学习闭环 + 用户模型**,其余(多平台/$5 VPS/cron/子代理/模型不锁定)是通用件。
2. **这两者只被"人↔Hermes 主交互轮"喂**:记忆(`MEMORY.md`/`USER.md`)靠 `memory` 工具 + 每轮 `sync_all` + 会话结束抽取;
   自进化 `background_review.py` 每 ~10 个主会话轮才造/改 skill。**cron、`delegate_tool`、batch、看板 worker 全 `skip_memory=True`**
   (`agent_init.py:1070/1091` 同时关掉记忆与 skill review)。`curator.py` 每 7 天自治整理,但**只合并/归档存量,不学新**。
3. **嘴搬到手后**:最富的信号(你的交互/纠正/偏好/决策)流进 CC,沉进 **CC 本地存储**(`~/.claude/.../memory`,非 git 备份)——
   不是 `hermes-home`(git 备份/模型无关/可移植)。**让大脑资产沉进手里 = 使命要躲的头号反模式。**

权威/交互模型(0009/0011/0020)不动,错的只是**学习的沉淀方向**:它该回脑、且回到可移植层。

## Decision Drivers

- 不锁死(使命后半句):思维资产可移植、执行层随时可换。CC 是要能换的手,资产不能锁它里。
- 嘴在手上(ADR 0020)不回退。
- glue-only:桥(brain-mcp `memory_*`)已现成,缺的是**纪律/触发点**,不是新模块。
- 诚实:Hermes 的自动 nudge 是主交互绑定的,主交互没了就**不可能**靠它自动喂——必须显式顶替,别假装还在跑。

## Considered Options

| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A(选中)学习回流回脑 + 三档旋钮** | 嘴在手 + 资产可移植同时成立;骑现成桥;符合"联邦记忆引用不吞并" | 要建 CC 侧回流纪律(顶替自动 nudge);用户模型自动深化需额外镜像 | 纪律不执行→回流漏(用 CI 不变式兜底) |
| B 纯编排服务器(学习留 CC) | 最简单 | 资产锁回 CC=破使命;且那样不需要 Hermes 这个特定框架 | 长期复利锁死在可被替换的手里 |
| C 退回 webui 主座舱喂养 Hermes | 自动闭环原样活 | 推翻 ADR 0020;座位又错 | 回到来回切窗口 |

## Decision(落地机制 = 三档旋钮 + 回流纪律 + 可移植不变式)

1. **桥回流纪律(③,常开;= background_review 的手侧重建)**。CC 在一段实质会话收尾时,把"会改变未来跨任务决策"
   的高价值结论经 brain-mcp 上浮:`memory_write(target=memory)` 记教训/约定、`memory_write(target=user)` 更新用户画像;
   可复用 skill **声明进 `team/skills` as-code**(随 repo 走),不留 CC 本地 `~/.claude/skills`。**判据沿用使命记忆教条**:
   只有跨任务高价值才上浮,细节留原处用指针引(联邦记忆,引用不吞并)。
2. **交互节奏旋钮(①,主)= cron 化 CC-runlog 回放(已定 2026-06-13)**。不靠创始人记得手动复盘,改为**定时把 CC
   本周 runlog 摘要回放进一个 *primary* Hermes 会话**(真 Hermes 轮 → 触发记忆 nudge + background_review +(若开)用户模型)。
   **⚠️ 关键设计约束(别踩坑)**:**不能用 Hermes 自己的 cron** —— Hermes cron job 跑在 `skip_memory=True`
   (`scheduler.py:1758`,刻意防 cron 污染用户表征),正是要避开的死路。触发必须是**外部调度(系统/OC cron)→ 把摘要当一条
   primary turn 注入**(如经 gateway/platform 消息入口,走正常 `run_agent` 轮 = `skip_memory=False`,`run_agent.py:2830` 的
   `sync_all` 才会发生)。落地时**先实测所选入口确为 `skip_memory=False`** 再定。**嘴在手 ≠ 永不跟脑说话**,只是把"说话"自动化成回放。
3. **原生/桥接执行比旋钮(②,保温)**。roster.hand 不要把**所有**角色都桥给 CC——留一部分走原生 hand,使 `curator`
   有"活 skill 用量"信号、脑仍做真 agentic 活。**诚实标注**:此档**不可靠**喂 background_review(worker `skip_memory`),
   只保温 curator 与"脑非纯 DB",别指望它救自进化。
4. **用户模型(Honcho)= 镜像不搬家;先 Grade 1(已定 2026-06-13)**。事实:`config.yaml` 当前 `memory.provider: ''`
   (Honcho **未开**),活的用户模型 = 内建 `USER.md`。**先走 Grade 1:USER.md 经桥 `memory_write(target=user)` 保鲜**(零新基建,
   够用),Grade 2 以后再上。Grade 2(留作日后):开 Honcho provider + 桥把 **CC 的 user 轮转发进同一 Honcho peer**——Honcho 建模
   的是**用户**不是 agent,故能从 CC 流继续深化,无需打开 Hermes chat。唯一不可逆残留 = 开了 Honcho 却不镜像 CC 流(配置错误,非定律)。
5. **可移植不变式(CI-able,= as-code 真义)**。立一条规则:**高价值思维资产必须落在 `hermes-home`(git 备份)或
   one-creator repo(as-code),绝不只在 CC 本地 `~/.claude`**。漂移即红(沿用 ADR consistency-invariant 范式)。

## 2026-06-14 修订:reflux v2(:8642 后门 → 文档化 AIAgent;+ 记忆/技能分层原则)

审计([docs/research/oc-1n-modeling/oc-vs-hermes-audit.md](../research/oc-1n-modeling/oc-vs-hermes-audit.md))判定:旋钮①的 **:8642 注入是 reinvented-wheel + lock-in**(耦合 `api_server.py:1010` 内部默认值,升级即裂);且旋钮④"USER.md 经桥保鲜"机制**实际从未实现**(`server.py memory_write` 只有 scope=project|global,`memory_tools` 显式 NEVER 写 USER)。本次修订对齐官方缝 + 切清分层。完整设计见 [reflux-v2-design.md](../research/oc-1n-modeling/reflux-v2-design.md)。

**机制改动(取代旋钮①的 :8642 注入)**:reflect 不再 POST :8642 伪造用户轮,改为**在每个角色 profile 下跑 `AIAgent(skip_memory=False).chat(该 role 本周 digest)`**(文档化公开 API,`python-library.md:322`,我们 pin 的 `run_agent.py:398` 实测在;**零 vendor patch**)。
- **记忆那半**:`deposit`(scope=project,已对,不动)→ **共享 project 记忆**。
- **skill 那半**:reflect 在 `hermes-home/profiles/<role>/` 下用原生 `skill_manage` 把该角色学习沉淀成**该角色自己的 skill**(per-role,git-backed),curator 7 天治理。
- **触发**:native cron `--no-agent --script`(scheduler 自身 skip_memory=True 无所谓,脚本里 AIAgent 显式 skip_memory=False)。**无人值守成立**,不依赖 founder 进 OC chat。

**记忆/技能分层原则(本 ADR 确立)**:
- 记忆按**项目**分层:project 记忆是同项目所有角色的共享层(scope=project);跨项目事实才上浮 global MEMORY(write_approval 门);**项目细节绝不进 global**(头号反模式)。
- skill 按**职责/工具**归属,**角色之间不互通**:角色 skill 落该角色 profile;纯工具/通用程序知识(git PR 流程 / a-win 桥 / 飞书发版坑)绑**工具**,靠原生 `requires_toolsets` 条件激活(谁挂那工具谁激活,非角色互通)。
- 一律 **as-code 可移植**,不锁 runtime profile。学习进哪个角色 skill 集由 deposit 的 `role` 标签(=卡 assignee)**确定性**路由,不靠 LLM 猜。

**USER.md 更正(旋钮④撤销)**:reflux **不写 USER.md / 不深化用户模型**——手干的≠你说的,语义错配会污染画像。用户模型留给真·人机交互 / 日后 Honcho(Grade 2)。原"Grade 1:USER.md 经桥保鲜"**作废**(且本就未实现)。

## Consequences

- **正**:嘴在手(0020)与资产可移植(使命)同时成立;复用现成桥(零新模块);学习沉淀回 git 备份的脑/repo,
  CC 随时可换不丢复利;符合既有记忆分层教条。
- **负 / 接受**:失去 Hermes "全自动 nudge" 的省心(改为显式回流纪律 + 低频主交互);用户模型自动深化要么手动补 USER.md、
  要么开 Honcho + 镜像;② 档对自进化的贡献有限(诚实标注,不夸大)。
- **落地状态(最小落地件;1/2 已建+实测 ✔✔,3/5 待办)**:
  1. ✔✔**已建+实测**:`reflux_deposit` MCP 工具(hand-surface)→ 写可移植项目记忆 `hermes-home/projects/<slug>/memory.md`
     + 排进每周摘要。引擎 `brain-mcp/reflux.py`。**自动 hook = `team/bridge/cc/hooks/reflux-deposit.sh`**(**SessionStart**
     hook,advisory additionalContext;★`additionalContext` 对 Stop 非法故落 SessionStart 当 standing 纪律;**gate:oc-session**
     只在 OC 工作会话触发,日常 plain claude 静默放过),由新增的 **`team/bridge/cc/hooks.yaml` 声明注册表** + 泛化后的
     projector `project.sh cc --apply`(读 registry 物化 + prune 收敛)装进 `~/.claude/hooks/`(声明驱动、可扩展;`selftest_projector` 23/23)。
     装法 = `project.sh cc --apply`(=现有 CC work-mode 投影;OC 会话经 `oc-cc.sh founder` 起、置 OC_SESSION=1)。
     注:曾短暂错做成独立 CC plugin/marketplace(team/plugins/+install-cc-hooks.sh)→ 已废弃,正位是 team/bridge/cc + project.sh。
  2. ⚠️**已被 2026-06-14 修订取代(见上节)**:原 v1 = `reflux.py replay` POST :8642。**v2 改为 per-role `AIAgent(skip_memory=False)` reflect**,删 :8642 + `build_request`/`replay` + `reflux_replay` MCP 工具。坑仍成立(不能用 Hermes cron 的 skip_memory=True,故脚本里显式 AIAgent skip_memory=False)。
  3. ☐ roster 标注哪些角色留原生 hand(② 档策略)。
  4. ✗**作废**(见上节 USER.md 更正):reflux 不写 USER.md(语义错配)。用户模型留给真·人机交互 / Honcho Grade 2。**此前标 ✔ 系漂移(机制从未实现)**。
  5. ☐ 可移植不变式落成 validator/CI(资产不在 `~/.claude` 本地孤岛)。
  + 运维待办:把 `oc-weekly-reflect.sh` 注册进**宿主 crontab**(每周一次,有 LLM 成本→创始人 opt-in;crontab 行见脚本头)。
- **不变量**:① ADR 0020 的权威/交互模型不动;② 回流只上浮高价值结论(不吞并细节);③ 思维资产真相源 = `hermes-home` + repo,非 CC 本地。

## Verification

- **已实测(2026-06-13,对 live Hermes v2026.6.5)**:
  - 离线:`brain-mcp/selftest_reflux.py` 16/16(deposit 可移植持久化 + 每周摘要 + replay 注入契约)+
    `selftest_persona.py` 18/18(`reflux_deposit` 在手面、`reflux_replay` 被 thin 拒)。
  - 在线 ①:`reflux_deposit`(经真 MCP,thin+orch 两面)→ 写进 `hermes-home/projects/one-creator/memory.md`(可移植)。
  - 在线 ②(v1,**已被 v2 取代**):`oc-weekly-reflect.sh` 注入 :8642 → status 200 + 大脑喂活,坐实 :8642 入口 skip_memory=False。**v2 改用 `AIAgent(skip_memory=False)`,验证见 reflux-v2-design.md §6 + selftest_reflux**。
- **断言级(持续)**:存在一条可机检规则——repo / hermes-home 里能找到 CC 这周产生的高价值结论(记忆/skill),
  且 CC 本地 `~/.claude` 不是任何高价值资产的唯一副本。
- **手感**:连续几周只用 CC 干活;周末检查 `hermes-home/memories` 与 `team/skills` 是否随之增长(回流在跑),
  而非只有 CC 本地在长。
- **用户模型**:reflux **不碰 USER.md**(更正,见 2026-06-14 修订)。USER.md 由真·人机交互保鲜;深化交 Honcho Grade 2(从 CC 流喂同一 user peer)。
- **skill 自进化**:连续几周只用 CC 干活后,检查**各角色 profile 的 `skills/`** 是否随之长出 created_by:agent 的 skill(reflect 在跑),且按职责落对 profile(dev 的活→dev 的 skill)。
- **诚实红线**:不得宣称"原生执行已自动喂 background_review"——除非实测 worker 会话确实触发 skill review(当前判定:不会)。reflect 的 skill 自进化靠**显式 `AIAgent(skip_memory=False)` + 框架词指示 skill_manage**,不靠 worker 自动 review。
