# 上下文编译器 · `/ask` + `/result` —— 详细规格 + 实施计划

> **权威决策** = [ADR 0095](../adr/0095-context-compiler-ask-result-front-and-back-end.md)。
> 本文只讲**怎么落**。设计现状归 [`design/command-surface.md`](../design/command-surface.md)。
>
> **这份文档给谁**:一个逐步照做的实现者。遇到本文没规定的设计选择,**回 ADR 0095 找判据**;
> 判据也没覆盖的,停下来问,不要自己发明。

---

## 0. 五条不可破的法则

1. **`/ask` 零存储。** 它的产物是屏幕上那份给 agent 的 prompt;需要活下去的只有关注点清单,
   由 `/do` 写进 WorkItem。**绝不新建 map 文件、状态机或第二个 store**(ADR 0081)。
2. **`verbatim` 永不参与控制。** 只作为文本进 prompt 的定界块,不参与路由、不参与权限、
   不拼路径。纪律逐字复用 `brain-mcp/intent/consult/profile_ask.py` §0.3。
3. **能查的不问。** 声明层(`goal/` `project/` `team/` `docs/TODO.md`)、board、repo 能回答的,
   一律去查,不许问人。
4. **一次只问一个问题**,且**每个问题自带推荐答案**。
5. **台账条目必须锚定。** `verdict == "new"` ⟺ `ref == "new"`;其余 `ref` 必须指向意图里
   存在的条目。孤儿 = 校验红。

---

## 1. 数据契约(`workitem/core/workitem.schema.json`)

两个新的**可选**顶层字段。可选是硬要求 —— 存量 WorkItem 一件都不能因此校验失败。

### 1.1 `ask`

```jsonc
"ask": {                      // /ask 的产物,由 /do 落卡时写;可省
  "type": ["object", "null"],
  "additionalProperties": false,
  "properties": {
    "verbatim":  { "type": "string",  "maxLength": 8000 },   // 人的原话,一字不改
    "premises":  { "type": "array", "maxItems": 32, "items": {"type":"string","maxLength":2000} },
    "not_this":  { "type": "array", "maxItems": 32, "items": {"type":"string","maxLength":2000} }
  }
}
```

- `premises` = 这件事成立所依赖的、被当成理所当然的前提(unknown-unknown 探针的产物)。
- `not_this` = 验收的**反例**(红绿例的另一半;`success_criteria` 是正例)。
- 三个子字段都可省 —— `/ask` 没跑过的 `/do` 依然合法。

### 1.2 `ledger`

```jsonc
"ledger": {                   // /result 的四态台账;默认空数组
  "type": "array", "maxItems": 512,
  "items": {
    "type": "object", "additionalProperties": false,
    "required": ["ref", "verdict", "one_line", "at"],
    "properties": {
      "ref":      { "type":"string", "pattern": "^(new|(success|constraint|premise|not_this):[0-9]{1,3})$" },
      "verdict":  { "enum": ["met", "shifted", "broken", "new"] },
      "one_line": { "type":"string", "minLength":1, "maxLength":600 },
      "evidence_ref": { "type": ["string","null"], "maxLength": 400 },   // repo:// | kanban:// | URL
      "card_ref": { "type": ["string","null"], "maxLength": 200 },       // 哪张卡产生的判定
      "acked":    { "type": "boolean" },                                 // broken 被人处理过了
      "at":       { "type":"string" }                                    // ISO-8601 UTC
    }
  }
}
```

### 1.3 跨字段规则(`workitem/api.py::validation_errors`)

逐条实现,**每条都要有红绿两例**:

| # | 规则 | 报错文案(子串,测试据此断言) |
|---|---|---|
| 1 | `verdict == "new"` ⟺ `ref == "new"` | `ledger entry verdict 'new' requires ref 'new'` / `ledger ref 'new' requires verdict 'new'` |
| 2 | `ref` 指向的数组索引必须在范围内 | `ledger ref out of range` |
| 3 | `ref` 指 `premise:`/`not_this:` 时 `ask` 必须存在 | `ledger ref out of range`(同 2,索引空数组即越界) |
| 4 | `acked == true` 只允许出现在 `verdict == "broken"` 上 | `only broken ledger entries can be acked` |
| 5 | `not_this` 与 `success_criteria` 不得逐字相同 | `not_this must not restate success_criteria` |

> 规则 5 是**最便宜的敷衍探测**:填反例时最省事的敷衍就是把正例抄一遍取反。
> 它抓不了所有敷衍(ADR 0095 §6 已承认),但抓得住这一种,且零误报。

