---
doc: design
title: "Memory 面 — 中心化 markdown · owner 记录 / members 可见 · Basic Memory 只被 brain-mcp 消费"
status: current
summary: "OC 的中心正文层由 Storage Catalog 定址：project.memory 存项目长期记忆，work.unit 存单期 Context/Backlog/产出，memory.global 存跨项目精选事实。owner 记归属，project.members 判 visibility；手侧只有可丢弃 cache，写回经 Brain MCP。Hermes private memories 是独立 provider authority，不与 OC Memory 双写。"
canon: memory-plane
adrs: ["0113", "0110", "0100", "0099", "0098", "0096", "0091", "0090", "0086", "0082", "0066", "0062", "0049", "0021", "0005"]
last_reconciled: "2026-08-12"
---

# Memory 面(memory-plane)

> **本章 = OC 正文层的单一真相源。** 它是 [`storage-plane.md`](storage-plane.md) 的第 ③ 格。
> 上下文的**生命周期**(什么时候必须写下来、关单怎么收)仍归 [`context-plane.md`](context-plane.md);
> 本章只管**它住哪、谁能看、怎么读写**。

## 0. 它填的是哪个缺口

[`concept-hierarchy.md`](concept-hierarchy.md) §2 把"记忆"命名为两横切之一并标 🚧 未建。真实缺口比
"整层未建"精确得多 —— memory 今天**已有**索引出境、ref 编译、MCP 读面(`recall_memory` / `context_read`),
**唯独没有人面读面**。按使命句(OC = 给人 / 给 agent 两种分辨率的编译器),**这一层只编译出了 agent 那一份**。

同时它**曾**散在三处物理面(storage-convergence M1 已并成一处,见 §2):

| 曾在 | 是什么 | tier |
|---|---|---|
| `~/.oc/work/<user>/<proj>/<wi>-<slug>/` | WorkItem Context 正文 | 1 |
| `hermes-home/projects/<slug>/memory.md` | 项目长期记忆 | 3 |
| `hermes-home/projects/<slug>/{docs,notes,resources}/` | 项目资料 | 2/3 |

而 [`context-plane.md`](context-plane.md) §2.4 早就写着持久度是**一根轴四个刻度**。
**同一根轴上的相邻刻度,今天用了三套存储、三套寻址、三套读法** —— 这就是"关单收割"一次都没跑通过的
结构性原因:它是**跨物理面的搬运**,而不是改一个字段。

本章把这三处并成一处。

## 1. 中心化:位置不再是状态

**所有 Memory 住在核心机的一个空间里;手上不留任何项目真相。**

ADR 0096 的承重句是「**ref 是身份,位置是状态**」,并为此建了 `locations[]` / `shared_at` /
`shared_revision` / `origin_hand_ref` / `sharing_required()` / `oc-work-bus` 一整套。
**中心化之后位置是常量**,那套复杂度存在的唯一理由消失,整体删除(清单见 `storage-plane.md` §6.1)。

三个直接后果:

| | 中心化前 | 中心化后 |
|---|---|---|
| 跨机 | git bus 推拉 + 陈旧判定 | **不存在**(只有一个位置) |
| 多用户串台 | 靠手侧目录分家 | 中心按 owner/visibility 下发 |
| 暴露机被攻陷 | 盘上有项目正文 | **盘上只有可丢弃 cache** |

## 2. 路径与作用域

布局语义的唯一实现是 `brain-mcp/domains/memory/memory_space.py`，物理地址由
Storage Catalog 在 composition root 整组注入：

```text
$OC_STORAGE_ROOT/durable/git/
├── projects/<project>/memory/              # project.memory · tier3 项目长期
├── projects/<project>/work/<unit>/         # work.unit · tier1 Context + Backlog + 产出
│   ├── context/{spec,plan,acceptance}.md
│   ├── reports/ · outputs/ · artifact-index.yaml
│   └── backlog/
└── global/memory/                          # memory.global · 跨项目精选
```

`project.memory` 与 `work.unit` 分开是生命周期边界：Project 长期记忆不随单期关单；Work Unit 整体
可移入 `_archive/`，但 `work://<project>/<unit>` 仍能稳定解析。

**路径里刻意没有 `<owner>`。** 按 owner 切目录会让同项目成员的结论互相看不见；
正确形状是按 project 布局、frontmatter 记 owner、`project.members` 判 visibility。它与
`work.runtime-db` 按 principal 物理分库的方向有意不同。

