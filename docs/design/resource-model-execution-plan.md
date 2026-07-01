---
doc: design
title: "资源模型落地改造计划(ADR 0047/0048/0051/0052)— gateway 收窄 · squad 语义 · Mode-A 供给 · 不变式守门 · tier/usage/provenance"
adrs: ["0047", "0048", "0051", "0052", "0053"]
last_reconciled: "2026-06-30"
---

# 资源模型 · 落地改造计划

> **本章 = [`resource-model.md`](resource-model.md)(ADR 0047/0048)的实施编排。** 模型读那篇;**怎么落、什么顺序、怎么验、不引杂质** 读这篇。
> 每阶段一个 PR 大小、可独立验收、可回滚。沿用 [`team-paradigm-execution-plan.md`](team-paradigm-execution-plan.md) 的反杂质纪律。

## 0. 排序 + 反杂质红线

**排序**:声明/文档先行(对齐认知,本批)→ 低风险纯读侧(E1 surface 守门、E5 validator)→ 结构(E2 squad 语义)→ 需 live 的(E3 gateway 收窄、E4 Mode-A 供给)。

**反杂质红线**:① 底座不进 roster(brain-mcp/gateway/引擎/db/toolset 永不 bind/enable);② 路由面保持 profile 粒度(**不**往团队路由面加 MCP desc);③ 复用既有(squad/P6/gen-profiles/gateway policy),不造平行件;④ 每阶段过 selftest+validate;⑤ Mode B 的便利不准被堵(ad-hoc 一等公民);⑥ 模型按理想 per-profile,执行层 best-effort 处 honest 标注、不把模型定松。

## 1. 阶段(实施状态 2026-06-24)

> **核心对齐已达成**:三层(底座/资源/profile)+ 资源不飘(E5 强约束机制)+ 路由面 profile 粒度(E1)+ gateway 收窄(E3 LIVE 验证)+ 两模式(roster=Mode A 经 E5 守、squad=Mode B 现有、P6 上匝道现有)。E2/E4 由现有架构满足(部署物化 + /work auto-enable)、本节钉清语义;E6 可选 uniformity。

| 阶段 | 目标 | 状态 | 验证 |
|---|---|---|---|
| **E1** routing 面守门 | 团队路由面只 profile 粒度、不暴露资源/MCP | ✅ **已实现** | `brain-mcp/routing.py` 守门 selftest(断言只 name+description、不漏 skills/mcp)+ CI |
| **E2** squad 语义对齐两族 | profile-enable 原子带内容件;服务件=指针 | ✅ **已满足(现有架构)** | 内容件随 **install-team 物化进 profile 部署目录**(非 squad 槽)→ enable 角色=带已部署内容跑,部署层即原子;squad skill 槽=JIT-extra(Mode B 细粒度)。无需改码 |
| **E3** gateway per-profile 收窄 | 每 profile 的 bound leaf 子集 → path 收窄视图 | ✅ **已实现 + LIVE 验证** | `gen-gateway-config.py`(roster→收窄配置,只收 http leaf、排底座/控制面);Docker 真起 agentgateway:/alpha-view 只见 alpha、/beta-view 只见 beta;真 config `--validate-only`=valid;selftest 进 CI |
| **E4** Mode-A 供给(路由⟹环境就绪) | 路由到的 profile 执行前环境就绪 | ✅ **已满足(现有架构)** | `/work` 的 **squad-sync auto-enable**(spawn assignee 撞门→自动 enable)= Mode-A 供给;所有卡(原生 cto + team_commit)经 /work 领卡→全覆盖。dispatch 点前移=可选优化,非对齐缺口 |
| **E5** 无孤儿资源 validator | 每 citizen 被 ≥1 profile 绑定,底座豁免 | ✅ **已实现(强约束机制)** | `validate_roster` 4d;15 孤儿→0(a-browser/a-cu/a-win=substrate · oc-inbound/lark/notion 绑 officer · cli/toolset 豁免);负向测试验红 |
| **E6** base profile 显式化 | OC 假肢基线归一 base profile | ⛔ **superseded by E7(ADR 0051)** | 不再合成 base profile:共享基线改由资源自带 `tier:0` label 表达(属性长在资源自身=单源,装手全局货架,豁免 E5),比合成假 profile 干净。详见 E7。|
| **E3** gateway per-profile 收窄 | gateway 按 profile 的 **bound leaf 子集** 出 per-consumer 过滤视图(virtual server / token scope);客户端从"一个 url 全拿"→"收窄视图" | 0044 gateway live | ⚠️ 需 live gateway |
| **E4** Mode-A 供给(路由⟹环境就绪) | dispatch 卡→手绑定点:据 assignee 保证 profile 在 squad + 其内容件环境就绪(没部署 on-demand 物化整包);`/work` auto-enable 降兜底 | 0046/squad | ⚠️ 需 dispatcher/live |
| **E5** 不变式 validator | 加规则:**无 profile-less 持久 1.5 公民**(每 resource 至少被一个 binding 归属;base-profile/宽绑算);底座资源**不**出现在 bind | — | ✅ |
| **E6** base profile 显式化 | OC 假肢(/work·/team·/learn 基线)= 一个显式 **base profile**,使"1.5 公民都在某 profile 内"统一成立(P7 常驻基线归位) | P7 | ✅ |

