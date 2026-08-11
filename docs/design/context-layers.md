---
doc: design
title: "上下文 — 有哪些东西 · 各自怎么到 LLM 手里"
status: current
summary: "Context 的模型收成两个概念:一条 Source 是『真实存在、有地址的东西』(20 条),exposure 说它怎么到 LLM 手里(injected 系统自动注入 / documented 靠一句说明 agent 自己去读 / flowed 走 OC 流程经工具拿到 / none 不进 LLM)。subject 与 medium 降为属性;tier 是派生的历史编号。唯一守真实机制的闸:documented 的目录必须真的在 CLAUDE.md 里被提过"
canon: context-layers
adrs: ["0112", "0101", "0021", "0057", "0061", "0062", "0069", "0080", "0081", "0085", "0086", "0091", "0095", "0096", "0098", "0099", "0100"]
last_reconciled: "2026-08-11"
---

# 上下文(context)

> **本章 = 「系统里有哪些上下文、各自怎么到 LLM 手里」的单一真相源。**
> 正文住哪、谁能看、怎么读写 → [`memory-plane.md`](memory-plane.md)。
> 介质与备份 → [`storage-plane.md`](storage-plane.md)。上游协议 → [`domain-resource-protocol.md`](domain-resource-protocol.md)。

## 0. 两个概念,没有第三个

**① Source** —— 一个真实存在、有地址的东西。`CLAUDE.md`、`docs/design/`、某件活的 `spec.md`。
判据只有一条:**它有地址,能被取到**。

**② exposure** —— 它**怎么到 LLM 手里**。四个取值,闭集。
⚠️ **这个字段的语义归 [`disclosure-plane.md`](disclosure-plane.md),不归本章**(2026-08-08 划清):
本章管「工作过程中产生的东西怎么积累、精简、上浮」,「怎么到 LLM 手里」与它正交。
字段声明在 `carriers[]` 里只是因为**它跟着被描述的对象走**(同 `medium` 归 storage-plane)。
列在这里是为了让全局表读得懂,不是本章拥有它:

| exposure | 机制 | 谁 |
|---|---|---|
| `injected` | 系统自动进窗口,agent 什么都不用做 | `CLAUDE.md` · `MEMORY.md` · `USER.md` · Skill 名录 |
| `documented` | **一句说明**告诉它存在与在哪,agent 自己去读 | `docs/` 下六个文种 |
| `flowed` | 走 OC 流程时经工具自然拿到 | `spec` · 项目记忆 · recall |
| `none` | 不进 LLM(它**是**窗口,或只给机器) | 会话 transcript · 卡内上下文 |

其余全是 Source 的属性:`subject`(谁的生死界定它)· `medium`(住哪)· `role` · `truth_owner` ·
`schema`(有 ⟺ 它是一个文种)· `promote_to`/`evict`(主体终结时去哪)。

## 1. 全局表(20 条,`context/.gen/carrier-catalog.yaml` 派生)

```
exposure    id                       medium         subject       声明域     人读?
──────────────────────────────────────────────────────────────────────────────────
injected    claude-md                git-repo       project       context    只 agent
            oc-skills                git-repo       project       context    只 agent
            global-memory            memory-center  principal     memory     只 agent
            user-profile             federated      principal     memory     只 agent  (USER.md,谁都不碰)
──────────────────────────────────────────────────────────────────────────────────
documented  design                   git-repo       project       context    人 + agent
            adr                      git-repo       project       context    人 + agent
            research                 git-repo       project       context    人 + agent
            product                  git-repo       project       context    人 + agent
            runbook                  git-repo       project       context    人 + agent
            reference                git-repo       project       context    人 + agent
──────────────────────────────────────────────────────────────────────────────────
flowed      spec                     memory-center  workitem      workitem   人 + agent
            plan                     memory-center  workitem      workitem   人 + agent
            report                   memory-center  workitem      workitem   人 + agent
            artifact-index           memory-center  workitem      workitem   只机器
            project-memory           memory-center  project        memory     只 agent
            global-notes             memory-center  principal     memory     只 agent
            runlog                   memory-center  principal     memory     🚧 planned
            central-desk             filesystem     principal     context    人 + agent
──────────────────────────────────────────────────────────────────────────────────
none        hand-session-transcript  federated      hand-session  execution  ── 会话本身
            hermes-card-context      federated      hand-session  execution  ── 卡内上下文
```

**这张表就是透视**:左列答"怎么到 LLM 手里",右边答"东西在哪、归谁"。
一条命令重出:`python3 context/ops/validate_carriers.py`。

## 2. 一次干活时它们怎么串起来

