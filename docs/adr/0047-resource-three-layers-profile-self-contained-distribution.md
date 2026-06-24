---
id: "0047"
title: "资源三层模型(底座/资源/profile)+ profile 自包含分发 + gateway per-profile 工具收窄"
status: accepted
date: 2026-06-24
decision: "把 OC 的能力抽象钉成三层:① **底座(substrate)**=普遍前提(brain-mcp 控制面 · agentgateway 聚合点 · 引擎二进制 claude/codex/gh · db · 引擎原生 toolset),不进 roster、不 enable、不分发,起一次给所有手共享;② **资源(citizens)**=per-profile 可变,分两族——**内容件**(skill/plugin/workflow/rules,**拷进 profile**)+ **服务件**(leaf mcp 如 a-browser/lark,**profile 持指针**,运行实例独立部署);③ **profile**=携带资源的 agent。**profile = 路由+资源分发+原子供给的统一基本单元**:它**自包含其资源声明全集**(内容件嵌入 + 服务件指针),引用中心 DRY 源(resources.yaml,定义一次被引用、不每 profile 复制定义)、依赖共享底座——但运行所需的「知识」对 profile 完全自足(= A2A AgentCard 本质)。**1.5 公民从不 profile-less 持久存在,只随 profile 分发;独立存在的是底座与源注册表,二者都不是资源。** 配套:**agentgateway 必须按 profile 的 bound leaf 子集做 per-consumer 工具收窄**(virtual server/token scope),不把背后所有 leaf 工具全暴露给每个 client。"
why: "梳理路由面治理时连续证伪了几个直觉,逼出这套分层:(1)'1.5 公民全被 profile 包含'有反例——MCP server/cli 二进制/gateway/db 是**共享运行实例**,N profile 连同一个,没人含它(profile 只持指针);但反例不是推翻包含,而是分解出'声明(profile 含)vs 运行实例(底座,不含)'两层。(2)'必须通用存在'的 brain-mcp/gateway/引擎/db/toolset **不是某级公民**——叫公民会误导(公民=被 bind/squad/分发管理),它们是**底座**(普遍前提,不被管理)。判据=一条二分'普遍前提 vs per-profile 可变',不是编号。(3)'profile 是否分发基本单元'=是:agent 自包含能力声明是业界一致(A2A AgentCard/CrewAI/Letta/OpenAI Assistant 无一把能力声明独立于 agent 分发);自包含=可移植(撞使命'不锁死')+原子供给(路由 profile=供给其整个声明环境,分发单元=路由单元=provision 单元,没有'路由了但环境另配'的缝)。(4)gateway 单端点会把所有 leaf 工具铺平喂 LLM(撞 l2-platforms 约束④退化);分离端点时代靠 gen-profiles 写 bound mcp_servers 收窄,上 gateway 必须把这层搬进 gateway policy(业界 MCP gateway 都是 aggregate+per-consumer filter,不是全暴露)。"
design_refs: ["resource-model", "resource-model-execution-plan"]
depends_on: ["0034", "0036", "0044", "0024"]
related_to: ["0045", "0046", "0011", "0009"]
deciders: [founder, architect]
tags: [resource-model, substrate, profile, self-contained, distribution, gateway, narrowing, a2a, glue-only]
agent: architect
model: claude-opus-4-8
session: "2026-06-24 路由面治理梳理 → 资源三层模型 + profile 自包含分发 + gateway 工具收窄"
---

# 0047. 资源三层模型 + profile 自包含分发 + gateway 工具收窄

> 决议来自 [`resource-model.md`](../design/resource-model.md) §1-4;落地见 [`resource-model-execution-plan.md`](../design/resource-model-execution-plan.md)。

## Y-statement

在 _OC 要把"profile 路由"与"1.5 公民资源分发/运行"的层次理清、且不锁死、不让工具面铺平退化_ 的语境下,面对
_'1.5 公民是否全被 profile 包含''必须通用存在的算几级公民''profile 是不是分发基本单元''gateway 单端点丢了 per-profile 收窄'
四个纠缠的基础问题_,我们决定 _把能力抽象分成 底座(普遍前提·不管理)/ 资源(内容件含·服务件指针)/ profile(自包含分发单元),
并要求 gateway 按 profile bound leaf 子集 per-consumer 收窄_,放弃 _'全部塞进 profile''把底座当某级公民''gateway 全暴露'_,
以达成 _层次清晰 + 可移植(profile 自足)+ 原子供给(分发=路由=provision 单元)+ 工具面不退化_,接受 _需补 gateway 过滤层 +
squad/物化需对齐"内容件含/服务件指针"_。

## 为什么 / 取舍

**三层判据(一条二分):**

| 层 | 判据 | 被管理? |
|---|---|---|
| 底座 substrate | 普遍前提(成为一只 OC 手的条件) | ❌ 不进 roster/不 enable/不分发 |
| 资源 citizens | per-profile 可变(绑/不绑、开/不开) | ✅ bind/squad/分发 |
| profile | 携带资源的 agent | 是被管理单元 |

**资源两族(包含关系):** 内容件(拷进 profile,随它分发)/ 服务件(profile 持指针,运行实例独立=底座侧)。判据在数据:有 `transport/endpoint` = 服务件。

**取舍:**
- **为什么 profile 自包含**:可移植(=A2A AgentCard)+ 原子供给。资源若独立于 profile 分发,profile 不自足、移植要外部拼装 → 锁死。
- **为什么底座不是公民**:它不被 bind/squad/分发;叫"0 级公民"会拉它进资源管理模型(错)。二分 = 普遍前提 vs per-profile 可变。
- **为什么 gateway 必须收窄**:不收窄 = 所有 leaf 工具铺平 → LLM 退化(l2-platforms §4)。gateway(底座)兑现 profile 持的 bound leaf 子集指针为收窄视图。
- **不破 DRY**:`resources.yaml` 是源(定义一次),profile 是分发单元(物化 resolve 后声明);不是每 profile 复制定义。

## 后果

- **好**:① 层次清晰(底座/资源/profile,各管各);② profile 自足可移植(撞使命);③ 路由=分发=provision 同一单元,无"路由了环境另配"缝;④ gateway N+M 省维护面 **且** 工具面不退化(per-consumer 收窄)。
- **代价**:① gateway 需补 per-profile 过滤层(virtual server/token);② squad/物化需明确"内容件含 vs 服务件指针";③ CC plugin 物理用户级全局,模型 profile-bound 干净但执行层 best-effort(honest 标注)。
- **后续**:见 [`resource-model-execution-plan.md`](../design/resource-model-execution-plan.md)。**配套 ADR 0048**(两模式:本 ADR 的"严格自包含"作用域 = Mode A 自动化)。

## 关联
- design:[`resource-model.md`](../design/resource-model.md)(§1-4)。
- ADR:0034(元模型 v2)· 0036(资源注册表/物化)· 0044(agentgateway)· 0024(能力联邦)· 0048(两模式,严格度作用域)· 0011(手失明,路由面 profile 粒度)。
