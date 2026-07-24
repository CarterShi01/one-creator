---
doc: plan
title: "OPC Cockpit 执行计划 — 分期、里程碑、快照契约、机器边界"
status: draft
date: 2026-07-25
authority:
  - "one-creator: docs/design/opc-cockpit.md"
  - "one-creator: docs/adr/0062-opc-cockpit-boundary-truth-source-bandwidth-cross-domain-sensing.md"
---

# OPC Cockpit 执行计划

## 0. 这份文档是什么

设计权威在 one-creator repo:方向由 `docs/design/opc-cockpit.md` 定,边界由 **ADR-0062** 定。
本文只回答**怎么落地**——分期、里程碑、接口契约、哪台机器干哪段。**它不新增任何设计决策**;
凡与上述两份文档冲突处,以那两份为准。

> 来源说明:先前会话的执行蓝图存在另一个 agent 的 session memory 里、无法跨会话取回。本文是按
> ADR-0062 + `opc-cockpit.md` §9/§10/§11 + 创始人已确认的若干选型**重写**的,不是那份的副本。
> 已确认项在 §5 逐条标注。

## 1. 三条不可越的边界(继承 ADR-0062,实现期反复对照)

| | 裁决 | 对实现的硬约束 |
|---|---|---|
| **A** | 无源对象的真相源只在底层基建 | 机会链 `Opportunity/Bet/Experiment/Outcome` **不建表、不落库**;代码里只保留对象名,数据字段留空,等底层接源。任何"先在 Cockpit 存一份"的写法都是违规。 |
| **B** | 带宽第一是**纯设计原则**,不是运行时机制 | **不实现**任何中央"冒头 / salience 算法"。每块自己遵守 exception-first。评审时人工守"会不会淹没创始人"。 |
| **C** | 门永远从私域往外开 | 公网 Cockpit **不持有**任何进入私域的凭据、不发起任何回连私域的请求。所有"操作"一律是跳转指引(route),不是代执行。 |

**一句话自检**:tip 只投影不持真相 · 私域只出不进 · 公网只读不控。

## 2. 拓扑与分期

```text
Phase 1(先做,与 ADR-0062 完全一致)
  私域大脑(Ubuntu)  ──push──▶  oc-cockpit-bus(git)  ──pull──▶  公网 Cockpit(只读)
      brain/ 目录                 中立总线                        北京机

Phase 2(后做,需先补一篇 ADR)
  Cockpit 侧的面板编辑 / 决策回流写入 bus 的 cockpit/ 目录,私域定时 pull 取回。
  双方**各写各的目录**、**都只作 bus 的出站客户端**,任何一侧都不为对方开入站端口。
```

**Phase 2 的定位必须说清**:它不违反裁决 C,因为**双向发生在中立的 bus 上,不是公网连进私域**;
大脑始终只出站。但 ADR-0062 §6.2 的行文是"公网只读",Phase 2 扩展了这个表述,
因此**必须先在 one-creator 补一篇 ADR**(append-only,`related_to: ["0062"]`,
**不 supersede**——0062 的安全内核要原样保留),再动 Phase 2 的代码。见 §7.1。

**Phase 1 的验收即 `opc-cockpit.md` §10 的 MVP 验收**,不另立标准。

## 3. 里程碑

| | 里程碑 | 产出 | 完成判据 |
|---|---|---|---|
| **M0** | Discovery spike | PC 六块 + 手机三样的**最小字段清单**;每个字段标注 truth source 与读取方式;`projections/cockpit` 的静态 schema 示例;`domain/registry` 域注册接口(只注册 Company) | 拿着字段清单能回答"这个数从哪来、谁是它的真相源";无一字段的真相源落在 Cockpit 自己身上 |
| **M1** | 私域 dumper | 读 brain-mcp / kanban / usage / infra-doctor,产出 `brain/latest.json`,commit+push 到 bus;cron **10 分钟**一次 | bus 上能看到时间戳在滚动;单个源挂掉时该源标 `ok:false` 而**其余照常产出**(可用性不做乘法) |
| **M2** | Bus + mock | 建 `oc-cockpit-bus` repo;先手写一份符合 §4 契约的 `latest.json` | 前端可**完全离线**开发,不依赖 M1 是否就绪 |
| **M3** | PC 工作台 | Next.js 消费 `latest.json`,渲染 `opc-cockpit.md` §4.1 的六块 | 不滚动即可看到焦点 / 待 YES 队列 / 看板;每条都有 evidence_ref 与 action_ref |
| **M4** | 手机面 + bot | 压缩三样 + `/api/ask` 问答导航 | 小屏可用;bot 能答"某某什么状态 / 去哪处理"并给出可点引用 |
| **M5** | 部署 | 北京公网 nginx 站点 + 定时 pull bus | 公网可访问;面板每条标清"什么时候的 · 谁刷的" |

**M2 先于 M1 完成**是刻意的:mock 优先让前端(M3/M4)与私域 dumper(M1)解耦并行,
也顺带验证契约本身是否够用。

## 4. 快照契约(brain → bus → cockpit)

