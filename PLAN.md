---
doc: plan
title: "OPC Cockpit 执行计划 — 两条流、里程碑、契约、机器边界"
status: draft
date: 2026-07-25
authority:
  - "one-creator: docs/design/opc-cockpit.md"
  - "one-creator: docs/adr/0062-opc-cockpit-boundary-truth-source-bandwidth-cross-domain-sensing.md"
  - "one-creator: docs/adr/0063-opc-cockpit-bidirectional-bus-public-llm-bot-bounded-bus-history.md"
  - "one-creator: docs/adr/0064-public-team-resource-service-materialization-out-governance-in-brain.md"
  - "one-creator: docs/design/install-architecture.md §2.1"
---

# OPC Cockpit 执行计划

## 0. 这份文档是什么

设计权威在 one-creator repo:方向由 `docs/design/opc-cockpit.md` 与 `install-architecture.md` 定,
边界由 **ADR-0062 + 0063 + 0064** 定。本文只回答**怎么落地**——两条数据流、里程碑、接口契约、
哪台机器干哪段。**它不新增任何设计决策**;凡与上述文档冲突处,以那些为准。

**本仓库装两个服务**(ADR-0064):**Cockpit 面板**(§1–§7)与 **team 资源服务**(§8)。
它们**同仓但独立**——不共享进程、不互相 import,只共用极少量准入/配置代码。
这不是洁癖:两者的载体、受众、内容量级都不同,一旦互相依赖,消毒边界就会糊掉,
而"分开"正是 0064 选一机两服务而非合并的理由。

## 1. 不可越的边界(实现期反复对照)

| | 裁决 | 对实现的硬约束 | 来源 |
|---|---|---|---|
| **A** | 无源对象的真相源只在底层基建 | 机会链 `Opportunity/Bet/Experiment/Outcome` **不建表、不落库**;只保留对象名,数据留空等底层接源。任何"先在 Cockpit 存一份"都是违规 | 0062 |
| **B** | 带宽第一是**纯设计原则** | **不实现**任何中央"冒头 / salience 算法"。每块自守 exception-first,评审时人工守"会不会淹没创始人" | 0062 |
| **C** | **门永远从私域往外开** | 两次跨域传输(push 状态出去 / pull 意图回去)**都由私域发起**。公网**零连进私域的连接、零私域凭据** | 0062 + 0063 |
| **D** | 公网写的是**意图**,不是真相 | 公网只写 bus 的 `cockpit` 分支;私域 pull 后**校验白名单**再经既有控制面应用。**公网绝不直投真相源** | 0063 |
| **E** | 双向范围**只限 team + memory** | 其余对象(看板/成本/健康/机会)仍是只读投影 + 路由指引 | 0063 |

**一句话自检**:tip 只投影不持真相 · 跨域传输全由私域发起 · 公网写提案不写真相 · 双向只给 team/memory。

> **注意 0063 对 0062 的修正**:0062 原文写"公网只读不控",**这句已被 0063 修正**为"公网只读 `brain`、
> 可写 `cockpit` 意图"。安全内核(私域零入站端口、跨域全由私域发起)**未变**。读 0062 时须带上这条修正。

## 2. 两条流(不是两个阶段)

双向是**一等需求**,不是后置项——team 与 memory 只读会让 tip 退化成监控墙。
但两条流有**实现次序**依赖:

```text
状态流(先通)   私域 ──push──▶ bus:brain 分支 ──pull──▶ 公网面板
意图流(紧随)   公网 ──push──▶ bus:cockpit 分支 ──pull──▶ 私域校验后应用
                                    │
                          ack 走状态流回来(brain 的 applied_intents)
```

**状态流必须先通**,因为它同时是意图流的 **ack 载体**——面板靠 `brain/latest.json` 里的
`applied_intents` 才能把意图从"已提交"翻成"已应用"。所以次序是工程依赖,不是优先级降级。

## 3. 里程碑