生产只接受 `OC_STORAGE_ROOT`，并要求 `memory-work` 与 `oc-core` activation 已验证；五个路径 port
必须在 composition root 整组注入。`OC_MEMORY_ROOT` 只允许显式隔离测试，迁移器通过自己的
`--legacy-home` 读取旧源；运行期没有 `HERMES_HOME`/repo fallback、双读或半切状态。

寻址仍是 `work://<project>/<wi_id>-<slug>`(ADR 0096 建的 scheme,身份恒定)。tier3 用
`memory://<project>/<note>`。

**两道校验刻意分开、缺一不减**:`context/api.py::parse_ref()` 守**语法**(scheme 在白名单里),
`memory_space.parse_work_ref()` 守**布局**(单元名合式 + 无 `..` 穿越);`resolve()` 再用
`Path.resolve()` + `relative_to(root)` 兜第二道防穿越。负例一律返回 `None` —— 穿越 / 非法单元 /
未注册 scheme **同貌**,不泄漏"存在但不给你看"。

> ⚠️ **加一个 ref scheme 必须五处同时登记,否则静默失效。** 闸在
> `brain-mcp/tests/selftest_ref_schemes.py`(「要么五处都在,要么哪儿都不在」):
> ① Context derived view 的 `templates[]`(**声明源**)· ② 样例 · ③
> `brain-mcp/app/context_reader.py` 的 handler 表 · ④
> `brain-mcp/kernel/boundary/egress.py::WORKITEM_REF_SCHEMES` · ⑤ 对应的 `@mcp.resource`。
>
> 历史:`work://` 2026-08-06 进 `workitem.schema.json` 就算"上线",三个消费口一个都没接,
> 后果是 `context_read` 一律 `not_found` 且**座舱里每个新 WorkItem 的 `context_ref` 恒为 null**,
> 而三处失效全是静默的。**同一个坑 `egress.py` 隔 160 行踩过两次** —— 说明它不是个人疏忽,
> 是这个动作当时没有闸。M1a 起 `work://` 五处齐备,闸也建了。
>
> **另有一道范围更小的声明侧闸**:`context/ops/validate_registry.py --scheme-registration`
> 只查前三处(声明源 · reader handler 表 · `WORKITEM_REF_SCHEMES` 单向包含)。
> 两道合起来才是一圈,别把其中一道当成全部。
>
> 判据方向别写反:**context read scheme ⊆ `WORKITEM_REF_SCHEMES`**(不是相等)——
> 后者还含 `agent`/`goal`/`kanban`/`principal`/`workitem` 这些**不是可读正文承载**的 ref 族。
> `read_schemes()` 今天从 `templates[].uriTemplate` 的前缀**派生**,不再是独立字段:
> 少一个字段 = 少一个漂移面。

## 3. owner × visibility:两根轴,不是一根

ADR 0091 §2 原话:**owner(排他)→ 谁能改/撤/领;visibility(可共享)→ 谁能看。**
同一块地方两个人协作,靠的是共享**可见性**,不是共享**所有权**。

| 轴 | 落在 | 语义 | 谁判 |
|---|---|---|---|
| **owner** | 每篇 frontmatter 的 `owner` | 这篇是**谁写的** | 只记录,不控读 |
| **visibility** | **`project.members`** | 谁能看这个项目的 Memory | **业务层判** |

**这条设计顺手救回一个死字段。** `project.members` 曾是 5 个项目 0 个写、`project_upsert` 连参数
都没有的零承重字段,而可见性判据只能退化成"没声明就是可见"。③ 建立后它成为 Memory 可见性的唯一声明源。

✅ **已承重**:唯一判据源是 `projects_registry.members_of()`,由 `brain-mcp/app/wiring.py` 同时注入
`memory_center` 与 `workitem_dispatch` —— **刻意不在 memory 侧另写一份**,否则会出现"手读得到但
座舱看不见"这类最难查的不一致;它与 `work_next` / 快照裁剪走同一条规则。

> ⚠️ 走 `members_of()` 而不是 `read()`:后者在项目缺失时的行为不同。另注意 `members` 需要人
> **手写一次**才生效 —— 迁移不会凭空造出成员名单。

**fail-closed 同貌**(`memory_center`):看不见 · 不存在 · 语法不合,三者一律 `MemoryNotFound`。
能区分"没有这个项目"与"有但不给你看"本身就是一条信息泄漏。但**读门自己坏了 ≠ 对象不存在** ——
那是部署故障,原样上抛。契约不过(frontmatter / 体积 / 单元名)则用**另一个** `MemoryRejected`:
与 not_found 不同貌是对的,那条是调用方自己写错了,告诉他错在哪不泄漏任何别人的东西。

