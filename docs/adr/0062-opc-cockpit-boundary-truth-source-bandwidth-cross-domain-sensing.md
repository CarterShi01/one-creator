---
id: "0062"
title: "OPC Cockpit 定稿边界:无源真相源归底层 · 带宽第一为纯设计原则 · 跨信任域单向 push 感知"
status: accepted
date: 2026-07-24
decision: "给 OPC Cockpit(docs/design/opc-cockpit.md)定三条边界宪法,治『上层面板与无界底层基建之间如何解耦、且不让面板退化成第三真相源或监控墙』:①【无源对象裁决 A】§7 一等对象里底层暂无真相源的(机会链 Opportunity/Bet/Experiment/Outcome),其 system-of-record 只能长在底层基建流程(idea-factory 侧机会域 / 未来 opportunity-store),不在 Cockpit 落地;底层没建到则 Cockpit 侧先留空(对象名先在、数据后接),底层建全再逐步接源——『Cockpit 不做第三真相源』对全部对象无一例外成立,有源的投影现状、无源的空占位等底层。②【带宽第一 B】带宽第一是纯设计原则、非运行时机制:不存在中央『冒头/salience 算法』,每个模块在设计时自行遵守 exception-first 保持精简;冰山越大上层越克制、人的单点才不成瓶颈——故只约束设计、不落地成代码。③【跨信任域感知 C】Cockpit 未来部署在北京公网、而大脑 Hermes 在私域,同步感知遵循安全铁律『门永远从私域往外开、不往里开:私域只出不进,公网只读不控』:私域主动 push 只读快照(metadata-only,绝不含记忆/凭证)到中立总线(复用已在用的 git——私域只需出站、不开入站端口,commit 时间即数据新鲜度/liveness),公网 Cockpit 只读那份快照;数据按刷新方式分两类(手动 commit / cron-live dump+push),写侧两种、读侧统一一份;控制侧=路由跳转指引,创始人经自身安全通道(tailnet)进私域操作,面板不回连私域。硬边界:tip 只投影不持真相、私域只出不进、公网只读不控。"
why: "第一性:上层面板贴创始人有限带宽、底层基建无界增长,二者必须解耦,否则面板可用性=底层各源可用性之乘积(idea-factory 在北京经手动 socat 中继会断、reflux v2 未验证),且无源对象无处安放。三条边界各斩一个耦合:①无源裁决划清『投影 vs 真相源』——projection 无法从不存在的源派生,硬塞会让 Cockpit 偷偷长成第三真相源(撞 tip 立身之本『遥控器不是数据库』);故对象名先行占位、真相源随底层基建长出再接。②带宽作原则而非机制,因『什么该冒头』贴每个创始人的注意力经济学、借不来也算不准,中央算法会僵化并随底层演进不断返工;让它约束设计比编码更抗变。③跨域用单向 push 而非公网拉,是安全逼出的唯一方向:让公网面板连进私域=把大脑的门(记忆/凭证/控制权)开到公网,违反私域纪律与 env 消毒纪律(大脑 .env 绝不带绕过 router 的键);git 当总线复用 OC 已验证的跨机 git 总线(CC↔Codex 交接 / notebook 备份),私域只需出站即满足『只出不进』,且 commit 时间自带 liveness(直接治 ADR-0059 记载的 gateway_scrape『建好从没被调度=死件』复发)。三条共识:Cockpit 是薄 glue、冰山露头的 tip,tip 以下全借。注:本 ADR 背书的是方向定稿,实现(opc/)未启动,故 opc-cockpit.md 的 status 仍 draft(current=现状真相须与代码对齐,ADR-0057)。"
design_refs: ["concept-hierarchy"]
deciders: [founder, architect]
project: "one-creator"
tags: [architecture, opc-cockpit, projection, truth-source, bandwidth, cross-domain, private-public-boundary, glue-only, sensing]
supersedes: null
superseded_by: null
depends_on: []
related_to: ["0058", "0059", "0003", "0020", "0022"]
kanban: ""
---

# 0062. OPC Cockpit 定稿边界(无源真相源 · 带宽为原则 · 跨域单向 push)

> **一句话(Y-statement)**:在"OPC Cockpit 定位为 tools 以上的业务抽象面、连接创始人 ↔ 无界底层基建,
> 方向将定稿但面临三处未决边界(底层无真相源的对象怎么办 / 带宽第一是原则还是机制 / 公网面板如何感知
> 私域大脑)"的背景下,面对"让面板退化成第三真相源或监控墙、或让公网连进私域拉数据"的风险,我们决定
> **定三条边界宪法**(无源真相源归底层+现留空 / 带宽第一为纯设计原则 / 跨域单向 push 只读快照经 git 总线),
> 放弃"projection 硬派生无源对象""中央冒头算法""公网面板反向拉私域",以达成**面板与底层解耦、私域安全
> 不外泄、复用既有 git 总线的 glue-only 感知**,接受**无源对象初期空占位 + 快照分钟级准实时(非秒级)**的代价。
> **硬边界:tip 只投影不持真相 · 私域只出不进 · 公网只读不控。**

## 为什么 / 取舍

| 议题 | 选中 | 放弃的 | 为什么放弃 |
|---|---|---|---|
| 无源对象(机会链) | 真相源归底层基建,Cockpit 名先行、数据留空 | projection 从现有系统硬派生 | 底层无源可派生,硬塞 = Cockpit 变第三真相源,撞 tip 立身之本 |
| 带宽第一 | 纯设计原则,约束每个模块保持精简 | 中央"冒头/salience 算法" | 什么该冒头贴每个创始人注意力、借不来算不准;算法僵化且随底层演进返工 |
| 跨域感知 | 私域单向 push 只读快照 → git 总线 → 公网只读 | 公网 Cockpit 连进私域拉数据 | 公网连私域 = 大脑门(记忆/凭证/控制)开到公网,违反私域纪律 / env 消毒 |
| 感知活性 | commit 时间即新鲜度 + 探头活性进 doctor | 假定 push 永远在跑 | ADR-0059 已实证 `gateway_scrape` 死件:"以为在感知、其实探头死了"比没感知更危险 |

## 后果

- **好**:面板可用性 ⊥ 底层源可用性(idea-factory 断了 tip 仍显示上次快照,不再是乘积);私域**零入站端口**、
  攻击面不因面板上公网而扩大;git commit 时间**自带 liveness**;全程复用既有肌肉(git 跨机总线 / usage 读面三段式 /
  DMZ 与 env 消毒纪律),不新造存储或通道 —— 守住 glue-only。
- **代价 / 边界**:无源对象初期是**空占位**(名在、数据无),需底层基建逐步接源;快照**分钟级准实时**,
  秒级实时(正在跑的进度)是另一问题、初期不做;git 快照 repo 需**防历史膨胀**(覆盖式 / 定期 squash,实现期定);
  带宽第一不可执行化 = 需靠每个模块设计自觉,评审时人工守"会不会淹没创始人"。
- **后续动作**:改了设计章节(=`design_refs`:[opc-cockpit])—— §0 带宽注(B)、§6.1 无源裁决(A)、
  §6.2 跨域拓扑(C);opc/ 实现**未启动**,`opc-cockpit.md` status 保持 `draft` 直至落地;
  跨域快照 schema、总线落点(git vs DMZ 只读存储)、探头活性接入 doctor,留实现期 discovery spike。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/opc-cockpit.md`;本文过期会被加历史 banner。