## 2. 逐阶段(目标/改什么/验/反杂质)

### E1 — routing 面守门(纯读侧,低风险)
- **改**:`brain-mcp/routing.py:routing_surface` + `team_api.team_surface` —— 加注释/断言固化"只返回 {name, description},不含任何资源/MCP";加 selftest 防回归(未来谁想往里塞 skills/mcp → 测红)。
- **验**:selftest 断言 surface 无资源键;现有 team selftest 全绿。
- **反杂质**:这是**守门**不是加功能——别真加字段;P5 教训(路由面只 summary)在此固化。

### E2 — squad 语义对齐两族(结构)
- **改**:`brain-mcp/squad_api.py` + `team/bridge/cc/apply.sh`/codex adapter —— enable 一个 profile ⟹ **同时把它 `resolve_resources` 的内容件(skill/cc-plugin/cc-workflow)带入物化**(人不再逐个开 profile 底座环境);服务件(mcp)仍是指针(写 mcp config / gateway 视图,见 E3);squad 文档标注两族。
- **验**:enable profile X → 验 X 的内容件随之就位(throwaway profile,沿用 P4/P6 的真装验证法);selftest_squad。
- **反杂质**:**Mode B 的细粒度 toggle 保留**(人仍可单独加/减)——E2 只是让 profile-enable **默认带齐底座环境**,不是禁止细粒度。

### E3 — gateway per-profile 工具收窄(需 live gateway)
- **改**:`external/gateway/agentgateway/config.yaml` + per-profile token/virtual-server —— 每个 profile/手据其 `resolve_resources` 的 mcp 子集,只看到对应 leaf 工具;客户端 mcp 配置指向**收窄视图**(非全聚合端点)。
- **验**:throwaway 两 leaf + 两 profile(各绑不同子集)→ 验各 profile 只枚举到自己子集的工具(沿用 gateway README 冒烟法)。
- **反杂质**:gateway 是底座、做收窄;**收窄真相源 = profile bound leaf 子集**(resolve),不在 gateway 另立名单(否则双真相漂移)。
- **状态**:需 0044 gateway live + agentgateway 的 virtual-server/RBAC 能力核实(README 已锁 agentgateway)。

### E4 — Mode-A 供给(路由⟹环境就绪)(需 dispatcher/live)
- **改**:dispatch/bridge 卡→手绑定点 —— 据 `card.assignee` 保证 profile 在项目 squad(缺则 provision + 记日志)+ 其内容件环境就绪;`/work` 现有 auto-enable 降为兜底。覆盖原生 cto 卡 + `team_commit` 卡(都经 dispatch→bridge)。
- **验**:mock 一张卡派给未 enabled 角色 → 验 dispatch 时自动 provision(整包)→ worker 起得来。
- **反杂质**:**只对被路由的角色 provision**(squad default-deny 不变);auto-provision **记日志**(非黑魔法);`OC_SQUAD_PROVISION=flag` 旋钮留(改成 block+提示创始人)。

### E5 — 不变式 validator(纯读侧)
- **改**:`team/scripts/validate_roster.py` —— 加规则:**每个 `resources.yaml` 资源至少被一个 binding 归属**(profile-less 持久 1.5 公民 = 红);底座类(若误入 resources.yaml)标出。
- **验**:负向(造一个无人绑的 resource → 红);正向全绿。
- **反杂质**:只校验**持久 as-code**(roster);Mode B 的 squad/本地 ad-hoc **不**受此约束(它本就该松)。

### E6 — base profile 显式化
- **改**:把 OC 假肢基线(/work·/team·/learn·/brain + 通用 skill)归到一个显式 **base profile**(或 `hand != none` 宽绑),使"1.5 公民都在某 profile 内"无例外。
- **验**:validate(E5)对基线不报 profile-less;gen-profiles 正常。
- **反杂质**:不预建——基线本就存在(P7),E6 只是把它**显式建模成 profile**,不是新增能力。

