---
id: "0063"
title: "OPC Cockpit 升级为双向操作面:team/memory 经中立 bus 双向 · bot 只用数据+公网 LLM · bus 历史恒有界"
status: accepted
date: 2026-07-25
decision: "在 ADR-0062 三条边界之上做三处修正与细化,把 Cockpit 从『只读面板』升级为『双向操作面』,同时不动 0062 的安全内核:①【双向数据桥】0062 §6.2 的『公网只读』表述**过窄**,现修正为:公网 Cockpit 可**写**,但只写到中立 bus 的 `cockpit/`(写**意图/提案**,非最终真相),由私域 `pull` 下来、**校验后经既有控制面应用**(`learn_deposit` / team yaml 既有写入路径),绝不由公网直投真相源;双向写的**范围限定为 team(`team/core/*.yaml`)与 memory(`hermes-home/memories`)**,其余对象(看板/成本/健康)仍是只读投影 + 路由指引。安全内核**原样保留**:两次跨域传输(push 出去 / pull 回来)**都由私域主动发起**,公网**没有任何连进私域的连接、不持有任何私域凭据**——门仍然只从私域往外开。②【bot 去 persona】`opc-cockpit.md` §3.4 『底座复用 Hermes 创始人 persona(:8932)』**作废**:Hermes 在私域、公网够不着,复用它必然要求公网回连私域,直接撞 0062 裁决 C。bot 改为**只吃 bus 上的快照数据 + 公网就近调用的 LLM**,不代理、不回连任何私域服务。③【bus 历史有界】bus **每方向一个分支**(`brain` / `cockpit`),各自**覆盖式单提交**推送(`commit --amend` + `push --force-with-lease`),历史恒为 1 个 commit,仓库大小 O(1),不需要定期 squash 运维;各方只 force-push 自己的分支、永不碰对方分支,故无冲突、无非快进拒绝;`master` 只放契约文档、人工提交。意图侧靠 **幂等 + ack 协议**防覆盖丢数据:`cockpit/pending.json` 始终携带**全部未确认意图**,私域应用后在 `brain/latest.json` 的 `applied_intents` 回写 id,公网下次写时剔除已确认项。"
why: "第一性:Cockpit 的立身之本是『在有限带宽的 tip 上感知**并控制**无界底层』(0062/§0),而 team 与 memory 恰是创始人最常需要就地修改的两样——若它们只读,tip 就退化成监控墙,违背『动作是主轴』。修正①之所以不破安全:0062 真正的内核不是『公网只读』这个**表述**,而是『**门永远从私域往外开**』这个**方向**;公网写 bus ≠ 公网写大脑,bus 是中立地面,两侧都只是它的**出站客户端**,私域仍是唯一发起跨域传输的一方,零入站端口不变。收紧成『写意图、私域校验后应用』是因为跨信任域的入站数据天然不可信,复用 OC 已验证的 DMZ 消毒肌肉(idea-factory → DMZ → workflow 同一条线);对创始人体验无差别(面板上改了就是改了),差别只在 bus 被污染时脏数据不会直灌大脑。修正②是把 0062 裁决 C 的必然推论补齐:§3.4 那条写在 0062 之前,当时未意识到 persona 在私域;两条并存则 bot 无法实现——去掉 persona 是唯一自洽解,顺带也符合『目的性优先于陪伴』(persona 本就是可有可无的皮)。修正③直面『10 分钟一次覆盖、一年五万 commit』的无声膨胀:定期 squash 是**运维负担**且会被忘掉(重蹈 ADR-0059 `gateway_scrape` 死件的老路——靠人记得的机制终会死),而覆盖式推送让有界成为**结构性质**而非纪律。丢掉历史是可接受的:bus 是**现状投影的通道**,既不做第三真相源(0062 裁决 A)、也不做时间序列仓;需要历史的是底层真相源自己的职责。"
design_refs: ["cockpit-layout"]
deciders: [founder, architect]
project: "one-creator"
tags: [architecture, opc-cockpit, cross-domain, private-public-boundary, bidirectional, bus, bot, llm, retention, glue-only]
supersedes: null
superseded_by: null
depends_on: ["0062"]
related_to: ["0062", "0059", "0044", "0021"]
kanban: ""
---

> ⚠️ **2026-08-06(ADR 0096)**:本文提到的 `oc-cockpit-bus` 仓已改名 **`oc-work-bus`**并改作 WorkItem 过程文件的跨机总线。本 ADR 正文 append-only、不改;读到那个名字时请按新名理解,现状见 ADR 0096 与 `docs/design/2-interfaces/context.md`。

