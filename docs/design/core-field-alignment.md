---
doc: design
title: "core 字段对齐三协议(Agent Skills / MCP / A2A)— 决策记录 + 分步执行计划"
status: current
last_reconciled: "2026-06-24"
---

# core 字段对齐三协议 — 决策记录 + 执行计划

> 状态:landed。依据:[`../reference/agent-standard-protocols.md`](../reference/agent-standard-protocols.md)(三协议字段权威学习文档)· [`resource-model.md`](resource-model.md)(资源模型 三层/两族/两模式)。

> **目标(创始人钦定)**:core 两文件的**字段与业界协议完全对齐**——能用协议字段就用协议的**确切名字+结构**;
> 只为 OC 自身架构/功能,在协议**没有**的地方加字段,且这些扩展走**协议自带的扩展槽**或带命名空间。
> 协议字段真相源见 [`agent-standard-protocols.md`](../reference/agent-standard-protocols.md)。

## 1. 字段设计铁律(每个字段过这条决策树)

```
这个字段……
├─ 标准协议里有同义的?     → 用标准的【确切名字 + 结构】(summary→description, category→tags, meta→metadata)
├─ 是 OC 专属概念?
│   ├─ 标准有扩展槽能放?    → 放进去(Agent Skills metadata / MCP annotations / A2A capabilities.extensions / K8s labels)
│   └─ 没有合适槽?          → 加【命名空间前缀】字段(oc:… / x-oc-…),文档标"非协议扩展"
└─ 现在根本没用?           → 不加(拒绝空壳标准字段;反例=现 descriptor.skills 空壳)
```

**层级原则**:**top-level 只放协议标准字段;OC 自造分类(含 `kind`)全进 `labels`;松散元数据进标准 `metadata` 槽。** 越顶层越必须对齐(越多工具/手直接读)。

## 2. 双向校验结论(摘要)

映射:`resources.skill`↔Agent Skills · `resources.mcp`↔MCP · `roster.角色`↔A2A AgentCard(A2A 是**角色面**,不在 resources)。

- **对齐的(留,可能改名)**:name · description · transport · endpoint · license · skills/capabilities/securitySchemes(A2A 名,但 OC 实测空)。
- **OC 自造越界的**:`kind` 枚举(→labels)· `invoke`/`targets`/`ref`(删)· `category`(→tags)· `url`/`source`/`note`(→metadata)· per-resource `marketplace`(删,名字前缀已含)· `substrate`(→labels)· `descriptor.summary`(→description 改名)。
- **协议有 OC 缺的**:Agent Skills 的 `compatibility`/`allowed-tools`/`metadata`;A2A AgentSkill 的 `examples`;A2A AgentCard 的网络字段(url/protocolVersion/version/provider/documentationUrl/default*Modes/signatures —— **发布 A2A 端点才加,不提前空壳**)。
- **跨文件错位检查**:两文件职责**没放错**(resources=能力目录、roster=角色+绑定;auth 正确分两层)。要动的是命名(summary→description)、派生(card.skills 从 `bind ⋈ resources` 生成)、以及认清 "skill" 是 Agent Skills/A2A **两标准自带的同名异义**(不靠改名,靠文档+分层)。

## 3. 最终字段定稿

### A. `resources.yaml`(每条资源)
| 区 | 字段 | 来源 |
|---|---|---|
| **top(协议标准)** | `name` · `description` | Agent Skills/MCP/通用 |
| | `transport` · `endpoint` · `identity` | MCP(kind=mcp 专属;identity=OC cred 引用,连接必需)|
| | `license` ·(可选)`compatibility` ·(可选)`allowed-tools` | Agent Skills(skill/plugin)|
| **labels(OC 分类)** | `kind`(skill/mcp/cli/cc-plugin/toolset)· `hand` · `project` · `division` · `tags[]` · `substrate?` | OC 分类(K8s labels 扩展槽)|
| **metadata(标准扩展槽)** | `source`(=url+ref+source 合一)· `note` | Agent Skills metadata |
| **删** | `invoke` · `targets` · `ref` · `marketplace`(每条)· `category`(→tags)· `url`(→metadata)| — |
| **移出** | 顶层 `marketplaces` → `hands.yaml.claude-code`(CC 专属机制)| — |

### B. `roster.yaml`(角色 + 文件层)
| 区 | 字段 | 来源 |
|---|---|---|
| **file-level(OC 编译/组合)** | `team` · `axes` · `defaults` · `bindings`(give/select/remove)| OC + K8s selector |
| **role top(A2A 标准)** | `name` · `description`(← 原 `descriptor.summary`)| A2A AgentCard |
| **role labels(OC 分类)** | `hand` · `project` · `division` · `tier` · `autonomy` | OC(K8s labels)|
| **role OC 字段(无 A2A 槽)** | `model` · `bind`(resourceRef[],含 `allow`)·(可选)`disabled_toolsets` | OC 运行/绑定 |
| **删存储 → 派生** | `descriptor.{skills,capabilities,securitySchemes}`(空壳)→ 渲染 A2A card 时从 `bind ⋈ resources` 生成 | A2A(派生)|
| **塌缩** | `descriptor` 包装壳 → 扁平 `description` | — |
| **暂不加** | A2A 网络字段(url/protocolVersion/…)| 发布 A2A 才加 |