### 1.4 生成物

`workitem/.gen/workitem-contract.v1.json` 由 `workitem/materialize/compile/gen-contracts.py`
生成。`manifestFields` 取 `schema.required` —— 两个新字段是**可选**,故不进 required、
契约 `contractSha256` **不变**。加完 schema 后仍要跑 `--check` 确认这一点(它是「可选」这件事
的机器证明)。

---

## 2. 服务层(`brain-mcp/native/workitem/workitem_service.py`)

### 2.1 字段准入

```python
CREATE_FIELDS = frozenset((..., "ask"))      # /do 落卡时可带
UPDATE_FIELDS = frozenset((..., "ask"))      # 前提/反例后来想补也允许
```

`ledger` **不进这两个集合** —— 它只能经专用方法写,理由同 `planner_ref`:
`update()` 收的是业务可编辑字段(范围/验收/策略),台账是**运行期报告**,
让它走 patch 等于允许一次 patch 覆盖整段历史。

`compile()` 里:

```python
"ask": draft.get("ask"),      # 可省 → None
"ledger": [],                 # 恒从空开始
```

### 2.2 两个新方法

```python
def append_ledger(self, workitem_ref, entries, expected_revision, card_ref=None):
    """追加台账条目。**只追加,不改既有条目** —— 台账是历史,不是当前状态视图。"""
```

- 终态 WorkItem 拒写(与 `update()` 同纪律)。
- 每条补 `at`(服务端时钟,不信调用方)、`card_ref`(参数优先,条目里给了就用条目的)、
  `acked=False`。
- CAS:`expected_revision`;成功后 `revision + 1`。
- **幂等**:同 `(ref, verdict, one_line, card_ref)` 已存在则跳过该条,不重复追加、
  不白涨 revision(重跑 `/result` 是常态)。全部命中已存在 → 直接返回当前 manifest。

```python
def ack_ledger(self, workitem_ref, indexes, expected_revision):
    """把若干 broken 条目标记为已处理(人在 /next 里做的动作)。"""
```

- 只允许 `verdict == "broken"`;其余索引报错(不静默跳过 —— 静默会让人以为 ack 成功了)。
- 已经 `acked` 的幂等跳过。
- 终态 WorkItem 拒写。

### 2.3 派生读

```python
def open_concerns(self, manifest) -> list   # 未 ack 的 broken,给 /next 第 5 类
def concern_table(self, manifest) -> dict   # 关注点 × 最新判定,给 /result 渲染
```

`concern_table` 把 `success_criteria` / `constraints` / `ask.premises` / `ask.not_this`
展平成带 `ref` 的条目,附上**该 `ref` 的最新一条**判定(按 `at` 取末条)以及所有 `new` 条目。
**派生、不存储** —— 与 `execution()` / `context_state()` 同构。

---

## 3. 工具面(`brain-mcp/intent/control/workitem_api.py` + `gate/persona.py`)

**新增恰好一个 MCP 工具**:`workitem_ledger`。

```python
async def workitem_ledger(workitem_ref: str, expected_revision: int,
                          entries: Optional[List[Dict]] = None,
                          ack: Optional[List[int]] = None,
                          card_ref: Optional[str] = None) -> dict
```

- 一次调用只做一件事:`entries` 与 `ack` **不得同时给**(同时给 → `bad_request`)。
- 归属过滤与 `workitem_get` 同款:别人的活返回同一个 `workitem-not-found`,不做存在性预言。

`persona.py` 三处同步(`profile_ask` brief §3 记过的那个坑,漏一处 `selftest_layering` 就红):

```python
WORKITEM_INTENTS      = frozenset({..., "workitem_ledger"})
HAND_WORKITEM_INTENTS = frozenset({..., "workitem_ledger"})   # 判据见 ADR 0095 §5.2
```

`BOT_WORKITEM_INTENTS`(公网 panel)**不加** —— 台账是手侧干活时的回写,公网没有产生它的场景;
公网要看,`workitem_get` 已经把它带出来了。

**不新增读端点。** `/next` 第 5 类由命令 spec 指挥模型用已在手面的 `workitem_list` 过滤
(`ledger[] where verdict=="broken" and not acked`)。代价记在 ADR 0095 §6。

---

## 4. 命令 spec

新增两份 `team/core/commands/{ask,result}.md`,并在 `capability/core/catalog.yaml` 各登记一条
`kind: command`(`hand: '*'`, `project: '*'`, `tier: 0`, 带 `argument-hint`)。
**不改 adapter** —— 物化由 capability-matrix 统一给出(`commands/README.md`)。

