---
doc: design
title: "/brain — 系统的导航手:三类问题 · 三层知识 · 零新增真相源"
status: draft
summary: "/brain 持有关于系统本身的只读知识,回答定位/导航/落位三类问题并给出判断,永不改变系统状态;人专用。知识分拓扑判据(人写)、名词表(join 投影)、活读面(实时)三层,分界线是会不会漂。不新造真相源:结构事实由 brain-mcp join 现有制品成唯一一份只读投影,本机现实复用 distribution release manifest,活状态实时读 Brain。落点为 entrypoint requirements + application://self resource。"
canon: brain-command
adrs: ["0117", "0115", "0102", "0095", "0093", "0088", "0084"]
last_reconciled: "2026-08-16"
---

# `/brain`

> **本章 = `/brain` 这条命令的单一真相源。** 它在命令面里的位置见
> [`command-surface.md`](command-surface.md);它要用的分层与扩展点见
> [`top-level-module-architecture.md`](top-level-module-architecture.md) §9.4;
> 它的披露纪律见 [`disclosure-plane.md`](disclosure-plane.md)。

## 0. 一句话

> **`/brain` 是 OC 的导航手:它持有关于系统本身的全部只读知识,回答「这是什么、归谁管」
> 「我现在该走哪条」「一件新的事在 OC 里怎么落」,并给出判断 —— 但它自己不开车。**

"导航手"同时钉住两件事:**它必须知道全图**(否则导不了航),**它不碰方向盘**(否则就是驾驶员)。

这与最初的诉求一致。`/brain` 立于 2026-06-18(commit `157ce00f`),当时定的判据是
"介绍脑统一管理的**每一类机制**(不只手面读能力)",纪律是"**只解释,永不做事**",
并封顶为"以后关于系统的只读需求进本命令,不开新命令"。本章不改这条判据,只把它在当前架构下重新落地。

## 1. 它回答哪三类问题

| 类 | 问题形状 | 例子 |
|---|---|---|
| **① 定位** | 这是什么 · 归谁管 · 数据在哪 · 哪个操作 · 权威章节在哪 | "Card authority 是谁""WorkItem 的数据在哪个 store、挂了怎么恢复" |
| **② 导航** | 我现在这种情况,该走系统的哪条路 | "推进一件事该先推敲还是直接落板""这活该我干还是交后台" |
| **③ 落位** | 一个**还不存在**的诉求,在 OC 里怎么实现 | "我想让 OC 每天给我一份昨天的花费""我要接一个新的外部消息源" |

③ 是本章相对旧形态新增的一半。它不是查表,要求同时知道**分层与所有权**、**各层扩展点**、
以及"什么该复用、什么才配新增"的判据 —— 全部来自
[`top-level-module-architecture.md`](top-level-module-architecture.md) §9.4,`/brain` 不另立第二份。

**③ 的输出边界(四件套,到此为止):**

```text
落在哪层 · 复用什么现成的 · 还缺什么 · 有没有先例
   ├─ 要判断值不值得做 ────→ /ask
   └─ 要拆图落板 ─────────→ /do
```

再往下就越界了:`/brain` 说清一件事**能怎么落**,不替人决定**该不该做**,更不替人**落**。

## 2. 边界

| 对照 | 分工 |
|---|---|
| `recall_*` | **`/brain` 读「关于系统」(meta);`recall_*` 读「系统里的数据」(业务)。** 立于 2026-06-18,一直有效 |
| `/ask` | `/ask` 推敲**这件事该不该做、天花板在哪**,产物是给 agent 的 prompt;`/brain` 回答**这个系统怎么回事、这件事在系统里怎么落**。前者对着"事",后者对着"系统" |
| `/next` | `/next` 答"轮到我处理什么"(有队列、有时效);`/brain` 答"这系统怎么运作"(无队列、随时可问) |
| `/do` | 落位 ≠ 落板。`/brain` 说清"落在哪层、复用什么、缺什么"之后,要真做转 `/do` |
| cockpit Action tab | **同一份知识面的两个入口,不是两套知识。** tab 在座舱、有执行;`/brain` 在手侧、只读。知识面纪律同源于 ADR 0088 §2.3 的"索引 + 按需拉" |

**人专用。** `/brain` 的输出是按人的带宽裁的;模型要定位应直接读名词表(§3 B 层),不绕一层给人看的散文。

## 3. 三层知识

| 层 | 内容 | 形态 | 变化速率 | 谁产 |
|---|---|---|---|---|
| **A · 拓扑与判据** | 主干流 · 岔路判据 · 五层所有权 · 扩展点 | 人写的正文 | 慢(月级) | 人 |
| **B · 名词表** | 谁管什么 · 数据在哪 store · 哪个操作 · 哪个 profile · canon 哪章 · 这个词**不是**什么 | join 投影 | 快(周级) | 机器 |
| **C · 活读面** | 当前 principal 实际看到的状态与本机现实 | 实时读 | 实时 | Brain / release manifest |

