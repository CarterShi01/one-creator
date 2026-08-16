---
doc: design-overview
title: "历史设计总览 — 四频道与 bus 时代(已由隧道/生命周期/WorkItem 取代)"
status: superseded
date: 2026-07-28
superseded_by: "PRODUCT-DESIGN.md + one-creator docs/design/1-citizens/workitem.md"
---

# OC Cockpit 设计总览

> ⚠️ **历史设计档,不得当现行架构。** bus 已由 ADR 0072 的 tailnet 隧道取代;四/五频道顶层
> 已由“收件箱 / 运行 / 记录 / 地图”取代;运行对象现由 ADR 0081 定义为业务 WorkItem。
> 当前产品面见 [`PRODUCT-DESIGN.md`](PRODUCT-DESIGN.md),实施见
> [`PRODUCT-EXECUTION-PLAN.md`](PRODUCT-EXECUTION-PLAN.md),系统权威见 one-creator
> `docs/design/1-citizens/workitem.md`。下文仅保留历史背景。

> **当前产品设计**已从“数据频道平铺”演进为
> “收件箱 / 运行 / 记录 / 地图 + Task Plane + 全局意图栏”。设计见
> [`PRODUCT-DESIGN.md`](PRODUCT-DESIGN.md),分阶段执行与跨仓边界见
> [`PRODUCT-EXECUTION-PLAN.md`](PRODUCT-EXECUTION-PLAN.md)。两篇均为 current;one-creator
> Task Plane 仍是系统级权威。

> **这份文档是什么**:`oc-cockpit` 是**实现仓库**(装两个服务)。设计**权威在 one-creator**——
> 本文不重述 ADR 的推理,而是把散落在权威里的结论收成一个**完整故事**,让打开本仓库的人一眼看懂
> "这个系统是什么、四个域各干什么、怎么长出来"。**联邦记忆:引用而不吞并。**

## 0. 权威在哪(冲突时以它们为准)

| 权威文档(one-creator) | 定了什么 |
|---|---|
| `docs/design/3-surfaces/surfaces.md` | 活的设计:tip 定位、四频道 IA、边界宪法 |
| **ADR-0062** | 边界宪法:真相源 / 带宽第一 / 跨信任域单向 push |
| **ADR-0063** | 双向 bus:team/memory 经中立 bus 双向 · bot 去 persona · 历史有界 |
| **ADR-0064** | 公网 team 资源服务:物化产物出私域、治理留大脑 |
| **ADR-0065** | 四频道 IA:消息 / 项目 / 团队 / 基础设施 |

本仓库自己的文档:`PLAN.md`(执行里程碑)· `FIELD-MAP.md`(字段→真相源)· 本文(设计总览)。

## 1. 核心结论(内核三句)

1. **tip = 带宽有界的感知 + 动作面**,是冰山露头那一角;tip 以下全借(glue-only)。
   它的使命不是展示全部,而是在"尺寸 = 创始人带宽"的一小块上,感知并控制无界底层。
2. **一切皆投影,真相只在项目的 git 里**。四个频道没有一个持有真相——座舱**无第二真相源**。
3. **门永远从私域往外开**。私域只出不进,公网只读不控;跨域传输全部由私域发起。

## 2. 四个正交频道 + 各自角色(系统的骨架)

顶层是**四个正交固定频道**,各回答一个**互不为子集**的问句;频道**内部**再按业务灵活分组(两级结构)。

| 频道 | 问句 | 角色 | 数据来源(现状) | 状态 |
|---|---|---|---|---|
| **消息** | 什么需要我现在看? | **注意力投影层**——浮在另外三者之上,**纯派生**,每条带引用指回老家 | `decision_queue` + 各源失联 + 成本异常**聚合** | ✅ 已实现 |
| **项目** | 我正在用能力干什么? | **一切皆 code 的归属层 + 运用发生地**;实例/看板/消耗都在这 | 整板看板 + 实例健康;**per-project 待接** | 🟡 部分 |
| **团队** | 我用什么本事? | **语义/经验型能力**(角色·领域经验·技能) | team 花名册 + 学习索引 | ✅ 已实现 |
| **基础设施** | 我能调动什么? | **资源/产能型能力的存量清单**("我有什么牌") | 资源存量 + 账号用量;**能力清单待接** | 🟡 部分 |