| | 里程碑 | 产出 | 完成判据 |
|---|---|---|---|
| **M0** | Discovery spike | PC 六块 + 手机三样的**最小字段清单**;每字段标注 truth source 与读取方式;`projections/cockpit` 静态 schema;`domain/registry` 域注册接口(只注册 Company) | 拿着清单能回答"这个数从哪来、谁是真相源";**无一字段的真相源落在 Cockpit 自己身上** |
| **M1a** | 私域 dumper(状态流) | 读 brain-mcp / kanban / usage / doctor / team / memory,产出 `brain/latest.json`,覆盖式推 `brain` 分支;cron **10 分钟** | bus 上时间戳在滚动;**单源挂掉时该源标 `ok:false` 而其余照常产出**(可用性不做乘法) |
| **M1b** | 私域 applier(意图流) | pull `cockpit` 分支 → **字段白名单校验** → 经 `learn_deposit` / team yaml 既有写入路径应用 → 回写 `applied_intents` | 白名单外的字段被拒绝且留痕;应用后面板能翻成"已应用";**不存在绕过白名单的直写路径** |
| **M2** | Bus 契约 | 三分支布局 + 覆盖式推送 + mock 快照 + 空意图队列 | 前端可**完全离线**开发;`brain`/`cockpit` 各恒为 1 commit |
| **M3** | PC 工作台 | Next.js 消费 `brain/latest.json`,渲染 §4.1 六块;team/memory 可编辑并提交意图 | 不滚动即可看到焦点/待 YES/看板;每条带 evidence_ref 与 action_ref;**编辑后显示"已提交",ack 到达后翻"已应用"** |
| **M4** | 手机面 + bot | 压缩三样 + `/api/ask` | 小屏可用;bot 只吃快照 + 公网 LLM,能答状态并给可点引用 |
| **M5** | 部署 | 北京公网 nginx 站点 + 定时 pull/push bus | 公网可访问;每条标清"什么时候的 · 谁刷的" |

**M2 已完成**(bus 三分支与 mock 已落地),且**刻意先于 M1**:mock 让前端(M3/M4)与私域侧(M1)
解耦并行,也顺带验证契约本身够不够用。

## 4. 契约

### 4.1 状态流 `brain` 分支 → `brain/latest.json`

覆盖式单文件。**写侧两种**(手动 commit / cron dump),**读侧永远一份**。

```jsonc
{
  "schema_version": 1,
  "generated_at": "2026-07-25T02:00:00+08:00",  // 面板显示"什么时候的"
  "generator": "brain-dumper",                   // 面板显示"谁刷的"
  "applied_intents": ["it-001"],                 // ack:意图流靠这个翻"已应用"
  "sources": {                                   // 每源单独标活性,防"以为在感知其实探头死了"
    "kanban": { "ok": true,  "fetched_at": "...", "error": null },
    "usage":  { "ok": false, "fetched_at": "...", "error": "timeout" }
  },
  "focus": { }, "decision_queue": [ ], "work_pipeline": { },
  "cost": { }, "health": { }, "learning": [ ],
  "opportunity": [ ]                             // 裁决 A:无源 → 恒为空,占位等底层
}
```

列表项统一守 `opc-cockpit.md` §4.1 四字段:`summary` / `evidence_ref` / `action_ref` / `guide`。

### 4.2 意图流 `cockpit` 分支 → `cockpit/pending.json`

```jsonc
{
  "schema_version": 1,
  "scope": ["team", "memory"],        // 裁决 E:只此两样
  "pending": [                        // 【全量】未确认意图,不是增量
    { "id": "it-001", "target": "memory", "op": "upsert", "path": "...", "payload": { }, "submitted_at": "..." }
  ]
}
```

**覆盖式为何不丢意图**:`pending` 始终携带**全部未确认项**;私域应用后回写 `applied_intents`,
公网**下次写时才剔除已确认项**。任何一次覆盖都不会丢掉尚未确认的意图。

### 4.3 安全红线

- **快照 metadata-only**:只有状态、时间、计数、引用 URL。**绝不含**记忆正文、对话内容、任何凭据。
  dumper 必须用**显式字段白名单**构造,不允许"序列化整个对象再删几个字段"。
- **意图须过白名单**:私域侧校验 `target`/`op`/`path` 是否在允许集内,拒绝的要留痕。

## 5. 技术选型(创始人已确认)

- **独立 repo**:应用源码在 `oc-cockpit`,**不进 one-creator**——否则部署时会把私域脑整仓
  (`infra/` / `hermes-home` 引用 / 全部 ADR)拖上公网。系统接入(nginx 站点 / 部署 compose / bus glue)
  按 `notebook` 先例归 one-creator 的 `infra/`。
- **前端**:Next.js 14 App Router + TypeScript + Tailwind + shadcn/ui。
- **同步节奏**:bus **10 分钟**一次。飞书推送是以后的事,现在不绑。
- **bot 底座**:**只吃 bus 快照 + 公网就近调用的 LLM**。**不复用 Hermes persona、不回连私域**
  (ADR-0063;`opc-cockpit.md` §3.4 原"复用 Hermes 创始人 persona(:8932)"已作废)。bot 因此没有人格皮。
