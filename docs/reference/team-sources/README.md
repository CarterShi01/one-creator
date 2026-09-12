# Team upstream research sources（只挖不跑）

> 这里保存 Team 已评估的第三方研究来源、挖掘记录和来源注册表。它属于文档参考面，
> 不属于 `oc_app`，不参与 Contexture 编译，也不能被运行时代码 import。正式的
> Profile/Skill/Tool 声明只在 `oc_app/capabilities/team`；Team 业务只在
> `oc_app/modules/team`。

它与另外两类内容的边界是：

- owner-local provider 或 `substrate/`：OC 实际运行或集成的第三方组件；
- `oc_app/modules/*/adapters`：OC 对外部系统的语义适配；
- `docs/reference/team-sources/`：只用于研究、溯源和人工策展的上游资料。

## 纪律(引用不吞并,借 oh-my-codex 的 adapt 思想)
- 这里的项目是**原料/快照**，供 Team 治理过程挖取 role/skill/workflow/pattern。
- 正式产出只能进入 `oc_app/capabilities/team` 或 `oc_app/modules/team`，不回写上游镜像。
- 不在这里运行任何服务;不当依赖构建。

## 结构化注册表 + per-source miner(ADR 0052/E9)
本 README 的散文清单已结构化进 **`sources.yaml`**(过 `sources.schema.json`):每源 = `id/repository/ref/license/mined_for/status/miner_skill`,`id` 是 `provenance.derived_from` 的**外键靶子**(`validate_roster` 4e 校验)。
- `miners/` 保存历史挖掘方法和评估记录；只有需要向 Agent 正式暴露的方法，才转化为 `oc_app/capabilities/team/skills/` 下的 Contexture Skill。
- **挖什么是异质的**(`mined_for` = 四面,ADR 0052 §入向学习):**resource**(资源公民 role/skill/mcp/cc-plugin→core,数据面·自助闭环)· **team-ops-method / materialize-method / eval-method**(方法论/物化抽象/真值预言机→治理/编译器/验证,代码面·只提案)。一源可多面(如 agency-agents=resource(role);yao-meta-skill=resource(skill)+team-ops-method)。**判据:webui 能完成=数据面(resource)· 只提案=机制面(三 `-method`)**。详见 [`docs/design/20-modules/collaboration.md`](../../design/20-modules/collaboration.md) §2。
- 研究来源只在 `sources.yaml` 登记不可变 ref、许可证与采纳结论；需要重挖时在临时目录按 ref 读取，不把
  checkout 或 submodule 留在 OC Git。
- 新增研究源：① `sources.yaml` 登记出处；② 将评估过程记录在 `miners/`；③ 正式产物进入 owner 目录。

## 已登记源(真相在 `sources.yaml`;四面 · 只挖不跑)
> 详细「挖什么/SKIP 什么/坑」全在 `sources.yaml` 的 `mined_for`+`note`;下表仅速览。四面定义见 [`docs/design/20-modules/collaboration.md`](../../design/20-modules/collaboration.md) §2。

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
- `SkillClaw`(AMAP-ML / 阿里高德,arXiv 2604.08377)—— **REJECTED-STANDS**:原生 `skill_manage`+`curator`+memory 已覆盖「自底向上技能进化」,拒绝仍成立(专文 [`docs/design/README.md`](../../design/README.md));唯 `v<N>_evidence` 历史审计结构可窄取。
- `PAI` / Personal_AI_Infrastructure(danielmiessler,高星个人品牌)—— **SKIP**:剥掉个人品牌(DA/Telos)+ 属记忆 authority 的内容(out-of-scope,归 OC App Memory 模块)+ OC 已有的 tier(ADR 0051)/安全分区后,team 面 gap 太薄;protect-list 发布卫生概念可读作参考,不进 sources.yaml。

> 当前所有来源都只保留 registry 与评估记录。历史 Oh My Hermes snapshot 可从 One Creator 提交
> `91b1c484e8816c47a3a77f004f5a4abf5c841bd6` 恢复；Product Manager Skills 由 registry 中的固定 ref
> 定位，不要求本仓 submodule。