```
你说一句话
  └─ 会话窗口                      ← 大部分 token 烧在这,OC 管不着,收工即散
       ├─ injected 那四条每轮都在
       ├─ documented 那六个目录:agent 看见 CLAUDE.md 里的说明,要用时自己 Read
       ├─ flowed 那几条:work_context / recall_memory / context_read 按需取
       └─ 收工 promote ↓
  spec/plan/report                  ← 这件活的自足上下文,关单即退役
       └─ 只有 spec 能再 promote ↓
  design(git) · project-memory · global-memory   ← 真正复利的三处
```

**19 条里只有 4 条能上浮**:`spec`(→ project, principal)· `design`(→ principal)·
两条会话 transcript(→ workitem, principal)。其余要么原地退役,要么就地 archive。

两条 `hand-session` carrier 的全部价值就在 `promote_to`:**不入表 ⟹ 那条上浮边不存在
⟹ 会话结论永远上不来**。它们 `exposure: none` 是因为它们**是**窗口,不是进窗口的东西。

## 3. 唯一守真实机制的那道闸

> **`exposure: documented` 的每个 `dir`,必须真的在 `CLAUDE.md` 里被提到。**

实现:`context/api.py::carrier_rule_errors()` 规则 2。判据直白 ——
documented 这一档的全部机制就是「一句说明让 agent 知道它存在与在哪」,
**说明不在入口里,这一档就是空的**。

上线当天它就抓到三条真缺口:`docs/adr` · `docs/research` · `docs/product`
在 CLAUDE.md 里一个字都没提过 —— 一只手从入口出发**根本不知道这些目录存在**,
只能靠撞见。已补(见 `CLAUDE.md`「项目里有哪些文档」一节)。

其余四条规则:id 跨域唯一 · `truth_owner` 与所在域一致 · `promote_to` 只许指向寿命更长的
主体 · `reads_via` 可追溯到已登记模板。另有孤儿闸(`orphan_errors`):主体终结时每条
carrier 必须命中 `promote_to` 或 `evict`,否则它会**静默消失**。

## 4. 兼容:`tier` 是派生的历史编号

```
tier = f(subject, medium)      唯一实现 context/ops/derive_tier.py
```

| subject | medium | tier |
|---|---|---|
| `hand-session` | federated | 0 |
| `workitem` | memory-center | 1 |
| `project` | git-repo | 2 |
| `project` | memory-center | 3 |
| `principal` | memory-center / federated / filesystem | 3 |

它活着只因为 `api.doc_ids(tier=…)` 与 `plane == "work" ≡ tier == 1 ∧ 有 schema` 这类断言被
ADR 0061/0086 这些 **append-only 的正文**引着,改不了。**读到 tier 当它是历史编号,别用它推理。**

表外的 `(subject, medium)` 组合**一律抛错,不 fallback** —— 那说明有一类上下文不在模型里,
是设计问题,要回本章改表。

## 5. 2026-08-08 简化:删了什么、为什么

上两轮设计(ADR 0100 M1–M6)引入的复杂度,按模块自己的尺子
(**没有读者、也没有闸的就是死字段**)清了一遍:

| 删掉 | 为什么 |
|---|---|
| **索引树**(`root` / `root_ref` + 根唯一 / 孤儿枝 / 跨树挂靠 / 环检测四条闸) | 它守的是**声明自洽**(链接得上就绿),不是**机制通畅**。实证:`design → design-index → claude-md` 一直绿,而 CLAUDE.md 从没提过 `docs/design/` —— 手根本走不到。换成 §3 那条 |
| `subject` 当唯一主轴 | C0 既是**窗口**又被当成一层,模型因此失去透视能力。降为属性 |
| 旧 `entries()` 兼容视图 + `kind`/`form` 派生 + 两张桥表 + `parity_rows` | 17 处引用里只有 1 个真外部消费者,其余全在给这个视图自己对账 |
| `--tier-parity` / `--registry-parity` 两道闸 | 迁移脚手架。旧注册表删掉后它们比对的是 carriers 跟自己派生的视图 —— **自己跟自己对账,永远绿**,比没有门更糟 |
| `compact_context.py` / `promote_context.py`(189 行) | 只打印清单、明确拒绝干活,**除架构闸外零调用者**。它们不写任何东西,按不变量 4 的定义本就不该在用例清单里 |
| 10 个字段:`owner` `ref` `visibility`(19 条一条没用)· `writer`(都写、0 代码读)· `root` `root_ref` `budget` · `accrual` `compact` `trigger`(唯一读者是同批删的) | 同一把尺 |
| 4 条 carrier:`design-index` `adr-index`(树胶水,与 `design`/`adr` 指同一目录)· `semantic` `harness-payload`(既不到 LLM、也不是 promote 端点) | 一条 carrier 要么能到达 LLM,要么是上浮边的端点 |

**净效果**:23 → 19 条 carrier · 25 → 16 个字段 · `derive_tier.py` 168 → 68 行 ·
9 条 carrier 闸 → 5 条 + 1 条孤儿闸 · 少两个 usecase 文件。