**分界线是"会不会漂"。** ADR 0088 §2.2 批评旧 `/brain`"静态文档必然漂移" —— 批评的是它复述
**名词与数值**(旧正文里反复写着"别背旧值")。拓扑与判据不漂,名词与计数才漂。故:

> **A 层正文里禁止出现任何可编译的事实**(Domain 清单、计数、store 路径,以及本命令未声明的操作名)。
> 要具体名词一律下钻 B 层。这是一道可机器守的门,不是纪律。

两处例外,都不会漂:

- **命令名、层名、概念名**属于拓扑,不在禁列。
- **本命令 `oc.requirements` 已声明的操作**可以在正文里指名使用 —— 声明与正文由同一次发布的闭包校验绑住,
  声明变了正文必须跟着变,不存在"背了旧值"的空间。**讲解系统时列举名词仍然禁止**,那是 B 层的事。

故这道门的精确形式是:正文出现的操作名 ⊆ 本命令已声明的操作集。

## 4. 数据从哪来:不新造真相源

按数据性质分三类,各归各:

| 类 | 数据来源 | 谁生成 | 新增真相源 | 新增制品 |
|---|---|---|---|---|
| **结构事实** | 现有各层制品 join | `brain-mcp/`(新增一个 compile) | 0 | **1**(唯一一份) |
| **本机现实** | `distribution/.gen/releases/<target>.manifest.json` | Distribution(**已有**) | 0 | 0 |
| **活状态** | Brain 只读操作与 Resource | 不落盘 | 0 | 0 |

### 4.1 结构事实为什么需要一份 join 投影

它是**投影,不是真相源** —— 每个事实仍归各自 authority 唯一持有,投影由它们确定性生成。
需要它的理由是两条硬约束,任一都无法靠"请求时读现有制品"绕过:

1. **成本。** 结构事实散在六份制品里,原始体量约 640 KB 量级(实测 2026-08-16);
   瘦身后的 join 索引约 70 KB,按层分片后单片 4–23 KB。不 join = 每问一个定位问题要吞几十万 token,
   或现场做六份跨文件 join。这正是 CLAUDE.md 第一性要消灭的那种边界熵。
2. **可达性(决定性的一条)。** 那些制品住在 one-creator 仓里,而 `/brain` 装到**任意机器、任意 workspace**。
   partner 在自己项目里敲 `/brain` 时仓根本不在。**数据必须被送到它面前,不能靠现场读仓里的文件。**

### 4.2 为什么结构事实不由 Distribution 生成

1. **越界。** Distribution 的不变量是只消费 AgentProfileRelease 与 Brain manifest 两份目标无关制品,
   不读 Domain/Team/Brain source(§9.2)。而结构事实要 join Storage layout、design frontmatter 与语义卡 —— 三者都不在那两份里。
2. **重复。** 结构知识是**目标无关**的:系统怎么组织,对每只 Hand 是同一份。按 target 编译会产出多份逐字节相同的东西。
3. **时效。** bundle 是快照,装完到下次 `oc sync` 之间会漂;而"离线可用"这个唯一优势不成立 ——
   `/brain` 无论如何都要连 Brain(C 层)。

**故结构事实归 `brain-mcp/` 生成并以 Resource 暴露。** 它已经是"把各层真相投影成机器可调用面"的那一层,
且 `brain-mcp/app/semantic/` 已有 join 型只读投影的先例(概念卡 → inventory/coverage):
不是 Domain、不注册 Manager,但有 compile + digest + 漂移门。self-index 是它的同类。

### 4.3 但 Distribution 负责校验与投递

```text
brain-mcp  ── 生成 self-index,注册为 Resource                     (产)
     ↓
/brain frontmatter  oc.requirements.resources: [ … ]              (声明)
     ↓
distribution release_resolver ── 闭包校验:查不到即 fail           (校验 + 投递)
```

中间那条声明通道是既有机制(entrypoint `oc.requirements`),不为本设计新增。

## 5. 落点

| 层 | 落点 |
|---|---|
| A · 拓扑与判据 | `distribution/entrypoints/specs/brain.md` 正文;扩展点表在 [`top-level-module-architecture.md`](top-level-module-architecture.md) §9.4 |
| B · 名词表 | `brain-mcp/ops/compile-self-index.py` → `brain-mcp/app/semantic/dist/self-index.v1.json`,由 `brain-mcp/app/self_resources_api.py` 注册为两条 Resource |
| C · 活读面 | `/brain` 的 `oc.requirements` 声明既有只读操作与 Resource;本机现实读 `distribution/.gen/releases/<target>.manifest.json` |