## 2b. tier/usage/provenance/评估门 阶段(ADR 0051/0052)

> 这批是 0051(资源治理双字段)+ 0052(外部学习源溯源 + 评估门)的落地。排序:声明/schema 先(E7/E8,已随本批落)→ 纯读侧 validator(E7/E8 的校验)→ 物化(E7 货架装手全局)→ 管道/运行态(E9/E10/E11)。**反杂质红线沿用 §0**,另加:⑦ 声明(tier/provenance)与实测(usage)永不互写;⑧ 评估门只喂 0046 HITL、绝不自动 promote。
>
> **🔧 live/deploy 接线**(凡碰 live brain-mcp / agentgateway / 真实 ~/.claude 的 🔲 项):见 [`../resource-model-deploy-runbook.md`](../resource-model-deploy-runbook.md) —— 含 E7 货架装手全局 / E10 评估门接 promote(+ 确定性安全底线)/ E11 写侧(三层收敛 + OTel adapter,ADR 0053)的精确 patch 点 + 验证 + 回滚。沙箱侧已全绿;部署机照该 runbook 接。

| 阶段 | 目标 | 依赖 | 状态 |
|---|---|---|---|
| **E7** tier-0 共享货架(取代 E6) | `tier` label + tier-0 装手全局 + E5 豁免 | 0051 | ✅ schema+validator(4d 豁免)+gen-profiles(算货架→`.gen/hands/`)+selftest;🔲 install-team 装手全局 dir(deploy 步) |
| **E8** provenance + 学习源注册表 | `metadata.provenance` + `team/reference/sources.yaml` + validator 4e FK | 0052 | ✅ provenance schema + 注册表(过 schema)+ validator 4e(已验:FK 自洽/坏 id 报红) |
| **E9** 外部源镜像管道 | `team/reference/` 注册表 + 镜像(submodule)+ per-source miner skill + sync | E8 | ✅ 收口 team/reference/(移+删顶层)· 注册 agency-agents/yao(submodule)· per-source miner(learn-from-agency-agents/learn-from-yao)+ 骨架模板 + sync-source.sh · 绑 team-builder;validate_roster --regen 全绿 |
| **E10** 入册前评估门 | subagent 借 yao rubric → keep/block/promotable,喂 0046 HITL | E9 + 0046 | ✅ `skill-eval-gate.md`(OC 消费侧 5 维 rubric 裁自 yao + 安全一票否决 + keep/block/promotable);🔲 接进 0046 live promote 尾巴(deploy) |
| **E11** 资源级 usage 台账 | popcon spool → `oc_usage` → `resource_pk` 撮合 + `checkup --usage` 资源级 | E8 | ✅ 台账(`oc_usage.py` JSONL spool)+读侧(`resource_pk` tier×usage 撮合、`checkup --usage` 资源级)+selftest+CI;🔲 写侧=三层收敛(leaf-mcp→gateway·role→board·skill→per-hand OTel;ADR 0053) |

### E7 — tier-0 共享货架(取代 E6)
- **改(✅ 已落,沙箱可验)**:① `labels.yaml` 加 `tier` 维度;② `resources.schema.json` 加 `labels.tier`;③ `validate_roster.py` 4d 孤儿检查 `tier==0` 资源【豁免】;④ `gen-profiles.py` 算出**每只手的货架** = `tier0_shelf(resources, hand)`(纯函数,`tier==0 且 hand∈{'*',该手}`)→ 写 `.gen/hands/<hand>/global-resources.json`{skills,mcp,plugins};⑤ `gen-profiles --selftest` + 接入 CI(team-roster-validate)。
- **改(🔲 deploy 步,需 live;本批未做)**:`install-team.sh` 读 `.gen/hands/<hand>/global-resources.json` → 装到**该手的全局 config dir**。规格:
  - **CC**:装到裸用 CC 的默认 `CLAUDE_CONFIG_DIR`(`~/.claude/`):skills→`~/.claude/skills/`、mcp→全局 `.mcp.json`/`claude mcp add`、plugins→全局 enable。
  - **Codex**:`$CODEX_HOME`(`~/.codex`)的 `skills/` + `config.toml`。
  - **Hermes**:无干净"全局"(本就 per-profile);裸脑货架待定——可暂不为 hermes 装(它无 profile-less 裸用场景),或落某共享 profile-base。**这条决策留 deploy 时定。**
  - ⚠️ 写真实 `~/.claude`/`$CODEX_HOME` 不可沙箱验证、且碰创始人真实 config → 必须 live 验证,不在沙箱盲写。
