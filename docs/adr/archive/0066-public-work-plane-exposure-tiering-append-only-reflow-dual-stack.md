---
id: "0066"
title: "公网工作面:逐项目 exposure 分级 · 正文出私域但快照仍 metadata-only · append-only 回流做成构造保证 · 只出物化产物 · 手双栈接入"
status: rejected
date: 2026-07-25
decision: "把 0062/0063 的『公网只读投影』升级成『公网工作面』——让 team 资源与项目 memory 在公网与私域**同时存在**、最终回流私域这一唯一真相源,同时不动 one-creator 的 `team/` 一行代码:①【分级】新增逐项目 `exposure: private|public`(落 `hermes-home/projects/<slug>/project.yaml`,**缺省即 private**,显式 opt-in 才出私域)——风险低的项目上公网工作面,风险高的整个留私域。②【适用面修正】ADR-0062『快照 metadata-only、绝不出正文』的**适用面收窄为快照本身**:`brain/latest.json` 一个字的正文都不多出(不变),另开一条**逐项目数据管道**承载 memory 正文与 squad 状态,且**只对 exposure=public 的项目开**。③【回流做成构造保证】公网 = 工作副本,私域 = 唯一真相源;公→私方向**一律是 append-only 条目流 / 操作流**——memory 条目按 content hash 取并集(天然无冲突,因 `memory_tools.write()` 本就是 append)、squad 是 `{ts,kind,op,name}` 操作流按 ts 全序回放;私域回放合并后**覆盖推回**公网。收敛性因此是**结构性质**,不靠纪律。④【只出产物】引 ADR-0050:enable/disable 早已瘦身成**只写 squad**(阶段二运行期门),既不碰 `team/core/*.yaml` 也不调 projector,而 `squad_policy.py` 随 bundle 一起下发——故公网只需 **bundle 分发 + `squad_get`/`squad_set`** 三个能力即可支撑完整的资源开关,**materialize 引擎不出私域**,0064『公网那份是派生物不是声明源』原样成立。⑤【双栈】手的接入面有两个(私域 `brain-mcp` / 公网 server),**共用同一套 `learn_deposit` / `squad_get` / `squad_set` 契约**,由项目的 exposure 决定它在哪个面可见。⑥【bundle 上 bus】bundle 作为 bus 第三类载荷,**按 `manifest.version`(内容哈希)判变才推**——实测同一内容两次构建 tar.gz 字节不同(sha256 `a54d45f8…` vs `e8177ffb…`)而 version 恒为 `570f00df9455`,按字节判变会导致每轮 cron 白推数百 KB 二进制;同一 version 亦是公网侧的缓存失效键。"
why: "第一性:0062/0063 把公网定为『只读投影 + 写意图』,前提假设是**手都在私域**,公网只服务创始人一双眼睛;这个前提对『任意机器上的手』不成立——它们要用 team 资源和项目记忆,而两者今天完全困在私域。放宽的代价必须**逐项目可控**,故引 exposure:安全边界从『所有内容一刀切』变成『每个项目自己选』,与 ADR-0055 中 `.oc/project` 作为唯一 opt-in 真相同型(**默认不出去,出去要显式**),漏配的后果是保守而非泄漏。②之所以不是破 0062 而是修正其适用面:0062 真正的内核是『快照是给带宽有界的人看的 tip』与『门只从私域往外开』,两者在本 ADR 下都毫发未动;metadata-only 原是为**快照**这一载体定的规矩,把它误当成『任何东西都不许出私域』会直接堵死 0064 已批准的 bundle 出境(bundle 含 skill/prompt 全文),自相矛盾。③选 append-only 而非 last-writer-wins,是因为双写副本的收敛性若靠时间戳仲裁,就永远存在丢写窗口且不可测;而 memory 的既有写语义**本来就是 append**(`open(path,'a')`),把 squad 也做成操作流后,合并退化成并集与全序回放——**没有冲突可打**,收敛成为可证性质。这是 OC 一贯的取舍:凡靠人记得的机制终会死(ADR-0059 `gateway_scrape` 死件),故一律换成结构保证。④『只出产物够不够』本是本轮最大的未知,查证 ADR-0050 后确认够:enable 的两阶段模型里,阶段一(全量物化)由 bundle 解包完成、阶段二(运行期门)只读 squad,治理侧一次都不需要被触及——0064 当初选『全量 bundle 不切子集』的红利恰好在这里回收,子集化反而会让本地 enable 无米可炊。⑤双栈而非全员切公网:若手全部改走公网 server,exposure=private 的项目就没有任何接入面,分级自我推翻;双栈的代价只是两个面要守同一份契约。⑥version-gate 是实测逼出来的,不是洁癖:tar.gz 非字节确定,而 bus 是 `commit --amend` 覆盖式推送,按字节判变等于每 10 分钟无条件重传全部 bundle 并在远端堆悬挂对象——修在 dumper 侧(而非让 build_bundle 确定化)是为守住『one-creator 的 team 一行不改』。"
design_refs: ["project-declaration-layer", "install-architecture"]
deciders: [founder, architect]
project: "one-creator"
tags: [architecture, opc-cockpit, cross-domain, private-public-boundary, bidirectional, memory, team, squad, exposure, append-only, bus, auth, glue-only]
supersedes: null
superseded_by: null
depends_on: ["0062", "0063", "0064"]
related_to: ["0050", "0055", "0039", "0021", "0004"]
kanban: ""
superseded_note: "未落地:公网工作面依赖的 bus/dumper 链路不存在;exposure 字段是另一条更小的既有机制。要重提须针对今天的架构另开一篇。"
---