同理 `project.exposure`:它今天塌成"`description` 能不能出境"(`kernel/boundary/egress.py`),
而 ADR 0066 给它的原职责就是"**项目正文能否出私域**"。③ 一建立它就重新承重 —— 正文出境走它。

**owner 只记不控**的理由:Memory 是运行期资源(恒有 owner,`tenancy.md` §1),但读权由项目成员关系
决定。写权按 owner + 成员关系判(见 §6)。

## 4. frontmatter 契约

唯一实现:`memory_space.frontmatter_errors()`。

```yaml
---
doc: spec | plan | acceptance | report | note   # 文种,闭集来自 context/api.py::doc_ids()
tier: 1 | 3                                      # TIERS = (1, 3),没有 2
owner: <user-id>                                 # 谁写的(只记录),必填且非空
workitem_ref: workitem://<project>/<wi_id>       # tier1 必填;tier3 可空但给了就得是 workitem://
---
```

**tier1 必须锚回一件活**,否则收割时无从判断它该不该退役 —— 这是 `tier == 1` 那条校验的理由。
坏 frontmatter 不抛异常、返回 `{}`(`read_frontmatter`):一篇写坏的文档不该让整次读崩。
`owner_of()` 判不出返回 `""`,**不兜底给创始人** —— 同 `ownership.owner_of` 纪律。

正文内用 `[[wikilink]]` 互链。

**tier 是字段,不是目录语义。** 于是关单收割那一步从"跨物理面搬运"降成 **改 `tier: 1 → 3` + 移出单期目录**,
两个可回滚的动作。这是 §0 那个"收割从没跑通"的直接修法。

文种闭集**沿用 context 域的声明**,不引入第二套词汇(见 §5 边界三)。⚠️ 声明源自 ADR 0100 起
是各域 `domain.yaml` 的 `carriers[]`,经 `context/api.py::doc_ids()` 派生 ——
旧的 ~~context/core/context-registry.yaml~~(已删) 已随 registry 退役删除,别再引它。

## 5. 引擎:Basic Memory,以及三条边界

选它的判据只有一条:**markdown 是真相源,索引是派生的**。这与 I-1/I-3 天然一致,也意味着
"以后换引擎 = 重建索引",而不是数据迁移。(Mem0 / Zep / Letta / Cognee 都是把真相抽进库,
换引擎是迁移;且它们解决的是"从对话流抽取显著事实",与本章 90% 的需求 —— 按地址取整篇文档 —— 无关。)

### 边界一:它只被 brain-mcp 消费,不直接暴露给手

Basic Memory **没有租户模型**,自己不认识 owner。任何直连它的客户端都能读全部。
所以它被 `brain-mcp/domains/memory/bm_engine.py` 独占消费 —— 同
`kernel/oc_store.py` 收口 `oc.db` 是同一条反腐层纪律(ADR 0033):
**一个 authority 一个 import 站点**。

memory 域内部刻意分三层,**换引擎只动第三层**:

| 层 | 模块 | 管什么 |
|---|---|---|
| 布局 | `memory_space.py` | 路径怎么拼、ref 怎么解 |
| 业务 | `memory_center.py` | 谁能看、谁能写、写进去合不合契约 |
| 索引 | `bm_engine.py` | 引擎(Basic Memory) |

**owner / visibility 闸在业务层**,不在引擎里。体积上限也在业务层:单次读 `MAX_BYTES` 256 KiB
(与 `context_reader` 的 byte budget 同量级)、单篇写 `MAX_WRITE_BYTES` 1 MiB
(超了大概率是把二进制/日志当正文写)。

**Python < 3.12 不是拦路虎**:`OC_MEMORY_ENGINE=fs` 兜底后端的读写与归属一个字不受影响,
只是检索降级成朴素扫描 —— 而按地址取整篇(约 90% 用量)本来就不需要索引。

### 边界二:写路径唯一(经本模块),索引异步

> ✅ **M0 实测已跑(2026-08-07,basic-memory 0.22.1),并推翻了本条的初稿论证。**

初稿的理由是「它靠 watch 重建索引,两个写者会竞态,而索引漂是静默的」。实测两条都不成立:

| 初稿假设 | 实测 |
|---|---|
| 外部写文件会让索引静默漂 | ❌ **它自己对账**:每次 CLI 调用带一次 sync;外部改文件后不 reindex,`search-notes` 照样查到新内容 |
| 写后同步 reindex 即可 | ❌ **`bm reindex` 有 ~8.5s 固定开销**(onnxruntime + 向量模型加载),与条目数几乎无关 —— **写路径上同步调不可接受** |

**修订后的形态:写走文件(OC 原子落盘),索引异步/批量。**
索引落后是**可见且可重跑**的(`bm status` 报 `+N new`),不是不确定的竞态。

写路径仍然唯一(经 `bm_engine`),但理由变了:**不是防竞态,是让"换引擎"是一处改动**。

**M0 其余实测(逐条影响了实现):**

| # | 结论 |
|---|---|
| 命令名 | **没有 `bm sync`**;是 `bm reindex` · `bm status` · `bm doctor` · `bm tool search-notes <query>`(位置参数) |
| 搜索输出 | JSON,带 `results[].file_path`(相对 Memory 根)—— 用结构化字段,不从文本抠 ref |
| 多 project | ✅ `bm project add <name> <path>`,动态,无需重启 |
| headless | ✅ `bm mcp --transport stdio\|streamable-http\|sse` 可常驻 —— 若日后要摊薄 8.5s 启动,走这条 |
| **frontmatter** | ⚠️ **它会写回文件**:注入 `permalink:` 键。OC 的四个键逐字保留,但 **git 会看到引擎产生的 churn**。已知代价,不是故障 |
| wikilink | ✅ `[[...]]` 被解析进图 |
| 依赖足迹 | ⚠️ **110+ 包**(onnxruntime / fastembed / 向量模型)· **要求 Python ≥ 3.12** · Windows 长路径下装不上(pyright stub 超 MAX_PATH,需短路径或开长路径支持) |

### 边界三:只用它的存储 + 索引 + wikilink,不用它的 observation 类型系统

它有一套 `[decision]` / `[requirement]` 类型化 observations。OC 已有自己的文种闭集
(`context/api.py::doc_ids()`,派生自各域 `carriers[]`),**两套词汇会立刻产生歧义**。
故只取存储层能力,语义层保持 OC 唯一。

### 运维:安装方式与 reindex 成本(核心机实测,2026-08-08)

系统 Python 受 **PEP 668** 管(`externally-managed-environment`),
`pip install --user basic-memory` **不通**。核心机(Ubuntu · Python 3.12.3)实测可行的是:

```bash
uv tool install basic-memory        # 装出 basic-memory 与 bm 两个可执行
```

**reindex 成本比开发机估的更高**:核心机 7 个文件 **44.7s**,且它**遍历全部 project**。
耗时主要在**向量嵌入**,即随条目数增长 —— 比"固定启动开销"的原估计更不利,
因此**更强地**支持 §5 边界二那条「不在写路径上同步 reindex」。

### 边界四:它是一个新的可静默失败的活动部件

按本仓自己的教训(gateway-default 停 9 天无人知,ADR 0058),它上线必须:
进 `infra/core/components.yaml` · 带 `doctor.check` · `critical` 标注 · 有恢复路径。
**装上不等于接上。**

## 6. 读写路径

```
手(CC/Codex)                     brain-mcp                    Basic Memory
    │                                │                              │
    │  memory_read / memory_write ──▶│ ① 解析 principal              │
    │            (MCP)               │ ② 判 visibility(members)      │
    │                                │ ③ 判写权(owner + 成员)        │
    │                                │ ④ 委派 ─────────────────────▶│ 读/写 md + 重建索引
    │◀───────────────────────────────│                              │
    │                                │
    │  cache 下发(按 visibility) ◀───│
    ▼
~/.oc/cache/<project>/<wi>-<slug>/   ← 可丢弃工作副本
```

### 手侧可丢弃副本

| 性质 | |
|---|---|
| 目录 | `~/.oc/cache/...` —— **名字里带 `cache`**,不带 `work`。名字要自己说出它不是真相 |
| 可删 | 随时,不需要任何前置 |
| 备份 | ❌ 不备份、不进 git |
| 换机 | 重拉即可,零迁移 |
| 内容 | 只含这只手按 visibility 能看的那部分 |

**为什么保留本地文件而不是纯远程读**:CC / Codex 的整个工具链是文件原生的(`grep` / `read` / `edit`)。
让它们改用 MCP 读 `spec.md` 是逆着工具走,且正文过 MCP 进上下文更贵。
**"手是干净的"判据是"有没有真相",不是"有没有字节"** —— cache 满足前者。