单一文件 `brain/latest.json`。**写侧两种**(手动 commit / cron dump),**读侧永远一份**。

```jsonc
{
  "schema_version": 1,
  "generated_at": "2026-07-25T00:30:00+08:00",   // 面板显示"什么时候的"
  "generator": "brain-dumper",                    // 面板显示"谁刷的"
  "sources": {                                    // 每个源单独标活性,防"以为在感知其实探头死了"
    "kanban":  { "ok": true,  "fetched_at": "...", "error": null },
    "usage":   { "ok": false, "fetched_at": "...", "error": "timeout" }
  },
  "focus":          { },      // 当前主线 / 本周 ≤3 重点 / 不做清单(手动维护)
  "decision_queue": [ ],      // 待你 YES:硬门 / 下注 / 成本异常 / blocked
  "work_pipeline":  { },      // ready / running / blocked / done
  "cost":           { },      // token / 时间 / 注意力(仅计数,不含内容)
  "health":         { },      // brain-mcp / cron / router / DMZ / notebook
  "learning":       [ ],
  "opportunity":    [ ]       // 裁决 A:底层暂无真相源 → 恒为空,占位等底层
}
```

`decision_queue` / `learning` 等列表项统一守 `opc-cockpit.md` §4.1 的四字段契约:

```text
summary       为什么现在需要 founder 注意
evidence_ref  证据在哪(inspect)
action_ref    真正操作在哪(route)
guide         到达后做什么、完成后回写什么
```

**安全红线(裁决 C)**:快照是 **metadata-only**——状态、时间、计数、引用 URL。
**绝不含**大脑记忆正文、对话内容、任何凭据。dumper 里应有一道显式的字段白名单,
而不是"把对象序列化出去再删几个字段"。

**防历史膨胀**:`latest.json` 覆盖式写入;bus repo 定期 squash(策略在 M2 定,见 §7.2)。

## 5. 技术选型(创始人已确认)

- **独立 repo**:应用源码在 `oc-cockpit`,**不进 one-creator**。公网面板与私域脑必须分仓,
  否则部署时会把私域脑整仓拖上公网(`opc-cockpit.md` §9)。系统接入(nginx 站点 / 部署 compose /
  bus glue)按 `notebook` 先例归 one-creator 的 `infra/`。
- **前端**:Next.js 14 App Router + TypeScript + Tailwind + shadcn/ui。
- **同步节奏**:git bus **10 分钟**一次。更实时的通道(飞书 push)是以后的事,现在不绑。
- **Bot 的模型**:公网侧**就近调用真实 LLM**,**不回连私域**(裁决 C)。
  注意这与 `opc-cockpit.md` §3.4 "底座复用 Hermes 创始人 persona(:8932)" 有张力——
  Hermes 在私域,公网够不着。Phase 1 的落地形态是:bot 只读快照 + 公网 LLM,
  **不代理到 Hermes**;§3.4 那条留待 Phase 2 或经 bus 中转时再议(记入 §7.1 的 ADR)。
- **包分层**:照 `opc-cockpit.md` §9 的 `opc/` 树(`domain / adapters / projections / api / web`),
  `opc/` 是本 repo 的包根。

## 6. 机器边界

| 里程碑 | 在哪台机 | 原因 |
|---|---|---|
| M0 / M2 / M3 / M4 | **本机(Windows + WSL)** | 纯前端与契约设计,靠 mock `latest.json` 即可,不需要碰私域 |
| **M1** | **私域大脑机(Ubuntu 主控)** | dumper 要读 brain-mcp / kanban / usage,只有私域够得着 |
| **M5** | **北京公网机** | 部署落点 |

**结论:单靠本机无法端到端上线**——这是设计使然(信任域切开),不是缺陷。
本机能把 M0/M2/M3/M4 全部做完,M1 与 M5 需要在对应机器上落地。

## 7. 未决事项

1. **Phase 2 双向 bus 的 ADR 还没写**。必须在 one-creator 侧落一篇(append-only,
   `related_to: ["0062"]`,不 supersede),把"双向发生在中立 bus、大脑始终只出站"写进档案,
   顺带处理 §5 里 bot 与 Hermes persona 的张力。**Phase 2 代码不得先于这篇 ADR。**
2. **bus 的保留策略未定**:仓库已建好(`CarterShi01/oc-cockpit-bus`,`brain/` 契约与 mock 已落),
   但 `latest.json` 每 10 分钟覆盖一次、历史会持续增长——**squash / 保留策略必须在 M1 上线前定下来**,
   否则仓库会无声膨胀。是否设为私有也一并定。
3. **探头活性接入 doctor**:ADR-0062 要求 dumper 自身的存活要能被 doctor 看见,
   否则重蹈 `gateway_scrape` 死件覆辙。M1 时一并做。

## 8. 下一步

按 `opc-cockpit.md` §11:**先做 M0 的 discovery spike,不要直接写前端**。
优先级:状态压缩和路由 > PC 信息密度 > 手机面 > bot 导航 > 视觉完整度 > 复杂写操作。