### 4.1 `/ask` 的流程骨架(写进 spec)

```
① 定位主线   查 areas/goals/TODO 推进次序/recall_board → 冲突带出处;没冲突就不说
② 列前提     枚举被当成理所当然的前提(不是"你有什么未知")
③ 排分歧点   1-3 个,按【返工代价 × 依赖顺序】排;每个带 type(查/原型/追问/干活)
④ 逐个过     一次一个问题 · 自带推荐答案 · 能查的先查了再说 · 等回答再问下一个
⑤ 天花板     完美做成也解决不了什么
⑥ 两份输出   给人的一屏  +  给 agent 的 prompt(主产物)
```

给 agent 的 prompt 固定骨架:`主线定位 / 原话(定界) / 关注点 / 已定 vs 待定 / 黑盒边界 / 指针`。
硬判准写进 spec:**只有会改变这次某个决策的内容才进 prompt。**

收尾恒为一行:`要继续吗?/do <改写后的一句话>`,并把 `ask{verbatim,premises,not_this}`
原样交给 `/do`。

### 4.2 `/result` 的流程骨架

```
① 定位     参数是 card ref → 找它所属 WorkItem;是 workitem ref → 直接用
② 取轴     workitem_get → success_criteria/constraints/ask.premises/ask.not_this = 那张表
③ 取证     work_context / kanban_card / kanban_subgraph 读这张卡真正发生了什么
④ 判定     逐条给四态之一 + 一句人话 + 证据指针;想不出与本条的关系就不写(不硬凑)
⑤ 新增     干活里冒出来、当初没想到的 → verdict=new
⑥ 回写     workitem_ledger(entries=…, card_ref=…)
⑦ 上浮     有 broken → 明说"这需要你改主意",并指向 /next
```

**词汇约束**(spec 里写成硬规则):每条的**主语必须是人当初写下的原词**,
agent 只能在后面补"因为/代价是"。实现层面的名词(类名、文件名、库名)只允许出现在
`evidence_ref` 里,不许出现在 `one_line` 的主语位置。

### 4.3 改两份既有 spec

- **`next.md`**:注意力来源加**第 5 类** ——「你当初的一条判断被推翻了」。
  它排在 HITL 之后、健康异常之前(它不阻塞执行,但它会让后面的活白做)。
  处理动作是 `workitem_ledger(ack=[…])` 或改 WorkItem(`workitem_update`)。
- **`do.md`**:第 4 步 WorkItem 草案里加 `ask` 三件;第 9 步落卡时随 `workitem_create` 带上。
  同时明说:**没跑 `/ask` 也能落**,那时 `ask` 缺省,不阻塞(与 goal 缺失同一条纪律)。

---

## 5. 测试

### 5.1 契约层 `python3 workitem/workitem-ops/validate_workitems.py --selftest`

在现有 fixture 上加:

| 例 | 期望 |
|---|---|
| 绿:不带 `ask`/`ledger` 的存量 fixture | 仍 0 错(**向后兼容的机器证明**) |
| 绿:带完整 `ask` + 三条合法 ledger | 0 错 |
| 红:`verdict=new` 但 `ref=success:0` | 命中 `requires ref 'new'` |
| 红:`ref=new` 但 `verdict=met` | 命中 `requires verdict 'new'` |
| 红:`ref=success:9`(只有 1 条 success) | 命中 `out of range` |
| 红:`ref=premise:0` 但没有 `ask` | 命中 `out of range` |
| 红:`acked=true` 挂在 `met` 上 | 命中 `only broken` |
| 红:`not_this[0]` 与 `success_criteria[0]` 逐字相同 | 命中 `must not restate` |
| 绿:`gen-contracts.py --check` | 契约 sha 不变(证明新字段是可选的) |

### 5.2 服务层 `brain-mcp/tests/selftest_ledger.py`(新)

离线 · 确定性 · 零花费(verification-plane §4)。用临时目录 store + 假 kanban,
**不碰真实数据、不起网络**。覆盖:

1. `compile()` 带 `ask` → 落进 manifest;不带 → `ask is None`、`ledger == []`。
2. `append_ledger` 追加两条 → `revision` 只涨 1、`at` 由服务端填、`acked` 恒 False。
3. `append_ledger` 重放同一批 → 幂等,不重复、`revision` 不变。
4. `append_ledger` 带非法 `ref` → `WorkItemValidationError`,**且磁盘未被修改**。
5. `ack_ledger` 只 ack `broken`;对 `met` 索引 → 报错(不静默)。
6. `ack_ledger` 重放 → 幂等。
7. `open_concerns` 只回未 ack 的 broken。
8. `concern_table` 每条 ref 取**最新**判定;`new` 条目单列。
9. 终态(`canceled`)WorkItem 上 `append_ledger` / `ack_ledger` → `WorkItemConflict`。
10. `expected_revision` 过期 → `WorkItemConflict`,磁盘未变。

### 5.3 分层不变量 `brain-mcp/tests/selftest_layering.py`

现有断言自动覆盖(手面 ⊆ 意图集、命令 spec 引用 ⊆ 对应 persona 面)。
**新命令 spec 里出现的每个工具名都必须在手面里** —— 这是 `/ask` `/result` 写错工具名的唯一守门人。

### 5.4 团队声明 `python3 team/materialize/compile/validate_roster.py`(或等价闸)

`resources.yaml` 新增两条 `kind: command` 必须过形检,且 `team-roster-validate` 那道闸绿。

### 5.5 记录闸 `python3 docs/adr/scripts/validate-adr.py`

ADR 0095 的 `design_refs` 指向的三个设计章节必须存在,且它们的 frontmatter `adrs:` 回指 0095。
四份索引重生成后 in-sync。

---

## 6. 实施顺序(⚠️ 顺序不可颠倒)

| 步 | 做什么 | 为什么在这个位置 |
|---|---|---|
| 1 | schema 两字段 + `api.py` 五条规则 + 红绿例 + 重跑 `gen-contracts --check` | 契约先立,后面全部依赖它 |
| 2 | service:`CREATE/UPDATE_FIELDS`、`compile()`、四个方法 + `selftest_ledger.py` | 纯离线,不碰工具面 |
| 3 | 工具面 `workitem_ledger` + persona 三处同步 + `selftest_layering` | 面变了才轮到它 |
| 4 | `result.md` + `next.md` 第 5 类 + resources 登记 | **v1 的价值在这里就已经全部拿到** |
| 5 | `ask.md` + `do.md` 写 `ask` 字段 + resources 登记 | 见下 |
| 6 | 设计章节三处 in-sync + 四份索引重生成 | 收尾 |

> **为什么 `/result` 先于 `/ask`**:`/result` 的价值不依赖 `/ask`(关注点先从既有
> `success_criteria`/`constraints` 来,粗一点但立刻可用);而 `/ask` 的价值一半要靠 `/result`
> 才收得回来 —— 前提列得准不准,只有被后续逐条汇报回来才知道。

---

## 7. 明确不做(v1)

- ❌ 不随 `work_signal` 自动写台账(`/result` v2 再说)。先证明四态闭集真的让人跟得上。
- ❌ 不建 decision map 文件 / 状态机 / 认领 / handoff(ADR 0081:Hermes 是唯一 Task authority)。
- ❌ 不给 `success_criteria` 换成 object 数组做稳定 id(代价见 ADR 0095 §5.1)。
- ❌ 不为 `/next` 第 5 类新开读端点。
- ❌ 不把 `workitem_ledger` 放进公网 panel 面。
- ❌ 不把 `grilling` 原样 promote 成货架 skill —— 它的价值在 `/ask` 的流程里,不在一张卡上。
- ❌ 不扩 `profile_ask` 白名单(`/ask` §视角维 v1 用本地并行 subagent + 不同约束;
  借身份问具名 profile 留给 v2)。

---

## 7.5 顺手修掉的一个既有 bug(不在原计划里)

实施步 3 做**工具面端到端**验证时撞到:`workitem_create` 把 `autonomy` 默认成 `{}`,
而 schema 要的是 `"mode-a" | "mode-b" | null` —— **任何不传 `autonomy` 的 `workitem_create`
都会 validation 失败**,签名类型也写成了 `Optional[Dict]`。

**为什么一直没红**:`selftest_workitem_api.py` 全程用 `FakeService`,
于是**真 schema 从来没有被工具面跑过一次** —— 工具面与契约之间没有任何断言。
这正是验证面 §1 那条主线说的「不产生任何信号的失效」。

修:签名改 `Optional[str]`、默认传 `None`。回归钉进 `selftest_ledger.py` 的
`_wire_check()`(工具面 → **真** service → 真 schema),顺带覆盖跨用户 not-found 与
`entries`/`ack` 互斥。

## 7.6 追加:WorkItem Context 建活即物化(创始人 2026-08-06 裁定)

