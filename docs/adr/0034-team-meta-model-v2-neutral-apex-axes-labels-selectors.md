---
id: "0034"
title: "team 元模型 v2 —— 中立顶点 + 2 硬轴 + 标签 + selector 绑定 + A2A 名片"
status: accepted
date: 2026-06-20
decision: "把 team/ 重构成平台中立顶点:profile 是节点,资源(skill/mcp/plugin/toolset)经 selector 绑定+编译期压平挂到节点;只保留 hand+project 两根硬轴(改它资源解析变),其余维度(division/tier/autonomy)降为扁平标签;role 能力面用 A2A-native 描述符单源,编译期渲染成 Hermes description 字符串 + A2A Agent Card;Hermes 降为与 cc/codex 平级的一个物化 adapter;删 spawn;persona env-var 换成 role 的能力清单端点。"
why: "v0.1.0 team 尚未真用,趁早奔最佳终态:把散落的维度/特例(division_plugins/defaults.plugins/per-role + spawn + 按实例绑 persona)收敛成一套借自 OS/分布式的通用机制(namespace 判据 + K8s 标签/selector/RBAC + OverlayFS 继承 + capability 委派),既补行业空白(组级共享+覆盖),又对齐唯一事实标准(A2A Agent Card),保持可移植不锁死、可扩展兼容未来框架。"
design_refs: ["team-meta-model", "team-roster", "platform-projection", "control-plane"]
superseded_by: null
related_to: ["0007", "0011", "0013", "0016", "0019", "0021", "0024", "0029"]
---

# 0034. team 元模型 v2 —— 中立顶点 + 2 硬轴 + 标签 + selector 绑定 + A2A 名片

> **一句话(Y-statement)**:在 v0.1.0 team 尚未真用、可大胆重构的 context 下,面对"正交维度/资源执行器/从属/资源 scope 交织"的复杂题,我们决定把 team/ 做成**平台中立顶点 + 2 硬轴(hand·project)+ 开放标签 + selector 资源绑定 + A2A-native 描述符**,放弃"按实例绑 persona / division_plugins 等特例 / spawn 字段 / 把 Hermes 当特权中心"的旧形态,以达成**简洁·通用·可扩展·复用业界·不锁死**,接受**一次几乎触及每个自研一级目录的大重构成本**。

## 为什么 / 取舍

旧 team 把多件本质不同的事捆在一起:维度(division/tier/autonomy/spawn)与资源分配特例(`defaults.plugins` / `division_plugins` / per-role)并列写在 roster;"谁能编排/谁失明"靠 `OC_MCP_PERSONA` 环境变量按实例绑;Hermes 被当成特权投影中心。结果是:加资源要改 N 处、spawn 是没人读的死字段、partner 共用实例无法单独收权、Hermes 锁死了 team 的可移植性。

OS / 分布式系统几十年前就解过这道"多租户分层资源 scope"题。本决策**借而不造**:

| 借来的思想 | 解 team 的哪一面 |
|---|---|
| **Linux namespace 判据**(改它资源 resolve 是否变) | 判定硬轴:只有 hand·project 合格,其余降标签 |
| **K8s 标签 + selector** | 扩展性:未来新维度=加标签,selector 照常工作,零重构 |
| **K8s RBAC(Role/Binding/作用域)** | 资源 scope:资源声明 selector → 编译期绑到匹配 profile;全局 vs 项目级 = ClusterRole vs namespaced |
| **OverlayFS 联合挂载** | 组级共享 + 个体覆盖:`defaults`→`division`→`role` 三层就近覆盖,三特例合一 |
| **capability 委派(seL4)** | orchestrator 只能把自己 scope 内的能力派成子卡(失明/最小权限的底座) |
| **A2A Agent Card** | 单 agent 能力描述的唯一事实标准:role 编译期可导出成 Card,恒等映射,接任何未来框架 |
| **编译器多后端 / 六边形 adapter** | Hermes/cc/codex 全是平级 adapter,加一手=加一个 adapter(ruler 作通用后端,self 补缺) |

**8 条决策**:① 硬轴只留 hand+project,其余降扁平标签;② 资源经 selector 绑定+编译期压平,替掉三特例;③ role 能力面 A2A-native 单源→Hermes string + Agent Card;④ 组织树=派生视图不存储、删 spawn(继承靠 selector 编译期、委派靠原生卡树);⑤ team/ 中立顶点、Hermes 降平级 adapter、ruler 留后端;⑥ greenfield 重写 roster 删 v1;⑦ `OC_MCP_PERSONA` env-var 下掉,换 role 的能力清单端点(role-in-URL + principal);⑧ "部分可见"拆成 能力scope(role) / 强制(hand) / 审计(principal) 三正交关注点。

**不变式(必须保,只换实现):** ADR 0011 计划一致性/失明(变成"能力 scope 缺席"非 env-var)· ADR 0009/0010 大脑单写者/手只 report · ADR 0016 description 即路由面 · ADR 0021 reflux 回流(worker 保留 learn_deposit/recall)· ADR 0019 workflow role 绑定 · ADR 0024 项目级能力覆盖。

**四条防误读(连审计 agent 都误读过,显式钉死):** selector 只在编译期、运行期不可见(无投影维度爆炸);⑤ 只指 team/ authoring 中立,Hermes 作脑/单写者的**运行时角色一行不动**;⑦ 能力 scope 由 role 决定、principal 只管审计(不缩 worker 的 reflux 可达);③ string 与 Card 同源派生、不可能漂移(CI 锁同源)。

## 后果

- **好**:一套通用机制替掉一堆特例+死字段;加资源/加手/加维度都局部化;补"组级共享+覆盖"行业空白;对齐 A2A;team/ 不再锁死 Hermes。
- **坏/代价**:一次大重构,几乎触及每个自研一级目录(team/ · brain-mcp/ · workflows/ · docs/ · e2e/ · .github/);greenfield 重写 roster,无向后兼容。
- **缓释**:执行清单以《保功能契约表》为第一节(10 个真功能逐条钉新家+验证它的 test);每阶段 selftest + e2e 保功能;运行时 100% 原生不动。
- **改了哪些设计章节(=`design_refs`)**:新增 `docs/design/team-meta-model.md`;accept 时同步更新 `team-roster.md` / `platform-projection.md` / `control-plane.md`(CI 守回指)。
- **后续**:详尽分阶段执行见 `docs/design/team-refactor-v2-execution-plan.md`。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`;本文过期会被加历史 banner。