> **substrate vs tier 不重合**:`tier`(core/optional)只在 roster 角色(装配策略);`substrate` 只在 resources 底座(基础设施标);不同实体、不同文件。

## 4. 分步执行 + 测试计划

**通则**:每 Phase = 一个可独立验收、可回滚的提交;改完跑该 Phase 的**测试门**;全 Phase 落完再**一次性部署**。高风险(kind 移位)单独隔离一刀。

**测试门工具(CI 同款)**:
```
ROSTER=team/scripts/roster_resolver.py · MANI=manifest.py · PROJ=projector.py · MAT=materialize.py
GATE: python3 team/scripts/validate_roster.py --regen          # E5 + 全量 .gen 比对
GW:   python3 external/gateway/agentgateway/gen-gateway-config.py --selftest
DRIFT:python3 team/scripts/check_doc_drift.py
全套: roster_resolver/manifest/projector/materialize/reverse-import/routing/resource_pk/gateway
      /validate_roster --regen/check_doc_drift/selftest_team/selftest_projector + gen-team.sh
```

| Phase | 改什么 | 主要读取点 | 测试门 | 风险 |
|---|---|---|---|---|
| **0 基线** | 跑全套绿 + 记当前 commit(回滚点)| — | 全套绿 | — |
| **1 roster: descriptor→description** | roster.schema 塌 descriptor 为 `description`;删空壳 skills/capabilities/securitySchemes;roster.yaml 30 角色 `summary`→`description` | `roster_resolver`(render_hermes_description / A2A 渲染)· `manifest`(routing_description)· gen-profiles(描述喂路由)| ROSTER selftest · GATE · selftest_team · MANI · PROJ | 中(改 A2A 渲染)|
| **2 resources: 删死字段 + metadata** | 删 invoke/targets/ref/per-marketplace;url/source/note→`metadata`;schema 加 metadata、删上述 | gen-portal-view · tools_view · materialize | GATE · GW · MAT · gen-portal | 低(纯删/降)|
| **3 resources: kind→labels.kind** ⚠️ | 加 accessor `res_kind(r)`(读 labels.kind);70 资源 kind→labels.kind;schema 移位;**全 kind 读点改 accessor** | gen-gateway · materialize · roster_resolver · checkup · 所有 `r["kind"]` | **全套**(kind 承重)| **高(隔离一刀)** |
| **4 resources: substrate→labels.substrate + category→labels.tags** | 3 底座 substrate→labels;category→labels.tags;读点改(E5/gateway/checkup 读 substrate;tools_view 读 category)| validate_roster(E5)· gateway · checkup · roster_resolver | GATE · GW · checkup · 全套 | 中 |
| **5 marketplaces→hands.yaml** | 顶层 marketplaces→hands.yaml.claude-code;materialize/roster_resolver/gen-portal 读点改 | materialize · roster_resolver · gen-portal | MAT · install-team plugin 路径 · GATE | 中 |
| **6 封后门 + schema 终稿 + 清措辞** | resources/roster item `additionalProperties: false`;清 schema 描述里"公民/1.5"自造词 | — | GATE(有残留字段即红)· DRIFT · 全套 | 低(但 catches 残留)|
| **7(可选,发布 A2A 才做)** | card.skills 从 bind⋈resources 派生 + 补 AgentCard 网络字段 | A2A 渲染 | ROSTER · selftest_team | 缓做 |
| **部署** | push master → live pull → `install-team`(读新 core)→ regen gateway config → 重启大脑 | — | roster_query=N角色 · gateway live 探各 profile 收窄 · officer/frontend 路径 | 末步 |

### 每 Phase 的回滚
每 Phase 独立提交;失败 `git revert <phase-commit>` 即回退该刀,不影响前序。Phase 3(kind)前留 accessor shim = 数据与读点解耦,半路可停。

### 反杂质红线(沿用)
- top-level 只进协议字段;OC 分类只进 labels;不为"协议完整"加空壳字段。
- 不动 `roster.v1.json`(真 legacy 投影);不碰 `team/reference/`(vendored)。
- 每 Phase 必过 GATE(validate_roster --regen)——它比对全量 .gen,漏改即红。


## ✅ 落地完成(2026-06-24)

Phase 1-6 全部落地、每刀全套测试绿(Phase 7 A2A 网络字段缓做:card.skills 派生早已实现于 P5)。最终态:
- **resources 顶层只剩协议字段**:name · description · transport · endpoint · identity · license · metadata;OC 分类(kind/hand/project/division/tier/tags/substrate)全在 **labels**;`additionalProperties:false` 封死。
- **roster 角色**:`descriptor` 塌成扁平 `description`(=A2A AgentCard.description=路由串);card.skills 由 bind⋈resources 派生不存。
- **marketplaces** 移 hands.yaml.claude-code(CC 专属)。
- kind/substrate 真相源=labels.*;load_resources 归一化回升供只读消费者(normalize=False 供 schema 校验)。

## 5. 关联
- 标准依据:[`agent-standard-protocols.md`](../reference/agent-standard-protocols.md)(三协议字段表)。
- 模型:[`resource-model.md`](resource-model.md)(底座/资源/profile · 两族 · 两模式)。
- 落地后更新:resource-model §2/§9 字段表对齐本定稿。