原方案把 `ask` 只落 manifest、不碰 `docs/work/`。创始人指出:除 `reports/` 外,
**`spec`/`plan`/`acceptance` 在建 WorkItem 时就已经是已知信息**,不该等溢出。采纳。

这推翻了我原先"不要无条件 scaffold"的反对 —— 那条反对是针对**铺空模板**的
(106 个目录的 `[占位符]` 会让 `context_state()` 报「已物化」而内容是空的 = 把可见缺口换成
不可见的谎)。改成**从 manifest 生成**之后,这个反对不成立。

| 件 | 落点 |
|---|---|
| 生成块契约 `<!-- OC:GEN id -->…<!-- OC:END id -->` | 三份模板;id 闭集 `verbatim/success/not-this/premises/criteria-table` |
| 生成 + 自愈 + 漂移检查 | `create-workitem-context.py`:`--from-json` / `--check` / `--backfill` |
| 调用点 | `do.md` 第 9 步(**手侧跑** —— 大脑 `/workspace:ro` 写不了) |
| CI | `context-validate` 跑 `--check`;够不到 manifest 时降级形检并**明说** |
| 红绿例 | `selftest_workitem_docs.py` 22 项(逐块验正文真的落了 + 漂移即红 + 人写段落不被动) |

**顺带消掉本 brief 与 ADR 0095 §6 承认的三份验收标准重叠**:spec §4/§5 与 acceptance §2
现在都是 `success_criteria` / `ask.not_this` 的派生,不是第二遍手抄。

**踩到的坑(值得记)**:`OC:GEN` 的开注释写成两行后,正则 `[^\n]*` 跨不过换行 →
四个块里两个**静默没被替换,而脚本照样报成功**。修法不只是改正则,还加了 fail-loud 断言
(开标记数 ≠ 配对块数即抛),并把红绿例从"跑通了没"改成"**每一个块的正文真的换成了 manifest 的内容**"。

**存量**:104 件 active WorkItem 不回填(无功能影响:`context_state` 只报未物化、
`harvest_summary` 早返回、`accept` 不拦)。要补时 `--backfill` 一条命令。

## 7.7 追加:过程文件迁出项目 repo(ADR 0096)

§7.6 刚把 Context 单元改成建活即物化、从 manifest 生成 —— 紧接着创始人裁定**它整体不该在
项目 repo 里**。采纳,落 ADR 0096。要点:

| 件 | 落点 |
|---|---|
| `work://<project>/<wi_id>-<slug>` | schema `workRef`;`root_ref` 同时收 `work://` 与存量 `repo://` |
| 位置状态 | `context.{origin_hand_ref, locations[], shared_at, shared_revision}`;`shared_at`/`shared_revision` **schema 强制成对** |
| 推送判据 | `sharing_required()` —— `execution_policy` × `hands.yaml` 算跨机,**不是判断题** |
| 陈旧 | `staleness()` + `--check` 的第 3 道;`pinned_revision < manifest.revision` = 响亮 |
| 索引 | `index.yaml` + `.gitignore` 双派生物,`refresh_derived()` **同时**落盘 |
| 总线 | 复用已退役的 `oc-cockpit-bus`,改名 `oc-work-bus`;14 处引用已扫,ADR 0063/0064 加 banner |

**踩到的三个坑(都属同一族:静默错答案)**:
① `create` 只刷索引不刷 `.gitignore` → 新建的本地单元**没有忽略规则**,一次 `git add -A`
就把不该出本地的上下文推上一个暴露机也能 clone 的仓。改成 `refresh_derived()` 一起落。
② `--manifests` 给了不存在的路径时**悄悄回落**到默认源 → "你以为在查 A、其实在查 B"。
改成给了就只认它,不存在返回 None。
③ 索引 in-sync 检查在够不到 manifest 时会**假红**(索引多数字段派生自 manifest)。
改成**逐单元**判断:有单元够不到 manifest 就降级为**成员比对**(不漏、无幽灵),这一条不依赖 manifest。

## 8. 进度

- [x] 步 1 契约
- [x] 步 2 服务层
- [x] 步 3 工具面
- [x] 步 4 `/result` + `/next`
- [x] 步 5 `/ask` + `/do`
- [x] 步 6 设计章节与索引 in-sync
- [x] 追加:Context 建活即物化 + 生成块 + `--check`(§7.6)
- [x] 追加:过程文件迁出项目 repo + `work://` + 总线 + 派生索引(§7.7 / ADR 0096)