**两条 Resource,不是一条:**

| URI | 内容 | 为什么分开 |
|---|---|---|
| `system://index` | 表头:分层目录、每层条目数、`ambiguities`、`content_digest` | 第一次读要小。它回答"有什么、缺什么",不回答"具体是什么" |
| `system://layer/{layer}` | 一层的全部条目 | **分片才是省的来源。** 全量约七万 token,单片三到十六 k;整份读回来等于废掉这份制品 |

分层为 `L-1`(store)· `L0`(domain)· `L1a`(wire)· `L1b`(profile)· `L3`(entrypoint)· `concept` · `canon`。
它们是 `application://self/...` —— **唯一不属于任何 Domain 的 Resource**,因为它是 Domain 们的索引;
由 SurfaceRegistry 直接服务,不经任何 Manager。

> **接线剩余一步。** `compile-client-manifest.py` 按设计只在 Brain 的构建/运行环境里跑
> (它要的是 FastMCP 装饰后的真实 schema,不是离线解析器的第二份近似)。因此注册落地后需在该环境
> 重生成 `.gen/mcp-client-manifest.v1.json`,再把生成的两个 ref
> (`application://self/resource/system-index` 与 `application://self/resource/system-layer-layer`)
> 写进 `/brain` 的 `oc.requirements.resources`,由 `release_resolver` 的闭包校验接管投递。
> 在此之前 `/brain` 走本章 §6 的降级路径,并如实说明是降级。

**三处都是既有机制的填空,没有一处需要新机制:**
声明通道已存在(entrypoint requirements)、Resource 机制已存在(Brain SurfaceRegistry)、
join 编译骨架已存在(`app/semantic` 的 compile + digest + 门)。

### 5.1 self-index 的形状

```json
{
  "schema": "oc.self-index/1",
  "content_digest": "sha256:…",
  "sources":  [ {"artifact": "…", "digest": "sha256:…"} ],
  "layers":   [ {"id": "L0", "answers": "哪个一级公民,归谁管,有什么对象与操作"} ],
  "entries": [
    {
      "ref": "domain://workitem", "layer": "L0", "owner": "workitem",
      "truth":  {"kind": "sqlite-store", "paths": ["storage://oc.object-db#workitem", "…"]},
      "stores": [{"ref": "store://oc.object-db", "custody": "…", "recovery": "…"}],
      "wire":   ["domain://workitem/operation/…"],
      "profiles": ["profile://system/workitem-manager"],
      "canon":  ["canon://workitem-execution"], "concepts": ["…"],
      "provenance": {"artifact": ".gen/domain-surfaces.v2.json", "pointer": "domains[9]"}
    }
  ],
  "ambiguities": [ {"ref": "…", "gap": "…"} ]
}
```

硬约束,由 `self-index.schema.json` 与编译器共同守,`selftest_self_index.py` 逐条断言:

1. **无 `edges`、无 `axes`、无正文** —— schema `additionalProperties: false` 且显式把这些键设为 `false`,
   结构上无法退化成一张系统图。摘要一律截到一行:索引给地址与一句话,正文按需回源读。
2. **每条必须有 `provenance`**,指向存在的制品与可解析的位置。
3. **输入白名单** —— 编译器的每一次读都过 `_read`,白名单外的路径直接抛 `InputNotDeclared`。
   这是防止"手写一份分类表来补 join 不上的地方"复发的机制门,不是纪律。
4. **join 不上的进 `ambiguities`,不猜。**
5. 概念条目带语义卡既有的 `not` 字段 —— 定位问题有一半是"它**不是**什么",该字段一直存在却没有读者。

### 5.2 两处 join 断口

补法都是**让各自 owner 自己声明**,再加一道闭包门,不集中手写映射表:

| 断口 | 现状 | 补法 |
|---|---|---|
| Domain ↔ Storage | **声明已存在**:`truth.paths` 已用 `storage://<store-id>` 指向 store,住在仓内声明或外部系统的 Domain 则无此前缀。缺的只是**没人校验它解析得到** | `domain/compiler/catalog.py` 增闭包门:每个 `storage://` 引用必须命中 `storage/core/layout.yaml` 的真实 store,否则编译失败 |
| Domain ↔ canon 章节 | **声明缺失**:frontmatter 只有 `canon`/`adrs`,章节说不出自己讲哪个域 | design frontmatter 增可选 `domains:`(各章自己声明)+ `validate-adr.py` 闭包门:id 必须是真 Domain |