**三条贯穿规则**:

- **焦点(主线/本周/不做)= 常驻顶条,不是 tab**——整个座舱的取景框,横跨四频道。
- **裁决 A:实例归项目,基础设施只列能力存量。** 正在跑的 cron、正在干活的手、token 消耗 =
  某项目在动用某能力 → 归项目;基础设施只回答"有没有这项能力 / 这台机在不在手上"。
- **裁决 B:系统健康顺缝劈两半。** 实例死活(某 cron 死/某手卡)→ 项目;资源存量(机器/账号)→ 基础设施。
  代码里由 `lib/channels.ts::splitHealth` 按组件 `layer` 分流(runtime/probe → 项目;host/substrate → 基础设施)。

**为什么消息不是第四个数据域**:若它有自己的库,立刻变第三真相源、撞 ADR-0062。所以它是**投影 + 路由**:
`lib/channels.ts::toMessages` 从别的频道聚合,每条带 `home`(老家频道)+ `evidence_ref`。外部入站也不例外——
按"一切皆项目",市场信号必经某个采集它的 code(飞书接入项目 / 一个 cron)进来,老家就是那个项目。

**归属公理"一切皆项目"只管归属、不管交互**:源码住哪 ≠ 从哪动手。一条飞书告警老家在"飞书接入"项目,
但你在**消息**里一键处理,不必先钻进那个项目。**归属唯一(项目),视角多个(四频道投影)。**

## 3. 两条数据流 + bus 的角色

```text
状态流  私域 dumper ──push──▶ bus:brain 分支  ──pull──▶ 公网面板(读)
意图流  公网面板   ──push──▶ bus:cockpit 分支 ──pull──▶ 私域 applier(校验后应用)
                                   │
                         ack 走状态流回来(brain/latest.json 的 applied_intents)
```

**状态流必须先通**,因为它同时是意图流的 ack 载体——面板靠 `applied_intents` 把意图从"已提交"翻成"已应用"。
两次跨域传输都由私域发起,公网零入站端口、零私域凭据。

## 4. oc-work-bus 的设计定义

> 操作契约(分支怎么推、字段怎么填)见 **bus 仓库自己的 `README.md`**;本节是**设计定义**——它是什么、为什么这么长。

**它是什么**:一块**中立地面**,不属于私域也不属于公网。私域大脑与公网 Cockpit **都只是它的出站客户端**,
各写各的目录/分支,**谁都不为对方开入站端口**。"公网能写"与"门只从私域外开"不冲突——公网写的是**这个中立仓库**,
不是大脑;私域仍是唯一发起跨域传输的一方。

**五条设计不变式**:

1. **不持真相**:bus 上是**投影**(状态快照)与**提案**(意图),不是声明源。真相在项目的 git 与私域治理。
2. **门从私域外开**:两次传输(push 状态出 / pull 意图回)都由私域发起;公网无连进私域的连接、无私域凭据。
3. **历史恒有界(O(1))**:每方向一个分支(`brain` 私域写 / `cockpit` 公网写),各自**覆盖式单提交**
   (`commit --amend` + `push --force-with-lease`),历史恒为 1 个 commit。**不用定期 squash**——
   那是运维负担且终会被忘掉(同型于 ADR-0059 `gateway_scrape` 死件);覆盖式让"有界"成为结构性质。
   各方只 force-push 自己那条分支、永不碰对方,故无写冲突。`master` 只放契约文档、人工提交。
4. **双向范围只限 team + memory**:其余对象(看板/成本/健康/机会)仍是只读投影 + 路由指引。
5. **意图是提案,不是真相**:公网写 `cockpit/pending.json`(全量未确认意图),私域 pull 后过**字段白名单**
   再经既有写入路径应用,回写 `applied_intents` 作 ack。覆盖式不丢意图靠**幂等 + ack**(全量携带 + 确认后剔除)。

