# Archived Team research snapshots（只挖不跑）

> 这里是大迁移前保留的第三方研究快照，不属于 `oc_app` 的运行时代码，也不参与
> Contexture 编译。新的 Profile/Skill/Tool 声明只在 `oc_app/capabilities/team`；
> 运行态 Team 业务只在 `oc_app/modules/team`。本目录仅因包含二进制 vendored
> snapshot 暂留原路径，必须继续保持只读、不可 import、不可部署。

**第三类桶**,区别于仓里另两个:
- `vendor/` = 你**构建/运行**的上游(gitignored,按 commit 重 clone)。
- `external/` = 你**运行/集成**的功能区(router/mcp/notebook)。
- **`team/reference/` = 你只用来挖内容/模式、不运行的开源参考项目**。

## 纪律(引用不吞并,借 oh-my-codex 的 adapt 思想)
- 这里的项目是**原料/快照**,供 `team/` 策展时挖取(SOUL/skill/workflow/pattern)。
- **产出落进你自己的 `team/`**(souls/skills/roster/build.sh),**不回写进 source/ 内部**。
- 不在这里运行任何服务;不当依赖构建。

## 结构化注册表 + per-source miner(ADR 0052/E9)
本 README 的散文清单已结构化进 **`sources.yaml`**(过 `sources.schema.json`):每源 = `id/repository/ref/license/mined_for/status/miner_skill`,`id` 是 `provenance.derived_from` 的**外键靶子**(`validate_roster` 4e 校验)。
- **每源配一个 per-source miner skill**(`team/core/skills/learn-from-<id>.md`)= **这个源的挖矿方法沉淀地**(搜索方法 + 融合方法 + 历次决策/坑)。骨架见 [`reference-miner-template.md`](reference-miner-template.md)。
- **挖什么是异质的**(`mined_for` = 四面,ADR 0052 §入向学习):**resource**(资源公民 role/skill/mcp/cc-plugin→core,数据面·自助闭环)· **team-ops-method / materialize-method / eval-method**(方法论/物化抽象/真值预言机→治理/编译器/验证,代码面·只提案)。一源可多面(如 agency-agents=resource(role);yao-meta-skill=resource(skill)+team-ops-method)。**判据:webui 能完成=数据面(resource)· 只提案=机制面(三 `-method`)**。详见 [`docs/design/2-citizens/team.md`](../../docs/design/2-citizens/team.md) §2.2。
- 刷镜像:`./sync-source.sh <id>`(或 `--all`)→ 拉上游 + 回写 ref。
- **来一个 team 项目就加一个 = 三步**:① `sources.yaml` 注册一行 ② `git submodule add` 镜像 ③ 照模板写 `learn-from-<id>.md`。

## 已登记源(真相在 `sources.yaml`;四面 · 只挖不跑)
> 详细「挖什么/SKIP 什么/坑」全在 `sources.yaml` 的 `mined_for`+`note`;下表仅速览。四面定义见 [`docs/design/2-citizens/team.md`](../../docs/design/2-citizens/team.md) §2.2。

| id | 命中面 | status | 一句话 |
|---|---|---|---|
| `agency-agents` | resource(role) | adopted | 232 agent/17 division 业务 org chart 权威源 |
| `yao-meta-skill` | resource(skill)+team-ops-method | concepts-borrowed | 造 skill 的 meta-skill + 8 维治理 rubric |
| `oh-my-hermes` | resource(role,skill)+team-ops-method | adopted | OC 消费最深(build.sh 源);已基本挖净 |
| `wshobson-agents` | materialize+eval+team-ops+resource(role,skill) | concepts-borrowed | ⭐一源多手物化标杆(转译器框架) |
| `hermes-paperclip-adapter` | materialize-method | concepts-borrowed | 官方 Nous:双源解析/profile schema/home 隔离 |
| `harness` | team-ops-method+eval-method | concepts-borrowed | 6 团队拓扑 + A/B 技能测试(⚠️n=15) |
| `squad` | team-ops-method | concepts-borrowed | 版本化团队治理(~80% 已挖·Copilot 锁·alpha) |
| `product-manager-skills` | resource(skill) | concepts-borrowed | 深 PM skill(finance/AI-PM/discovery,窄取) |

## 已评估 → 不采纳/SKIP(防重爬,不进 sources.yaml)
> 2026-07-01 五手并行批判性勘察结论。留作只读镜像,**不**登记为学习源;记于此防日后重爬。

- `voltagent-subagents`(VoltAgent,MIT)—— **SKIP**:154 个浅模板角色堆(role + 50-100 行 checklist,无战术指导),与 `agency-agents` 冗余、无方法论、角色膨胀违 OC「多≠好」。整堆是噪音。
- `oh-my-codex`(Yeachan-Heo,MIT,多维护者活跃)—— **SKIP**:47 skill 全是 Codex 专属 orchestration prompt(`ask_codex`),provider 锁定违「不锁死」;唯 RALPLAN-DR 审议框架概念可**读不挖**。
- `SkillClaw`(AMAP-ML / 阿里高德,arXiv 2604.08377)—— **REJECTED-STANDS**:原生 `skill_manage`+`curator`+memory 已覆盖「自底向上技能进化」,拒绝仍成立(专文 [`docs/design/README.md`](../../docs/design/README.md));唯 `v<N>_evidence` 历史审计结构可窄取。
- `PAI` / Personal_AI_Infrastructure(danielmiessler,高星个人品牌)—— **SKIP**:剥掉个人品牌(DA/Telos)+ 属 brain 的记忆系统(out-of-scope,归 brain-mcp 非 team)+ OC 已有的 tier(ADR 0051)/安全分区后,team 面 gap 太薄;protect-list 发布卫生概念可读作参考,不进 sources.yaml。

> 形态:vendored 快照(去 .git,便于挖+改)或 git submodule(钉 commit,只读)。当前 `oh-my-hermes` 是 vendored 快照,其余为 submodule。