> ⚠️ **`budget` 是有意删的,不是漏的。** 它只在 1 条上声明过、没有任何闸、唯一读者是被删的
> usecase。**要加回来必须同时带一道闸** —— 否则它只是一个没人执行的数字。
> 同理:`audience` 今天**也没有代码读者**,保留是因为它是唯一回答「这东西人读不读」的字段,
> 而两个接收者两种分辨率是使命句本身。这一条是例外,记在这里免得下次又被当成死字段删掉。

## 6. 模块怎么组织(ADR 0101)

**总-分-分。** 总持协议与读门,**分**是 component —— 一个 component = **一类上下文的协议与工具**:

```
context/
├── api.py · core/carrier.schema.json · ops/ · materialize/   总
├── documents/   六文种:schema + 模板 + validator + 索引生成器
├── workitem/    单期:work-doc.schema + 模板 + 物化器(跑在手上)
├── memory/      (空:只有协议,实现在 brain-mcp/domains/memory/)
└── session/     (空:federated,OC 不拥有)
```

每个分沿用既有四段骨架 `core/ + materialize/ + ops/`,**不发明第七种目录形态**
(见 [`declaration-modules.md`](declaration-modules.md))。

**声明源不在 `context/`。** `carriers[]` 住拥有真相的那个 domain(ADR 0099):

```
<domain>/domain.yaml 的 carriers[]        ← 声明源:context 8 · workitem 4 · memory 5 · execution 2
   │ context/materialize/compile/carriers.py
   ▼
context/.gen/carrier-catalog.yaml         ← 派生物,--check 守漂移
   │ context/api.py                        ← 唯一读门
   ▼
doc_ids / templates / read_schemes / tier / harvest_destinations
```

`component` 字段说这条归哪个分,**同时是 `schema`/`template` 的解析基准**
(`context/<component>/core/` 与 `context/<component>/materialize/`)。

> ⚠️ **component ≠ domain,刻意不对齐。** `context` 一个 domain 拆成 `resident` + `documents`
> 两个 component(前者每轮自动注入、后者靠说明去读,机制完全不同);`memory` component
> 横跨 `memory` 域与 `federated` 两个 truth_owner。绑死它们就会重演本章第一版那个错 ——
> 把**窗口**(C0)当成了**一层内容**。

字段闭集在 `context/core/carrier.schema.json`(`additionalProperties: false`)。
**加字段前先问它对应哪一个消费者或哪一道闸** —— 答不出就是死字段。

### 三处不属于 context 的已搬出(ADR 0101)

| 搬走 | 行 | 去哪 |
|---|---|---|
| `validate_domains.py` · `gen-domain-capabilities.py` · `domain-manifest.schema.json` | 873 | **`domain/`** —— 一级资源管理协议 |
| `slot_cost.py` | 224 | **`team/team-ops/`** —— 常驻成本度量归 ⑥ 治理面 |
| ~~`gen-disclosure-plane.py`~~ | 105 | **删**(ADR 0101):它编的 L0/L1 投影零生产消费者 |

`context/` 4404 → 3202 行。判据:8 个 domain 里只有 4 个有 `carriers[]`,
且 `carriers` 在 manifest schema 里本就是**选填** —— 一个与 context 强相关的容器不会有一半是空的。

## 7. 本章不拥有什么

| 那一半 | 归谁 |
|---|---|
| 正文住哪 · 谁能看 · 怎么读写 | [`memory-plane.md`](memory-plane.md) |
| 六介质 / 派生物 / 备份三层 | [`storage-plane.md`](storage-plane.md) |
| A2A / MCP / OC 三层归属、读法、协议映射 | [`context-plane.md`](context-plane.md) §1 §4 §5 |
| records 文种规则 / install 分发 | [`idp-standards-layer.md`](idp-standards-layer.md) |
| 一级资源的 truth/ops/manager 协议 | [`domain-resource-protocol.md`](domain-resource-protocol.md) |
| 常驻名录怎么编 | [`disclosure-plane.md`](disclosure-plane.md) |

**本章一份实例正文都不装。**

## 8. 关键不变量

- **两个概念:Source + exposure。** 加第三个概念前,先证明它对应一个消费者或一道闸。
- **`exposure: documented` 的目录必须在 `CLAUDE.md` 里被提过** —— 这是唯一检真实机制的闸。
- **`subject` / `medium` / `tier` 都是属性**,不是分层的轴;`tier` 只是历史编号。
- **主体终结 ⟹ 每条 carrier 必须命中 `promote_to` 或 `evict`**,否则判孤儿。
- **`promote_to` 只许指向寿命更长的主体**(hand-session < workitem < project < principal)。
- **表外 `(subject, medium)` 一律抛错**,不 fallback —— 那是设计缺口,不是实现细节。
- **没有读者、也没有闸的字段就是死字段。** 这把尺不能只用一次。

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
