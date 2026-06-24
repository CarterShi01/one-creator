---
id: "0043"
title: "IM 入站路由 + 能力网格:消息→认证分级→(固定流|现场规划)→受限资源执行(薄路由器,复用既有引擎)"
status: superseded
date: 2026-06-23
superseded_by: "0044"
superseded_note: "被 ADR-0044 取代:薄路由器(信任分级/访问门/Rule-of-Two)从『独立消费者前置』降级为『信息交互官 profile charter 内的确定性安全地板 + 原生 allowed_group_users』;入站不再走自缝 consumer,改走 Hermes 原生 handle_message → 信息交互官。现状见 docs/design/info-interaction.md。"
decision: "为'IM 入站消息能像 OpenClaw 式 ambient agent 一样:被动触发 → 现场规划 → 执行,且不把全部内部资源(skill/mcp/plugin/profile/project/workflow)无差别暴露给任何消息'这条诉求,新增一个【入站路由器 + 能力网格】薄层:消息进来 →(认证 source→信任级 / 分类 content→intent)→ 产出 request context →(① 识别模式套固定 workflow 现状 / ② 开放式交原生 prepare_goal(kanban_decompose)现场规划)→ 执行时只能碰被 selector 授权的资源子集 → 高风险/不可信/高权限撞门 HITL。**权限/网格/匹配引擎不自造** —— 复用 roster_resolver 的 selector 资源匹配 + surface.py 的 (principal,role)→工具面 + HITL 7 硬门 + 结构性安全;新增的只是一张声明式 policy(信任级→scope selector / intent→规划模式 / 信任×风险→auto|HITL)+ 一个薄 router。落位 external/mcp/inbound/。"
why: "ADR-0042 把 IM 入站接通了,但入站消息只走【源③固定 workflow】(oc-content-intel 写死 read→analyze→evolve),没有'现场规划'(Hermes 看着消息现决定干啥),也没有'能力网格'(每条消息能碰哪些资源)。创始人核心诉求 = 像 Hermes/OpenClaw 的 ambient agent:接外部消息→被动触发→**规划**→执行;且全部内部资源是个池子,不能无差别暴露给所有 IM 消息(权限/匹配是大工程)。关键洞:这个'大工程'OC 其实已经建好——roster_resolver 是 label-based selector 资源匹配引擎(像 k8s selector/ABAC),surface.py 是 (principal,role)→面门,HITL 蓝图是 role×risk + 7 硬门,prepare_goal 是原生现场拆解。**真缺的只是一个薄路由器**把入站消息映射成 (principal, 信任级, project, scope, 规划模式, 风险) 元组,其余交既有引擎。另:plan_tools 注释明写'等加了自治①执行器再重新引入确定性门'——ADR-0042 加的 claude -p 自治 worker 正是这个触发条件,故此 ADR 顺带把门接回。glue-only:不引重型权限/路由框架,只声明 policy + 薄 router,骑既有 selector/surface/decompose/HITL。"
design_refs: []
deciders: [founder, architect]
tags: [inbound, im, routing, capability-mesh, authorization, ambient-agent, planning, hitl, glue-only]
depends_on: ["0042", "0019", "0009", "0016", "0033"]
related_to: ["0011", "0020", "0021", "0034"]
agent: architect
model: claude-opus-4-8
session: "2026-06-23 入站路由 + 能力网格设计(OpenClaw/LangBot 调研 + OC 既有引擎复用)"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0044](0044-external-info-interaction-two-planes-hub-and-mcp-gateway.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0043. IM 入站路由 + 能力网格

> **一句话(Y-statement)**:在「IM 入站已接通但只会套一个写死的固定 workflow、没有现场规划也没有资源权限网格」、且创始人要 ambient-agent 式「被动触发→规划→执行」+「不把全部资源无差别暴露给所有消息」的诉求下,面对「自造一套消息路由+权限引擎 vs 复用 OC 既有的 selector/surface/decompose/HITL」与「glue-only / 不锁死 / 单写者 / 失明」约束,我们决定**新增一个薄【入站路由器 + 声明式 policy】,把入站消息映射成 (principal,信任级,project,scope,规划模式,风险) 元组,再交既有引擎做资源匹配/规划/门控**,放弃自研权限网格,以达成**入站成为受治理的第 5 个卡源 + 现场规划能力 + 最小权限资源暴露**,接受**多一张 policy 表要维护 + 信任分级要人工标定**的代价。

## 背景 / 问题

ADR-0042 的入站只走 **源③(固定 workflow)**:消息 → `workflow.py instantiate oc-content-intel.yaml`(写死 read→analyze→evolve)。两个缺口:

1. **无现场规划**:消息不经 Hermes 的规划脑(`kanban_decompose`),永远套同一个流。要 OpenClaw 式「看着消息现想该干啥」就缺这一环。
2. **无能力网格**:固定流写死了角色/资源。一旦让消息走现场规划,「这条消息能碰哪些 skill/mcp/plugin/workflow」就成了问题 —— 全部内部资源是个池子,**不能无差别暴露给任意 IM 消息**(尤其不可信来源 + prompt injection)。

> **入站 = 第 5 个卡源**(card-sources.md 现有 4 源:① OC chat→Hermes拆 / ② CC意图→plan_commit / ③ workflow→cron / ④ 手动)。本 ADR 给第 5 源补「该用哪个规划脑 + 能碰哪些资源」。

## 关键洞:权限/网格/匹配引擎 OC 已建好,只缺薄路由器

创始人担心「权限管理/网格管理/匹配是大工程」——**这工程 OC 自己早建好了**,本 ADR 零自造、全复用:

| 能力 | 已有件 | 怎么复用 |
|---|---|---|
| **资源池 + label 匹配**(网格) | `team/core/resources.yaml`(带 labels 的资源注册表)+ `roster_resolver.select_resources(selector)` —— and/or/not/通配/特异度的 selector 引擎(同 **ABAC / Cedar / Istio AuthorizationPolicy** 的标签匹配;★注意**不是 K8s RBAC**——RBAC 按名枚举、无 label selector,业界常见误解)| router 选**路由目标 profile**,该 profile 的 `resolve_resources` 即其能力子集(选目标=选能力) |
| **能力面门**(principal×role→工具) | `surface.py`:`(principal, role)→{HAND_SURFACE\|COCKPIT_SURFACE}`,失明守 ADR-0011 | 信任级映射到 principal/role → 既有面门决定意图工具可见性 |
| **现场规划脑** | `plan_tools.prepare_goal(goal)` → 原生 `hermes_cli.kanban_decompose`(系统唯一自动拆解器)| 开放式消息 → `prepare_goal(消息文本, scope)` → 卡 DAG(不执行) |
| **门控** | HITL 蓝图(7 硬门 + 结构性安全:手容器够不到 push/花钱/prod 凭证)+ 撞门 `kanban_block` | 高风险/不可信 → 撞门 → 创始人 |

→ **新增的只有**:① 一个薄 `router.py`(认证+分类)② 一张声明式 `policy.yaml`(信任级→scope / intent→模式 / 信任×风险→门)。约 100~150 行 glue,零新引擎。

## 业界对照(OpenClaw binding / LangBot pipeline,源码级核实 2026-06-23)

**深层共识(两套成熟系统都这样,且都刻意【不】自造 per-message 权限引擎)= 本设计的核心依据:**
> **能力 scope 挂在【路由目标】上,不挂在单独的 per-message ACL。选目标 = 选能力集。**
- **OpenClaw**:路由到 **agent** —— agent 自带 `tools.allow/deny` + `sandbox`(off/all/categories,Docker)+ 独立 auth profile/model。binding 只**选哪个 agent**(进而哪套预挂权限),binding 本身不带工具 scoping。[gateway/config-agents, gateway/security]
- **LangBot**(源码核实,官方文档过时):路由到 **pipeline** —— pipeline 自带 `bound_plugins` + `bound_mcp_servers` + runner(模型/脑)。选 pipeline = 选能力集。[pipelinemgr.py]

**直接可搬的两件:**
1. **路由表形态**(选 fixed workflow vs 交 Hermes):**LangBot 的 attribute-rule 表最贴** —— `resolve_pipeline_uuid()`:规则有序、首匹配胜、`use_pipeline_uuid` 兜底、`__discard__` 丢弃噪音(`launcher_type/launcher_id/message_content/message_has_element` × `eq/contains/regex`)。OC 版 = 规则命中 → 固定 workflow;**default 兜底 = Hermes 现场规划**;噪音 → 丢弃。OpenClaw 的"最具体优先(peer→guild→…→default)"= OC selector 特异度(`_specificity`),按身份路由时借它。
2. **访问控制门**:LangBot `bansess` 是一个一等公民 stage —— `trigger.access-control.mode: whitelist|blacklist` + 条目 `group_*`/`person_*`/`<type>_<id>`/`*_<id>`,早短路。**直接搬成 OC 的信任门**(白/黑名单 by im+chat_id+sender)。

**防护(从 OpenClaw 借):** 不可信外部文本喂 LLM 前用 `<<<EXTERNAL_UNTRUSTED_CONTENT>>>` 包裹 + 模板 token 消毒(prompt-injection,多数 IM 桥都漏)。

**两者都明说的红线(对我的安全立场关键):** in-process scoping **不是**硬多租隔离 —— OpenClaw 原话"单 Gateway 一个可信边界,对抗用户请拆独立 gateway/凭证/OS 用户"。→ **对抗性来源不能只靠 scope;靠 OC 既有结构性安全(worker 容器够不到 push/花钱/prod 凭证,ADR-0011/安全分区)+ OS 隔离兜底。** 本 ADR 的 scope 是"最小权限 + 减 blast radius",不冒充硬隔离。

**MCP authorization(2026):** 协议级工具 scoping 仍早期 → 不依赖;用 OC 既有 selector/surface 在**应用层**选 bundle,是更成熟的落法(与上面两系统一致:在应用层选目标,不靠协议层)。

## 方案:5 层流水线(全 glue,骑既有引擎)

```
IM 消息(inbox item:chat_id/sender/is_group/text/links/images)
  │
  ▼ ① 路由器 router.py(NEW,薄)
  │   认证:source(im,chat_id,sender) → 信任级 trust ∈ {founder, trusted, semi, untrusted}
  │   分类:content → intent(规则优先 + 可选 LLM-router 兜底,复用 routing 思路)
  │   → request context = {principal, trust, project, scope_selector, plan_mode, risk}
  │
  ▼ ② 能力包 = 路由目标本身(REUSE:gen-profiles 已给每个 profile 解析好资源集)
  │   ★不单独算 scope —— router 选的 (profile/workflow) 本身就是能力包(它的 resolve_resources 已定)。
  │   trust → 选哪个 bundle(untrusted→只读研究 profile / founder→宽 profile)。
  │   = OpenClaw 选 agent / LangBot 选 pipeline 同构:选目标 = 选能力。零新引擎、零 per-message ACL。
  │
  ▼ ③ 规划(双模,policy 决定;均把 ② 选的 profile 当 assignee/能力包)
  │   · fixed   :intent 命中已知模式 → workflow.py instantiate <flow>(现状,快/稳/可预期)
  │   · dynamic :开放式 → plan_tools.prepare_goal(text, board, assignee=<②的profile>)
  │             → 原生 decompose 在该 profile 能力包内拆 → 卡 DAG(不执行;dispatcher 领)
  │   ★喂 LLM 前:外部文本用 <<<EXTERNAL_UNTRUSTED_CONTENT>>> 包裹(借 OpenClaw,防注入)
  │
  ▼ ④ 执行门(RE-INTRODUCE,plan_tools 点名:已有自治 worker)
  │   信任×风险矩阵:低危+可信 → auto(claude -p worker 领)
  │                   高危|untrusted|高权限|撞7门 → HITL(卡 sticky-block,等创始人 webui 放行)
  │   7 硬门(merge/push·deploy·money·external-send·creds·destructive·stack)永远 HITL
  │   结构性安全兜底:worker 容器够不到不可逆操作(已有,blast radius 有界)
  │
  ▼ ⑤ 执行(REUSE:dispatcher + claude -p worker / 交互 CC)
```

### 数据结构(接口契约)
- **inbox item**(连接器写,已有)→ 加 router 读的来源字段(chat_id/sender/is_group 已有)。
- **request context**(router 产出):`{principal, trust, project, scope_selector, plan_mode, workflow?, risk}`。
- **policy.yaml**(声明式,唯一真相;形态借 LangBot bansess + 路由规则):
  - `access_control`: `{mode: whitelist|blacklist, list: [im:*, im:chat_id, im:chat_id/sender, ...]}` —— 信任门(白/黑名单),不在名单 → 丢弃(`__discard__`)。
  - `trust_tiers`: 有序规则 source(im+chat_id+sender)→ trust ∈ {founder,trusted,semi,untrusted}(首匹配胜)。
  - `routes`: 有序规则 content(contains/regex)→ {plan_mode: fixed|dynamic, workflow?, risk};**default 兜底 = dynamic(交 Hermes 现场拆)**。
  - `bundles`: trust → **profile 名**(= 能力包;router 选它当 fixed-flow 角色或 dynamic 的 assignee)。
  - `gate`: trust × risk → auto|hitl(+ 7 硬门永久 hitl)。

## 后果

- **落位**:`external/mcp/inbound/router.py` + `external/mcp/inbound/policy.yaml`(声明式策略)+ 消费者改为「先过 router → 按 plan_mode 落卡」。
- **入站成为受治理的第 5 卡源**:有规划脑选择(固定流/现场拆)+ 能力网格(scope)+ 门(信任×风险),不再是"全进一个流、写死角色"。
- **零自造引擎**:资源匹配=roster_resolver selector、面门=surface、规划=prepare_goal、门=HITL 7 门 —— 全复用;新增仅 router(薄)+ policy(表)。
- **OpenClaw 同构**:router = Binding(最具体优先 = selector 特异度);LangBot pipeline = 本流水线。
- **安全立场**:不可信外部输入 → 收窄 bundle(无写/无 7 门工具)+ 高风险 HITL + 结构性兜底(worker 容器拓扑隔离 > 策略 ACL,Zentera/Claude-auto-mode 同理)。prompt-injection 不能让一条群消息触发 push/花钱/删数据。
- **★安全硬不变式 = Meta「Rule of Two」(写成 CI 规则,OC as-code 风格)**:任一 `(来源信任级 × 路由目标 bundle)` 组合若同时满足三条腿——[A 处理不可信输入]+[B 接触敏感数据/写]+[C 改状态或对外发]——则**禁自治**,强制 HITL(或 dual-LLM 隔离)。= Lethal Trifecta 去一条腿。落地:`policy.yaml` 的组合 + bundle 解析出的工具集跑一个 trifecta-check,撞三腿即编译失败/强制 hitl。信任梯子语义对标 **CSA L1 只读 → L2 建议要批 → L3 护栏内执行 → L4 域内自治**。
- **门由设计者定、不由模型自决**(CSA/微软硬要求):门是**编排器里的确定性规则**(router/consumer 代码),不是喂模型的提示词。「置信/风险→门」业界公认无现成件,是本设计唯一手搭的一条阈值 glue。
- **代价**:多一张 policy 表(信任级要人工标定哪个群/人是什么信任);LLM-router 兜底分类有成本(可选,默认规则优先)。
- **分期**:本 ADR 落 ① router + ② 能力门 + ③ 双模规划(dynamic 用 prepare_goal)+ ④ 基础门(信任×风险 + 7 门),先用规则分类;LLM-intent 兜底、细粒度 per-resource ACL 留后。
- **复查 tripwire**:若 prepare_goal 现场拆解对短消息质量差(decompose 设计给 repo-goal 非 IM 闲聊)→ 回退该 intent 到固定流;若 policy 表膨胀难维护 → 收敛信任级数量。
- **设计文档**:本系统**尚未建成**,按 0022/0026 纪律不预写 `docs/design/`;accept+建成后补 `docs/design/im-inbound-routing.md` 回填 design_refs。

> 注:决策档案,非现状参考。现状看 `docs/design/`;本文过期会加历史 banner。