# 0063. Cockpit 升级为双向操作面(bus 双向 · bot 去 persona · 历史有界)

> **一句话(Y-statement)**:在"ADR-0062 已定三条边界、但把 team/memory 的写回压成了后置的
> Phase 2,且 §3.4 要求 bot 复用私域 Hermes persona 与裁决 C 直接冲突,同时 bus 每 10 分钟一次覆盖
> 会让仓库无声膨胀"的背景下,面对"tip 退化成监控墙 / bot 无法实现 / bus 变成累赘"的风险,我们决定
> **把 team 与 memory 的双向写回作为一等需求**(公网写意图到中立 bus 的 `cockpit/`,私域 pull 后校验
> 经既有控制面应用)、**bot 只吃快照数据 + 公网 LLM**、**bus 每方向一分支且覆盖式单提交**,
> 放弃"公网只读""复用 Hermes persona""定期 squash 靠人记得",以达成**tip 真的能做事 · bot 可实现 ·
> 仓库大小 O(1) 是结构性质而非纪律**,接受**bus 无历史 + 入站意图须经私域校验后才生效**的代价。
> **0062 的安全内核原样保留:门永远只从私域往外开。**

## 为什么 / 取舍

| 议题 | 选中 | 放弃的 | 为什么放弃 |
|---|---|---|---|
| team/memory 写回 | 公网写**意图**到 bus `cockpit/`,私域 pull 后校验应用 | 只读(0062 原表述)/ 公网直投真相源 | 只读 = tip 退化成监控墙,违背"动作是主轴";直投 = 跨域不可信数据直灌大脑 |
| 双向的范围 | **只限 team + memory** | 全部对象都双向 | 其余对象(看板/成本/健康)有专业控制面,路由过去即可;扩大范围只增攻击面 |
| bot 底座 | 快照数据 + 公网就近 LLM | 复用 Hermes 创始人 persona(:8932) | Hermes 在私域,复用它必然要求公网回连私域,直撞裁决 C |
| bus 保留策略 | 每方向一分支 + 覆盖式单提交 | 定期 squash / 全量保留 | squash 是运维负担且会被忘掉(`gateway_scrape` 死件同型);全量保留 = 一年五万 commit |
| 防覆盖丢意图 | `pending.json` 携全部未确认项 + `applied_intents` ack | 每个意图一个文件累积 | 累积就回到膨胀老路;幂等全量快照 + ack 让覆盖式安全 |

## 对 ADR-0062 的修正范围(精确)

**不 supersede 0062**,只修正其中一句表述、并补齐一条推论:

- **被修正**:§6.2 "公网 Cockpit **只读**那份快照" / 硬边界里的"公网只读不控"
  → 改为"公网只读 `brain/`,但可写 bus 的 `cockpit/`(意图),控制权仍在私域"。
- **被作废**:`opc-cockpit.md` §3.4 "底座复用 Hermes 创始人 persona(:8932),不新造脑"。
- **原样保留(安全内核,不得改)**:tip 只投影不持真相 · **私域只出不进(零入站端口)** ·
  跨域传输全部由私域发起 · 快照 metadata-only · 裁决 A(无源对象归底层)· 裁决 B(带宽为纯设计原则)。

## 后果

- **好**:tip 真的能"做事"而非只看(team/memory 就地可改),`opportunity` 之外的对象仍守只读投影;
  bot 从"设计上无法实现"变成可实现且不新增攻击面;bus 仓库大小 **O(1)**,膨胀防护是结构性质、
  不依赖任何人记得跑 squash;两侧各写各的分支 → 无写冲突、无非快进拒绝,glue 极薄。
- **代价 / 边界**:bus **没有历史**(看不到快照时间序列)——这是刻意的,需要历史的是底层真相源的职责;
  公网写的意图**不即时生效**,要等私域下一次 pull + 校验(分钟级),面板须明确显示"已提交 / 已应用"两态;
  force-push 会留下悬挂对象,仓库大小是"实践上有界"(等 GitHub gc),不是瞬时归零;
  私域侧必须实现**意图校验白名单**,否则"校验后应用"退化成直投。
- **后续动作**:改了设计章节(=`design_refs`:[opc-cockpit])—— §3.4 去 persona、§6.2 改为双向拓扑、
  新增 §6.3 bus 协议(分支/覆盖式/ack);`oc-cockpit` 的 `PLAN.md` 解除 Phase 2 封锁并补意图流里程碑;
  `oc-cockpit-bus` 的 README 改为双向契约。私域意图校验白名单的具体清单留 M1 实现期定。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/opc-cockpit.md`;本文过期会被加历史 banner。
