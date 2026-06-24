---
id: "0048"
title: "两使用模式 — 严格度随自治度(A严/B松)+ squad↔roster 边界 + B→A 上匝道"
status: accepted
date: 2026-06-24
decision: "OC 的 team 有两种本质不同的使用模式,**严格约束只施加在自动化那一侧**:① **Mode A · 自闭环自动化**(系统驱动:cto 路由 → spawn worker;没人在中间,**系统**闭'路由→环境就绪'环)→ **强制严格**:profile 自包含 + 路由绑资源分发 + 自闭环,真相在 **roster**(as-code,全局,ADR 0047);② **Mode B · 人手工 + 团队增强**(人驱动:在 CC/Codex 里手工开发,/team 只做咨询/推荐增强;**人**闭环、随手补缺)→ **允许松**:ad-hoc 独立 enable 1.5 公民为**一等公民**,真相在 **squad/本地**(per-project,人 toggle)。两模式经 **squad↔roster 天然隔离**(B 的 ad-hoc 进不了 roster 真相),**P6 反向投射 / learn-promote 是唯一有门的 B→A 上匝道**(人手工试出的东西要进自动化,必经此门入 profile)。故:ADR 0047 的'profile 自包含 + 路由绑分发'严格不变式**作用域 = Mode A**,不是普世;Mode B 的 ad-hoc 是正常工作方式、不是临时实验,promote 是可选不是义务。通用于所有 L2(Codex 等)。"
why: "讨论资源分发严格度时定位到根:**严格不是 OC 的偏好,是自动化的硬要求——环靠谁闭,决定能多松。** Mode A 没人在中间,系统必须自己保证'派给谁、谁就有完整环境' → 路由与资源分发必须绑死自闭(否则 worker 落地撞门/缺能力);Mode B 有人在环,人来补缺 → 松就够、且业界普遍(CC `claude plugin install` 用户级全局是常态)。把'必须 profile-bound'当普世会犯两个错:(1)堵死人手工开发的便利(实验摩擦);(2)与 L2 平台原生松模型对抗。解=承认两模式 + 用既有结构隔离:**这两模式不是新机器,就是 squad(B 松运行态)和 roster(A 严真相)的分界**——squad 四槽细粒度 toggle 对人手工恰当、roster 严格对自动化必需;P6/learn-promote 是单向有门桥。这样'自由试、入册留'闭环健康:不堵便利(B 一等公民)、不漂移(进 A 必过门)。配 ADR 0047 = 抽象(三层/自包含),本 ADR = 使用模式/治理(严格度作用域),互补。"
design_refs: ["resource-model", "resource-model-execution-plan"]
depends_on: ["0047", "0046", "0039", "0011"]
related_to: ["0009", "0021", "0024", "0038"]
deciders: [founder, architect]
tags: [usage-modes, autonomy, strictness, squad, roster, reverse-projection, governance, glue-only]
agent: architect
model: claude-opus-4-8
session: "2026-06-24 路由面治理梳理 → 两使用模式 + 严格度随自治度 + squad/roster 边界"
---

# 0048. 两使用模式 — 严格度随自治度

> 决议来自 [`resource-model.md`](../design/resource-model.md) §5-7;落地见 [`resource-model-execution-plan.md`](../design/resource-model-execution-plan.md)。

## Y-statement

在 _OC 既要做完全自动化的 team 编排、又不想牺牲"人在 CC/Codex 手工开发"的便利_ 的语境下,面对
_'1.5 公民必须 profile-bound 还是可独立分发'这个看似矛盾的政策_,我们决定 _承认两种使用模式并让严格度随'谁闭环'走:
Mode A(系统闭环·自动化)严、Mode B(人闭环·手工增强)松,经 squad↔roster 隔离、P6 为 B→A 有门上匝道_,放弃
_'profile-bound 普世铁律'(堵 B 便利)与'全程松'(A 漂移失自动化)_,以达成 _A 自闭环可自动化 + B 自由手工 + 二者不互污染_,
接受 _需明确 squad(B)/roster(A) 语义边界 + 严格不变式标注作用域 = Mode A_。

## 为什么 / 取舍

**两模式对照:**

| | Mode A 自闭环自动化 | Mode B 人手工+增强 |
|---|---|---|
| 谁驱动 | 系统(cto 路由 spawn) | 人(CC/Codex 手工) |
| 谁闭环 | **系统** | **人** |
| 约束 | **严**(profile 自包含·路由绑分发) | **松**(ad-hoc enable 一等公民) |
| 真相 | **roster**(全局 as-code) | **squad/本地**(per-project) |
| 团队 | 编排主体 | 增强项(可不用) |

**核心取舍:严格度随自治度。** 自动化无人在环 → 系统必须自闭"路由→环境" → 严;人手工有人在环 → 人补缺 → 松。**这是自动化的硬要求,不是偏好。**

**用既有结构隔离(不造新机器):** Mode A 真相=roster,Mode B 运行态=squad;**P6/learn-promote = 唯一有门 B→A 上匝道**。B 的 ad-hoc 留 squad/本地、进不了 roster,除非过 P6。→ **squad-vs-roster 的拆分是两模式边界=特性,不是断点。**

**取舍:**
- **为什么不普世 profile-bound**:堵死 CC 手工实验便利(业界常态),且对抗 L2 原生松模型。
- **为什么不全程松**:A 模式松 = 路由了但环境没保证 = 自动化失效 + roster 漂移。
- **为什么 P6 是门**:实测盲灌路由/能力降准确率(team-roster §197);B→A 必须人审、一条一条(ADR 0046)。

## 后果

- **好**:① A 自闭环可真自动化(路由=分发=provision);② B 自由手工不被纪律暴政堵(ad-hoc 一等公民);③ 二者经 squad↔roster + P6 单向门隔离,不互污染;④ "自由试、入册留"健康闭环(P6 从锦上添花变闭环必需件)。
- **代价**:① 需明确 squad(B 运行态)vs roster(A 真相)语义;② ADR 0047 严格不变式要标"作用域 = Mode A";③ Codex 等 L2 squad 机制不同(装 enabled .toml、无 live 门),二分一样但物化各异。
- **后续**:见 [`resource-model-execution-plan.md`](../design/resource-model-execution-plan.md)。

## 关联
- design:[`resource-model.md`](../design/resource-model.md)(§5-7)。
- ADR:0047(三层/自包含 = 本 ADR 严格度的作用对象)· 0046(P6 反向投射 = B→A 上匝道)· 0039(每项目 squad)· 0011(手失明)· 0021(reflux/learn,B→A 另一支)· 0038(/team↔/work)。
