# team/reference/ — 外部开源内容源(只挖不跑)

**第三类桶**,区别于仓里另两个:
- `vendor/` = 你**构建/运行**的上游(gitignored,按 commit 重 clone)。
- `external/` = 你**运行/集成**的功能区(router/mcp/notebook)。
- **`team/reference/` = 你只用来挖内容/模式、不运行的开源参考项目**。

## 纪律(引用不吞并,借 oh-my-codex 的 adapt 思想)
- 这里的项目是**原料/快照**,供 `team/` 策展时挖取(SOUL/skill/workflow/pattern)。
- **产出落进你自己的 `team/`**(souls/skills/roster/build.sh),**不回写进 source/ 内部**。
- 不在这里运行任何服务;不当依赖构建。

## 当前
- **oh-my-hermes/**(Salomondiei08,MIT)—— 一人公司研发天团(CTO/PM/Dev/QA/Ops/Security)+ 23 skill + 5 workflow。`team/build.sh` 从这装 skill/workflow;SOUL 已策展进 `team/souls/`。本地适配记录见其 `OC-ADAPTATIONS.md`。

## 已加(git submodule,钉 commit、只读挖矿)
- `oh-my-codex`(Yeachan-Heo,MIT)—— 组织/协议:三轴分离、marker 管理块、shared-fragment、adapt 引用不吞并。
- `hermes-paperclip-adapter`(NousResearch)—— 双源 skill 解析、JSON profile schema、per-agent home 隔离(Issue #20)。
- `PAI`(danielmiessler)—— 个人 AI OS:protect-list、声明 vs runtime、Releases 快照、记忆三层。
- `squad`(bradygaster,微软 CoreAI,Alpha)—— **版本化团队治理范式**:`.squad/` 进 git(team.md/routing.md/decisions.md/agents/<x>/history.md)。已挖两点接入:`team/routing.md`(显式路由表)+ worker 经验沉淀纪律。Copilot 专属、非标准——参考不照搬。
- `SkillClaw`(AMAP-ML / 阿里高德,MIT,arXiv 2604.08377)—— **技能集体进化 + 共享**(≠ 团队管理):evolve server 把会话蒸馏成 `SKILL.md`,去重/PRM 质量/版本/跨手共享。对标我方 **Line B + promote**(自底向上从用法蒸馏 skill→进库),**非** roster/路由。**🚫 结论:现阶段不采纳** —— 那一段 Hermes 原生(skill_manage + curator + memory)已覆盖且是专家、OC 已接上,再上=重复造 + 与 curator 抢目录 + 护城河方向反。完整评估+触发再议条件见 [`docs/design/skillclaw-vs-oc-learning-skills.md`](../../docs/design/skillclaw-vs-oc-learning-skills.md)。留作挖矿源。

- `agency-agents`(msitarzewski,108k★,MIT)—— **业务 org chart 权威源**:232 agent/16 division(Sales/Marketing/Finance/Support...)。本次创业团队的 division 划分与业务角色参考它。
- `voltagent-subagents`(VoltAgent,MIT)—— 工程 subagent 库参考。
- `wshobson-agents`(wshobson,MIT)—— 工程花名册 + model 分层参考。

## 计划中的源(以后会有很多)
- `Personal_AI_Infrastructure`(danielmiessler)—— protect-list、声明 vs runtime、Releases 快照。

> 形态可用 vendored 快照(去 .git,便于挖+改)或 git submodule(钉 commit,保持只读)。当前 oh-my-hermes 是 vendored 快照。