- **验(已过)**:`gen-profiles --selftest`(hand=*→所有手、hand=cc→只 cc、非 tier:0 不进);临时标 tier:0 regen → 货架路由正确(已验后回退);`validate_roster --regen` 全绿、`.gen/profiles` 零漂移。
- **反杂质**:tier-0 是**资源自身属性**(单源 `resources.yaml`),**不**回退到 `hands.yaml.baseline`/合成 base profile。
- **tier:0 语义 = 许可,非禁止(2026-07-01 更正)**:tier:0 **允许不绑**(豁免 must-bind/孤儿检查),但**不禁止绑**——双装(同时 tier:0 + per-role bind)是允许的特性。故原「4f tier:0 双装拦截」已删。skill 的 shelf 分发是 skill-only(mcp 走 gateway / 各自绑定);tier:0 只影响推荐排序(universal 咬合)+ 豁免 must-bind,不强制/不禁止任何分发。

### E8 — provenance + 学习源注册表
- **改**:① `resources.schema.json`/`roster.schema.json` 加 `metadata.provenance`(✅ 已落);② `team/reference/sources.yaml` + `sources.schema.json`(✅);③ `validate_roster.py` 加规则 **4e**:每个带 `provenance.derived_from` 的资源/角色,其值 ∈ `team/reference/sources.yaml` 的 id(缺即红 = 声明↔现实一致不变式);④ 迁移现有非结构化 `metadata.source` → `metadata.provenance`(若有)。
- **验**:provenance.derived_from 指向不存在的 id → 红;指向已注册 → 绿。
- **反杂质**:provenance 只进 `metadata`(顶层只放协议标准信封);叫 `provenance` 不叫 `source`(语义相反)。

### E9 — 外部学习源镜像管道(per-source skill + 共享底座)
- **改(✅ 已落)**:① **reference 收口**:`sources.{yaml,schema}` 移进 `team/reference/`、删臆造的顶层 `reference/`;validator 4e + 全部路径引用改指 `team/reference/`。② **注册表结构化**:`team/reference/sources.yaml`(过 schema)加 `mined_for`/`status`/`miner_skill`,把 README 散文清单结构化;注册 **agency-agents**(mined_for=division/business-role)+ **yao-meta-skill**(methodology),二者皆 git submodule(ref 钉定)。③ **per-source miner skill**(不是单个通用):`learn-from-agency-agents` + `learn-from-yao`,各沉淀该源的**搜索方法 + 融合方法 + 沉淀日志**;骑共享 [`reference-miner-template.md`](reference-miner-template.md) 骨架。④ `team/reference/sync-source.sh <id>`(submodule 拉最新 + 回写 ref)。⑤ 3 个 skill 入 `resources.yaml`(带 provenance)+ 绑 `team-builder`。
- **验(已过)**:`sources.yaml` 过 schema;`validate_roster --regen` 全绿(4e:3 skill 的 `derived_from` ∈ 注册表;4d:绑 team-builder 非孤儿;58 资源/24 skill)。
- **反杂质**:镜像是**被挖的知识**(`team/reference/`=只挖不跑);要跑某源 CLI 才进 `vendor/`(ADR 0049 D6)。per-source skill = 方法沉淀地(分歧),共享底座 = 注册表/模板/promote/provenance(不分歧)。

### E10 — 入册前 subagent 评估门(扩 0046)
- **改(✅ 已落 rubric+协议)**:`team/core/skills/skill-eval-gate.md` —— 把 yao 8 维加权评分**裁成 OC 消费侧 5 维**(功能正确 30% · 安全 25% · 契合/不重复 20% · 触发质量 15% · 可靠性 10%;砍出版侧维度),确定性阈值(promotable ≥70 且每维 ≥4 · **安全 <4 一票 block**)→ 出 `keep/block/promotable` + 分 + 理由 YAML。绑 team-builder。
- **改(🔲 deploy 步)**:接进 0046 的 live promote 尾巴 —— 在 `learn_api`/`oc-reflux-reflect`/`promote-learned` 的 HITL `write_approval` **之前**调 `skill-eval-gate`,把 verdict 喂门。**碰 live brain-mcp promote 管道,沙箱不可验**;skill(rubric+协议)已就绪。回写 `team-paradigm.md` §5。
- **不变式**:**绝不自动 promote**(评估只喂门)· 安全一票否决 · rubric 借 yao 概念不依赖其运行时。
- **验**:一个明显劣质 candidate → 评估出 block + 低分;门仍要求创始人点头(**无 YES 不 promote**,硬验收);**绝不自动 promote**(继承 0046 红线)。
- **反杂质**:评估**不取代**人工门、**不自动**放行;rubric 借 yao【概念】,不 vendor yao 运行时。

