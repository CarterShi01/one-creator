---
doc: design
title: "资源模型落地改造计划(ADR 0047/0048)— gateway 收窄 · squad 语义 · Mode-A 供给 · 不变式守门"
adrs: ["0047", "0048"]
last_reconciled: "2026-06-24"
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
| **E6** base profile 显式化 | OC 假肢基线归一 base profile | 🔲 **轻量/可选** | 假肢=command(非 resource),不在 E5 孤儿检查内、非强约束必需;uniformity 优化,待需要归位(P7 常驻基线已能用)|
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