未声明 `domains:` 的章节(命令章、协议章、跨层章,以及尚无专章的 Domain)不报错,
由 self-index 的 `ambiguities` 如实登记 —— **缺连接是要暴露的事实,不是要猜的空缺。**

## 6. 四档披露

`/brain` 人专用,故成本按**人敲下它之后**计,常驻成本只有一行 description。

| 档 | 触发 | 读什么 | 代价 |
|---|---|---|---|
| 0 | 未敲 | 只有 frontmatter description | 几十字节 |
| 1 | 敲下 `/brain` | A 层正文(目标 ≤1 页,无可编译事实) | 0 次工具调用 |
| 2 | ①定位 / ③落位 | `system://` 分片 | 1 次 Resource 读 |
| 3 | 要落到现实 | 既有只读操作 + release manifest | 1–2 次调用 |
| 4 | 前三档都答不了 | 起后台 Agent run,**带着前三档结论开局** | 一次 run |

第 4 档从**默认路径**降为**最后一档**。它此前是默认,代价是"一次系统定位 = 一次后台 run + 让它自由阅读全部设计文档",
与降低边界熵的方向相反。

**C 层读状态只为解释,不为呈现。** 全局呈现在 cockpit,待决在 `/next`,健康在 Infra 查询。
`/brain` 读它们只是为了让答案落在这台机的现实上("你装的是这个版本,所以看不到那个能力"),不做仪表盘。

## 7. 与 `architecture/` 的关系

`architecture/` 顶层退役后,ADR 0102 立的三个问题由本章接管或明确放弃:

| 0102 的原始问题 | 本章 |
|---|---|
| `map` 系统由什么组成 | → ① 定位,由 self-index 回答 |
| `locate` X 归哪 / 谁管 / canon 在哪 | → ① 定位,由 self-index 回答 |
| `impact` 改 X 会影响什么 | **永久放弃,无接管者。** 如实登记,不由静态依赖门冒充接管 |

`impact` 当年的失败是**手段错**:用一张推测出来的依赖图去回答一个关于**规则**的问题。
③ 落位问题现在由 §9.4 的扩展点表回答 —— 规则是声明的,不是猜的。

退役时 `system-model.md` 中指向机读落点的一节**必须同步替换指针**为 `system://index`,不能只删不补。

## 8. 验收门

| 门 | 断言 | 可回归 |
|---|---|---|
| A 层纪律 | `brain.md` 正文不含 Domain 名 / 操作名 / 计数 / store 路径 | ✅ |
| B 层闭包 | 每条 `provenance` 可解析;`truth.store` ∈ Storage layout;`canon` ∈ design frontmatter | ✅ |
| B 层零手写 | 编译器读白名单外文件 → 非零退出 | ✅ |
| B 层无图 | schema 不接受 `edges`/`axes` | ✅ |
| 覆盖回归 | `ambiguities` 计数只许降不许升 | ✅ |
| 成本 | 常驻工具面字节不因本设计增加(Resource 不进 `tools/list`) | ✅ |
| 行为 | 定位类问题的后台 run 次数为 0 | ✅ 由 interaction receipt 断言 |
| ① ② | 情境 → 期望落点 / 期望命令,可 diff 的期望文本 | ✅ |
| ③ | 新诉求 → 期望"哪层 + 复用 + 缺口" | ⚠️ **判断题,人工抽查** |

③ 无法机器断言这一点必须如实写明,不得用"让一个干净 session 的 agent 回答几个问题"冒充验收门 ——
那是一次性人工抽查,判分主观、不可复现。

## 9. 不变量

1. **`/brain` 永不改变系统状态。** 可读任何只读面,可给判断与方案,落板 / 改声明 / 起活一律转交对应入口。
2. **人专用。** 不作为模型可自触的能力暴露。
3. **不新造真相源。** 每个事实仍归各自 authority;`/brain` 的一切知识都是投影或实时读。
4. **A 层不含可编译事实**,B 层不含正文与推测出来的边。
5. **未披露不等于禁止,已披露不等于授权** —— 沿用 [`disclosure-plane.md`](disclosure-plane.md) §4,`/brain` 的读面不替代 authorization。
6. **落位止于四件套**,不越界到"该不该做"(`/ask`)与"落板"(`/do`)。
7. **不开新命令。** 关于系统的只读需求进本命令,封顶法不破。

## 10. 相邻设计章

- [命令面](command-surface.md) · [`/ask`](ask-command.md) · [`/result`](result-command.md)
- [顶层模块架构](top-level-module-architecture.md)(§9.4 扩展点)
- [Disclosure Plane](disclosure-plane.md) · [Agent 接口编译架构](agent-interface-compilation.md)