- **包分层**:照 `opc-cockpit.md` §9 的 `opc/` 树(`domain / adapters / projections / api / web`),
  `opc/` 是本 repo 的包根。
- **one-creator 侧的落点:全部收拢在一级目录 `dumper/`**(创始人定,2026-07-25)。
  它是**脑 ↔ 面板经 bus 交互的唯一集合地**;M1a/M1b 的代码、白名单、fixture 都只住这里。

```text
one-creator/dumper/
  README.md        这个目录是什么 + 只读纪律
  dump.py          M1a:读真相源 → brain/latest.json → 覆盖式推 bus 的 brain 分支
  apply.py         M1b:pull bus 的 cockpit 分支 → 白名单校验 → 经既有控制面应用 → 回写 ack
  whitelist.py     字段白名单(= FIELD-MAP.md)+ 意图白名单
  adapters/        各真相源的【只读】适配器(kanban / usage / health / team / memory / notebook)
  focus.yaml       手动维护的焦点 / 不做清单(本目录唯一的手写数据,见 FIELD-MAP §2.1)
  fixtures/        离线测试样本(本机即可跑,不需脑宿主)
```

> **`dumper/` 的只读纪律(硬约束)**:**只读其他目录,不改其他目录。**
> 所有对底层的访问一律经**既有公开读面**——`board_digest()` / `sweep()` / `recall_*` /
> `import doctor; doctor.run_check()`——**不 patch、不改签名、不新增侵入式钩子**。
> 任何"需要改 one-creator 其他目录才能做"的事,一律先停下来报给创始人,不擅自动。

## 6. 机器边界

**先分清"开发"和"运行"——两者的机器约束完全不同。** 把里程碑整个钉在某台机上是错的:
代码写在哪台机没有约束(one-creator 仓库可在任意开发机 clone),受约束的只有**运行**。

| 里程碑 | 开发(写代码 + fixture 测试) | 运行(对真实数据/上线) |
|---|---|---|
| M0 / M2 / M3 / M4 | **任意开发机**(含本机) | 同左——靠 mock `latest.json`,无外部依赖 |
| **M1a / M1b** | **任意开发机**(含本机) | **仅脑宿主** |
| **M5** | **任意开发机**(含本机) | **仅北京公网机** |

**为什么 M1a/M1b 只能在脑宿主"运行"**:大脑是一组容器(`oc-hermes-agent` / `oc-brain-mcp` /
`oc-hermes-webui` / `oc-brain-mcp-orchestrator`)加状态(`hermes-home` / `kanban.db`),
只在那台机上跑(见 one-creator `infra/system.yaml`)。dumper 要读它们、applier 要写 team/memory,
都得在那台机上才够得着。

**但 M1a/M1b 的代码完全可以在本机写**:`brain-mcp/` 的源码就在 one-creator 仓库里,
可以照真实 schema 写 adapter,并用 **fixture 测试**(与 M3/M4 用 mock 快照同一个手法)。
真正必须在脑宿主发生的只有:装 cron、跑第一次真实 dump、验证白名单对真实 team/memory 生效。

**单靠本机无法端到端上线**(信任域切开的必然),但**本机能把全部五个里程碑的代码都写完**。

## 7. 未决事项

1. **私域意图校验白名单的具体清单未定**(M1b)。**在它落地前,任何真实写回都不得上线**——
   否则"校验后应用"退化成公网直投真相源,破裁决 D。
2. ~~bus 是否设为私有~~ → **已定:私有**(2026-07-25)。由此推出一条**必须遵守的凭据纪律**,见 §7.5。
3. **force-push 的悬挂对象**:仓库大小是"实践上有界"(等 GitHub gc),不是瞬时归零。
   M1a 上线一周后看实际体积;若仍增长,考虑周期性 delete+recreate 分支。
4. **探头活性接入 doctor**:0062 要求 dumper 自身存活能被 doctor 看见,否则重蹈
   `gateway_scrape` 死件覆辙。M1a 时一并做。

### 7.5 凭据纪律(由"bus 私有"推出 —— 已定,不是未决项)

bus 是**私有**仓库,故两台机都必须持有访问凭据。**怎么发这把钥匙是安全关键**:

- **必须用 repo 级 deploy key(只对 `oc-cockpit-bus`),严禁用账号级 SSH key。**
  北京那台是公网机;一旦被攻陷,账号级 key = `CarterShi01` 名下**所有**仓库失守,
  **包括 one-creator 这个私域脑本体**。deploy key 把爆炸半径锁死在 bus 一个仓库内。