### 写回走 MCP,不走 sync / 不走 git

三个候选里选 MCP 写(定于 2026-08-07):

| 选项 | 为什么不 |
|---|---|
| sync 命令推 | 重新引入冲突处理与"推没推"状态 —— 那正是本章要删的东西 |
| git | 又一条 bus,同上 |

**MCP 写让"中心是唯一真相"成为结构性质而不是纪律。** 代价:agent 写产物时调工具而不是 `Edit`,
这一条要写进手侧 command/skill。

并发用与 WorkItem 同款的 **revision OCC**,不引第二套语义。

## 7. 与 ② oc.db 的分工

见 [`storage-plane.md`](storage-plane.md) §4。一句话:**② 装有界的、要被查询或锚定的;③ 装无界的、
要被整篇读进上下文的。** 故 `ask{verbatim, premises, not_this}` 与 `ledger[]` 留在 ②
(它们要被逐条锚定与校验孤儿),spec / plan / acceptance / reports 去 ③。

## 8. 备份

③ 是 authority，必须进备份。`project.memory` / `memory.global` / `work.unit` 位于
Storage durable Git，经 `backup_git.py` 单向 push 并以远端 ref receipt 验证。
**索引不进备份** —— 它是 `derived.indexes`，可重建。

## 9. 与 Notebook(④)的边界:判据是接收者,不是内容

| | ③ Memory | ④ Notebook(SilverBullet) |
|---|---|---|
| 主写者 | **agent** | **人** |
| 主读者 | **agent**(下一轮编译的原料) | **人**(座舱只读页,ADR 0090) |
| 存在理由 | "下一轮拿什么当底" | "我过去想明白了什么" |
| 作用域 | 项目 / WorkItem | 无作用域,是你的 |

**允许 ④ → ③(经人审门);禁止 ③ → ④。** agent 干活的痕迹不该污染你的思考笔记 ——
与 ADR 0021 那条"USER.md 谁都不碰"同源。

**SilverBullet 不能当 ③ 的引擎**,理由不是偏好:它的 **Space Lua 会执行代码**(服务端还有
headless-Chrome Lua runtime),而 ADR 0082 已把 notebook 判为"需关 Space Lua 或只读暴露"才进档 2。
notebook 今天没事是因为**人写人读**;若拿它当 agent 主写的 Memory,就是把写入面直接接到一个能执行
代码的运行时上 —— 正是 ADR 0082 那条红线。

## 10. 关键不变量 / 边界

- **位置是常量,不是状态。** 中心是唯一真相;任何"这份在哪台机上"的字段都不该复活。
- **owner 只记录,visibility 才控读。** 运行期资源恒有唯一 owner;共享的只是可见性。
- **引擎只被 brain-mcp 消费**,租户闸在业务层 —— 引擎自己没有租户模型。
- **写路径唯一,经 `bm_engine`。** 理由不是防竞态(M0 实测推翻了),是让"换引擎"是一处改动。
- **只取引擎的存储/索引/链接能力**,语义词汇保持 OC 唯一(`context/api.py::doc_ids()`)。
- **手侧只有 cache**:可删、不备份、不进 git、按 visibility 下发(中心按 `project.members` 判,
  **不是全量拷贝**)。
- **tier 是字段** —— 收割 = 改字段 + 移目录,不是跨存储搬运。
- **新增 ref scheme 必须同时登记五处**(templates / 样例 / reader handler / egress / `@mcp.resource`),
  否则静默失效;闸是 `selftest_ref_schemes.py`。
- **③ 与 ④ 分开,判据是接收者**;单向边 ④→③,禁 ③→④。
- **引擎进 `components.yaml` 且带 doctor** —— 装上不等于接上。

## 11. 相邻章节

| 想知道 | 去哪 |
|---|---|
| 六种介质、三条不变量、字段终态归属 | [`storage-plane.md`](storage-plane.md) |
| 上下文生命周期、溢出与收单、持久度四档 | [`context-plane.md`](context-plane.md) |
| WorkItem / Card / Run 的执行语义 | [`workitem-execution.md`](workitem-execution.md) |
| 归属与隔离的判据 | [`tenancy.md`](tenancy.md) |
| 学习回流怎么进 team/core | [`learning-loop.md`](learning-loop.md) |
| 怎么落地 | [`../briefs/storage-convergence-spec-and-plan.md`](../briefs/storage-convergence-spec-and-plan.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