**安全边界**:快照 **metadata-only**(状态/时间/计数/引用,绝不含记忆正文与凭据);私有仓库,两台机各用
**只对 bus 的 repo 级 deploy key**(严禁账号级 key——公网机失守不得殃及 one-creator 私域脑)。

**三分支布局一览**:

| 分支 | 谁写 | 谁读 | 内容 |
|---|---|---|---|
| `master` | 人工 | 两侧 | 契约文档(bus README) |
| `brain` | 私域 dumper(cron 10 min) | 公网面板 | `brain/latest.json` 状态快照 |
| `cockpit` | 公网面板 | 私域 applier | `cockpit/pending.json` 意图提案 |

## 5. 仓库结构:一机两独立服务(ADR-0064)

```text
oc-cockpit/                本实现仓库(五个包平级在根,不再套 opc/ 一层 ——
                           仓库名已是 oc-cockpit,再套一层是重复;且 ADR-0064 的
                           两个服务本就平级,套进同一层会把那个平级关系做没)
  panel/                   服务一:Cockpit 面板 + bot(REST,给创始人的浏览器)
  web/                     面板前端 · Vite + React · 四频道
  gateway/                 服务二:公网手面网关(纯转发到私域大脑,ADR-0072)
  contract/                两侧共用的契约:cockpit(read-model)· snapshot · intent
  shared/                  两服务共用的那一点点代码:admission(准入)
  docs/ · PLAN.md · FIELD-MAP.md · DEPLOY.md

one-creator/dumper/        私域侧(在 one-creator 仓库,受"只读其他目录"约束)
  dump.py / apply.py       状态流 / 意图流
  adapters/ · whitelist.py · intents.py · fixtures/
```

**两个服务同仓但独立**:不共享进程、不互相 import(CI 应守 `panel/`↔`gateway/` 零互相 import)。
分开的理由:**受众不同** —— `panel` 服务创始人一个人的浏览器,`gateway` 服务任意机器上的手。
合并会让消毒边界糊掉。

> **2026-07-26 变更**:原「服务二」是 `team-service`(从 bus `bundles` 分支带准入分发 bundle)。
> ADR-0072 把跨域主路改成 tailnet 隧道后,大脑自己的 `/bundle/*`、`/oc` 路由直接经网关暴露给手 ——
> 派生副本与第二套准入实现同时失去意义,`team-service` 已删除(它从未被任何部署配置引用过,
> 且 bus `bundles` 分支上始终只有 `admission.json`、没有过 bundle 本体)。
> **`bundles/admission.json` 仍然在用** —— 现在由 `gateway` 读它做准入,私域 cron 必须继续推。

## 6. 构建路径(现状 + 下一步)

| 里程碑 | 内容 | 状态 |
|---|---|---|
| M0 | 字段→真相源映射(`FIELD-MAP.md`) | ✅ |
| M1a / M1b | 私域 dumper 状态流 / 意图流 applier | ✅ 代码完成,上线待脑宿主 |
| M2 | bus 三分支契约 + mock | ✅ |
| M3 → **M6** | PC 单屏 → **四频道 IA 重构** | ✅ |
| M4 | 手机面 + bot | ⏸ 暂缓(PC 定稿前不做) |
| M5 | 北京公网部署 | ⬜ 待北京机 |
| T 线 | team 资源服务(0064) | ⬜ 待放行编译管线(T1 secret-free CI) |

**眼下最缺的两块数据源**(四频道里的空洞,均需 dumper 补新投影,改动在 `dumper/` 内):

1. **基础设施的"能力清单"**——配 cron 的能力 / 管团队的能力 / 有哪些机器与账号。这是"我有什么牌"的核心,现在为空。
2. **项目的 per-project 维度**——快照现为整板,未按项目切;实例/消耗无处落。

## 7. 一眼文档地图

- **想懂为什么**:one-creator 的 ADR-0062~0065 + `opc-cockpit.md`(权威)。
- **想懂怎么落地**:`PLAN.md`(里程碑 + 契约)· `FIELD-MAP.md`(字段)· 本文(总览)。
- **想碰 bus**:bus 仓库 `README.md`(操作契约)+ 本文 §4(设计定义)。