- **北京机的 deploy key 需要写权限**(要写 `cockpit` 分支)。可接受:它能写的只是**意图**,
  须过私域白名单才生效(裁决 D)——这正是"公网写提案而非真相"的价值兑现处。
- **私域机用另一把独立的 deploy key**,两台机不共用同一把,便于单独吊销。
- 两把 key 都**只对 bus**;**任何一台机都不得持有能访问 one-creator 的 key**
  (北京机尤其——公网机碰不到私域脑的代码与全部 ADR)。

## 8. 第二条线:team 资源服务(ADR-0064)

让任意机器上的手(CC/Codex 等)**不必进 tailnet** 就能 `oc join/sync` 消费 team 资源。

### 8.1 切法(一份资源两个地方)

```text
私域(大脑)                                   公网(北京机)
  team/core/*.yaml  声明 = 真相源
  四类资源治理 / meta profile(hand:none)
  一切【裁决】                   ──compile──▶  内容哈希 per-hand bundle ──▶ 只读端点 ──▶ 任意机器的手
                                 (物化产物)                                 ▲ 应用层准入
  ◀── 推荐(.oc-suggestions.json 台账)───────────────────────────────────────┘
```

**公网那份是派生物,不是声明源**——所以"一份资源两个地方"不破"不做第三真相源"。

### 8.2 仓内布局(两服务不互相 import)

```text
opc/         服务一:Cockpit(面板 + bot)—— §1–§8
teamsvc/     服务二:team 资源服务(bundle 只读端点 + 准入 + 推荐回流)
shared/      仅准入/配置等极少量共用代码,保持极薄;禁止业务逻辑下沉
deploy/      两个独立单元(systemd/compose 各一),不合进一个进程
```

**CI 应守一条**:`opc/` 与 `teamsvc/` 之间**零互相 import**。

### 8.3 里程碑(T 线,与 M 线并行)

| | 里程碑 | 产出 | 落在哪个 repo |
|---|---|---|---|
| **T0** | 契约 spike | 端点 API 面(`GET /bundle/<hand>` + manifest,照搬私域那条只读路由)· 准入机制选型(token / mTLS / 客户端 key)· bundle 送达通道选型 | `oc-cockpit` |
| **T1** | **secret-free CI 守** | 编译产物扫描,发现疑似凭据即红 | **`one-creator`** —— ⚠ **暂缓**,见下 |
| **T2** | 公网端点 | 只读 GET + 准入 + key 发放/吊销 | `oc-cockpit/teamsvc` |
| **T3** | 推荐回流 | 收建议 → 写 `.oc-suggestions.json` 台账 → 私域 pull 后由大脑/创始人裁决 | `oc-cockpit/teamsvc` |
| **T4** | 上线 | 北京机第二个服务单元 + 一台外部手全流程 `oc join` 走通 | 部署 |

**T1 优先级高于 T2**,理由见 §8.4——端点一开,`secret-free` 就成了唯一防线,而守它的东西现在不存在。

> ⚠ **T1 当前被"不改 one-creator 其他目录"这条约束挡住**:它要挂进**编译管线/CI**,
> 而那不在 `dumper/` 里。按创始人的"做不到的就先不做",**T1 暂缓**。
> **后果必须记清楚:T1 不做 → T2 就不能开**,否则公网端点在没有任何内容侧防线的情况下裸奔。
> 这不是可以绕过去的排序问题,是硬依赖。要推进 T 线,得先由创始人放行"动编译管线/CI"这一次。

### 8.4 这条线新长出来的风险

`secret-free` 这条不变式**地位变了**。过去它有 tailnet 兜底、是双保险之一;
端点上公网后它成了**唯一的内容侧防线**——某次编译若不慎把 key 渲染进 bundle,
过去只泄漏给私域内的手,现在直接泄漏到公网。

**而守它的 CI 检查目前并不存在。** 这是 0064 带出来的**必做项,不是可选项**(= T1)。

### 8.5 机器边界

| | 开发 | 运行 |
|---|---|---|
| T0 / T2 / T3 | 任意开发机(含本机) | 仅北京公网机 |
| **T1** | 任意开发机 | **随 one-creator 的编译管线**(脑宿主 / CI) |

## 9. 下一步

按 `opc-cockpit.md` §11:**先做 M0 的 discovery spike,不要直接写前端**。
优先级:状态压缩和路由 > PC 信息密度 > 手机面 > bot 导航 > 视觉完整度 > 复杂写操作。