# 0066. 公网工作面(exposure 分级 · 正文出境但快照不变 · append-only 回流 · 只出产物 · 双栈)

> **一句话(Y-statement)**:在"team 资源与项目 memory 完全困在私域、而要用它们的手越来越多在公网机器上"
> 的背景下,面对"要么手永远用不上、要么把私域内容一刀切地放到公网"的两难,我们决定**引入逐项目
> `exposure` 分级**,让 team 与项目 memory **在公网与私域同时存在、经 append-only 流回流到私域这一
> 唯一真相源**,**快照的 metadata-only 铁律原样不动**,**materialize 引擎不出私域**(公网只拿 bundle +
> squad 读写就够,因为 enable 本就只写 squad),**手双栈接入**,放弃"一刀切公开""全员切公网 server"
> "把 materialize 复制一份到公网",以达成**任意机器的手都能用上 team 与项目记忆、而私域始终是唯一
> 收敛点且 one-creator 的 `team/` 一行不改**,接受**exposure=public 项目的正文落在公网机上 + 两个
> 接入面须长期守同一份契约**的代价。
>
> **公网是工作副本,私域是真相;能同时存在,是因为回流方向只允许 append。**

## 为什么 / 取舍

| 议题 | 选中 | 放弃的 | 为什么放弃 |
|---|---|---|---|
| 内容出境范围 | 逐项目 `exposure`,**缺省 private** | 一刀切公开 / 一刀切不出 | 前者把风险交给忘记配置的人;后者让公网的手永远空手 |
| 快照 metadata-only | **原样保留**,另开数据管道 | 让快照也带正文 | 快照是给人看的 tip,带正文既撑爆带宽又扩大泄漏面 |
| 双写收敛 | **append-only 流**(并集 / 全序回放) | 时间戳 LWW / 双向 diff 合并 | LWW 有不可测的丢写窗口;diff 合并要冲突 UI,复杂度不成比例 |
| 公网要什么 | **bundle + squad 读写** | 把 materialize 引擎也搬过去 | 第二个编译器 = 必然漂移,且撞 0064"公网是派生物不是声明源" |
| 手的接入 | **双栈**(brain-mcp / 公网 server) | 全员改走公网 server | private 项目会失去任何接入面,分级自我推翻 |
| bundle 判变 | **按 `manifest.version`** | 按文件字节 | tar.gz 非字节确定(实测),按字节判变 = 每轮白推 |

## 对既有 ADR 的修正范围(精确)

**不 supersede 任何 ADR。** 三处定点修正:

- **ADR-0062**(metadata-only):被修正的是**适用面**,不是强度。原表述读作"任何出私域的东西都不带正文";
  现明确为"**快照(`brain/latest.json`)不带正文**"。快照侧强度**不得放松**;正文出境另走本 ADR 的
  逐项目数据管道,且受 `exposure` 门控。0062 的安全内核(**门只从私域往外开**、零入站端口、
  跨域传输全部私域发起、公网不持私域凭据)**一寸未动**。
- **ADR-0063**(双向范围):原限定 memory 指 `hermes-home/memories`;更正为 **`hermes-home/projects/<slug>/memory.md`**
  (逐项目记忆)。profile 维度的策展快照 `MEMORY.md` / `USER.md` **不在范围内**——这一点在实现上是
  结构保证:`memory_tools.write()` 永不写这两个文件。同时**新增 squad** 为第三个双向对象。
- **ADR-0064**(公网 team 服务):补全"公网端点要提供什么"——除 bundle 分发外,还须提供
  `squad_get` / `squad_set`,否则公网的手拿到全量 bundle 却无法做资源开关。写侧"只收推荐、
  不做裁决"**原样保留**(公网仍**没有**任何改 `team/core/*.yaml` 的通道)。

## 后果

- **好**:任意机器上的手不进 tailnet 即可消费 team 资源、读写所属项目记忆、做资源开关;
  `one-creator` 的 `team/` **一行不改**(enable 走 squad、物化仍在私域、bundle 判变修在 dumper 侧);
  收敛性是构造性质而非纪律;风险敞口逐项目可控且**默认关闭**;memory 与 squad 同住 `projects/<slug>/`,
  **一条通道两个文件**,不新增机制。
- **代价 / 边界**:`exposure=public` 项目的 **memory 正文落在公网机上**——该机被攻陷 = 这些项目的
  思维资产泄漏(爆炸半径止于已 opt-in 的项目,且公网**无私域凭据**);写面从"创始人点面板"扩大到
  "任意公网的手 deposit",**应用层准入(0064)因此承重更大**,钥匙管理成为主要风险;双栈两个接入面
  须长期守同一份契约,漂移要有 CI 守;`exposure` 一旦从 public 改回 private,**已出境的内容收不回来**
  (只能停止后续同步 + 轮换钥匙),这一点须在面板上明说。
- **后续动作**:新增设计章节 `docs/design/cross-domain-data-plane.md`(本 ADR 的 canonical 落地);
  `opc-cockpit.md` 补公网 server 的三个能力;`install-architecture.md` 的公网端点段补 `squad_get`/`squad_set`;
  `dumper/` 扩 bus 载荷与合并器;`oc-cockpit` 仓建 memory/squad server 与 team 前端。
  **squad 操作流的字段白名单、准入钥匙的形态与吊销,留实现期定。**

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/cross-domain-data-plane.md`;本文过期会被加历史 banner。