### E11 — 资源级 usage 台账(popcon)
- **改(✅ 已落,沙箱可验)**:① `team/materialize/resolve/oc_usage.py` —— **JSONL append-only spool**(并发安全=每事件一行,读时聚合)落 `$HERMES_HOME/projects/one-creator/resource-usage.jsonl`(经 `oc_paths.oc_ledger`,**不**进 `team/core`);`record()` 写方 API(fail-safe,metadata-only:name/kind/hand/outcome/ts,无 args/内容)+ `usage_counts()` 读方 + `oc_usage.py record` CLI;② **读侧撮合** `resource_pk.py`:`popularity = 实测 usage 证据(无则 tier 先验)`,排序 `score = relevance + adoption + popularity`(ADR 0051「tier 先验 × usage 证据」,读时算、不回写);③ `checkup.py --usage` 加**资源级**用量(裸 host 即读,补 role 级需 board 的缺);④ `oc_usage --selftest` + `resource_pk --selftest`(usage 喂排序)接入 CI。
- **改(🔲 写侧 = 三层收敛 + OTel adapter;ADR 0053 重设计,取代原 CC-hook)**:采集分三层,各映成中立 event 喂 `oc_usage.record()`:
  - ① **MCP·leaf 服务 → agentgateway**:抓 `:15020` 的 `agentgateway_mcp_requests_total{method=tools/call, server, resource}` → fold 成 `{name=server/resource, kind=mcp}`。单一汇聚、所有手过它。**通用型/系统 mcp(serena/github/team-ops…)= 正当特例**(直连/stdio、tier-0/系统、不排 usage,与 tier 咬合)。
  - ② **profile/role → brain-mcp/board**:已 live(`checkup --usage` 读 board 派工数,单写者 ADR 0009/0010),不新增。
  - ③ **in-hand skill → 各手薄 adapter**(不可收敛):**CC**=消费原生 OTel(tool_decision 带 skill/tool 名;非重造 hook)· **Hermes 原生**=脑内进程直接观测(不经 brain-mcp)· **Codex**=OTel-logs(`exec` 无 metrics,issue #12913,排后)。
  - **加新平台 = +1 个 skill-adapter;`oc_usage`/`resource_pk` 零改**。碰 live(gateway scraper / 各手 OTel),沙箱不可验,故 API 就绪、采集器逐个接。
- **验(已过)**:`oc_usage --selftest`(空台账→{}、聚合计数、metadata-only、写 fail-safe);`resource_pk --selftest`(usage=8→popularity≥8 透出、空 usage 回落 tier);台账空时读方优雅回落。
- **反杂质**:usage **绝不写进 `resources.yaml`**(实测塞声明=漂移);metadata-only(不抓 args/内容);写方 fail-safe(遥测不阻塞主流程);spool 无界增长 → 后续可加周期 compaction(本批不做)。

## 3. 明确不做(防杂质)
- ❌ 把底座(brain-mcp/gateway/引擎/db/toolset)塞进 roster/resources 当资源管理。
- ❌ 往团队路由面加 MCP/资源描述(破 profile 粒度)。
- ❌ 为 Mode A 的严格去堵 Mode B 的 ad-hoc 便利。
- ❌ gateway 另立工具名单(收窄真相只能是 profile bound leaf)。
- ❌ 为迁就 CC plugin 用户级全局,把模型层定松(模型 ideal per-profile,执行层 best-effort 标注)。

## 4. 分支/PR 编排
| 批 | 阶段 | 性质 |
|---|---|---|
| 批 1(本批) | 文档/ADR(对齐认知) | 已落 |
| 批 2 | E1 + E5 + E6 | 纯读侧/声明,沙箱可验 |
| 批 3 | E2 | squad 语义,沙箱可验 |
| 批 4 | E3 ∥ E4 | 需 live(gateway / dispatcher);沙箱出 plan+冒烟,真验在部署机 |

## 关联
- [`resource-model.md`](resource-model.md)(模型/ADR 0047·0048)· [`info-interaction-gateway.md`](info-interaction-gateway.md)(agentgateway)· [`team-paradigm.md`](team-paradigm.md)(squad/路由面)· [`team-paradigm-execution-plan.md`](team-paradigm-execution-plan.md)(P1-P8,本计划承其后)。
- 代码锚点:`brain-mcp/routing.py` · `brain-mcp/team_api.py` · `brain-mcp/squad_api.py` · `team/scripts/validate_roster.py` · `team/bridge/{cc,codex}/apply.sh` · `external/gateway/agentgateway/`。
