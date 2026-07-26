# B1 · goal 声明层 + 写通道 —— 详细规格 + 实施计划

> **这份文档给谁**:一个**逐步照做、不做设计判断**的实现者。按 §7 的顺序做,
> **只实现本文写死的东西**;遇到本文没规定的设计选择,**停下来回问,不要自己发明**。
>
> **权威源**:[ADR 0073](../adr/0073-goal-layer-fifth-channel-attention-budget-truth-source.md) ·
> [`design/goal-attention-layer.md`](../design/goal-attention-layer.md) ·
> [`design/project-declaration-layer.md` §8 三表对称](../design/project-declaration-layer.md)
>
> **实现落点**:`one-creator` repo(全部)。本 brief **不碰 oc-cockpit**(那是 B6)。
>
> **前置**:无。这是整条链的第一步,可立刻开工。

---

## 0. 三条不可破的法则

1. **`budget` 与 `status` 任何工具不可写。** 只有创始人手改 `goal/core/goals.yaml`。
   `goal_upsert` 必须在参数层面就**不接受**这两个字段 —— 不是"接受了再忽略",是**签名里没有**。
   理由:Goodhart,指标不能被被测者修改(ADR 0073 裁决 D)。
2. **不重写 applier。** `goal_upsert` 薄 wrapper → `dumper/intents.py::validate()` →
   `dumper/apply.py::_apply_goal()`。MCP 层**一行落盘逻辑都不许写**(见 `declare_api.py` 的现成形状)。
3. **两份闭集必须同步。** 加 `goal` 这个 `target` 时,`dumper/intents.py::TARGETS` 与
   `oc-cockpit/panel/src/intents.ts` 的 target 闭集**必须一起改**。本 brief 只负责私域那份,
   公网那份在 §6 单列并标为**跨仓待办**。

---

## 1. 新增文件清单

```
goal/
├── core/
│   ├── goals.yaml                  ← 声明源(单文件)
│   └── goals.schema.json           ← 形校验
└── goal-ops/
    └── validate_goals.py           ← 薄校验(schema + slug 唯一 + 枚举)
```

**全部就这两层。** 不建 `goal/.gen/`(派生视图并进
`project/.gen/projects.v1.json` 的 `goals` 键,见 §4),
也 **不建 `goal/materialize/`** —— 那个名字承诺的是「编译声明、投影到各手」,
而 **goal 什么都不物化**。建一个永远不会装编译器的 `materialize/`
= 让目录名承诺一个不存在的东西(声明↔现实漂移,而且它不报错、只长期误导读代码的人)。

> **对称是结果,不是目标。** 三表共用同一条纪律,不等于三表必须有同样多的目录。
> `materialize/` 按「有东西要编译」而有;`<x>-ops/` 按「有治理工具」而有。
> 详见 [`design/project-declaration-layer.md` §8.4](../design/project-declaration-layer.md)。

---

## 2. 字段级 spec

### 2.1 `goal/core/goals.yaml`

```yaml
# goal/core/goals.yaml — 注意力配额的真相源(慢变、人写、创始人独占 budget/status 写权)。
# ADR 0073。budget/status 任何工具不可改 —— 指标不能被被测者修改(Goodhart)。
version: 1
goals:
  - slug: venture
    title: 创业
    why: "OC 要活下去必须有真实外部用户;这是唯一能验证『超级个体操作系统』这个命题的轴。"
    budget: 50
    horizon: 2026-Q4
    success:
      - "OC 有 3 个外部真实用户"
    status: active

  - slug: growth
    title: 成长
    why: "个人能力的复利;被 AI 稀释的是专精,没被稀释的是上下文管理能力本身。"
    budget: 30
    horizon: 2026-Q4
    success:
      - "能在不看文档的情况下解释 OC 的每一层为什么这么设计"
    status: active

  - slug: learning
    title: 新信息学习
    why: "输入决定判断质量;停止摄入新信息 = 用去年的地图走今年的路。"
    budget: 20
    horizon: 2026-Q4
    success:
      - "每周至少 1 条进 notebook 且被后续决策引用"
    status: active
```

> 上面三条的 `why` / `success` 是**占位示例**,创始人必须自己改写。
> 但 `slug` / `budget` / `horizon` / `status` 的取值形态就是最终形态。

### 2.2 逐字段契约

| 字段 | 必填 | 类型 | 值域 / 格式 | 默认 | 谁可写 |
|---|---|---|---|---|---|
| `slug` | ✓ | string | `^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$` | — | 创始人手改 |
| `title` | ✓ | string | 长度 1-30 | — | 创始人 · `goal_upsert` |
| `why` | ✓ | string | 长度 10-500 | — | 创始人 · `goal_upsert` |
| `budget` | ✓ | integer | 0 ≤ n ≤ 100 | — | ⛔ **只有创始人手改** |
| `horizon` | ✓ | string | `^\d{4}-Q[1-4]$` 或 `^\d{4}-\d{2}-\d{2}$` | — | 创始人 · `goal_upsert` |
| `success` | ✓ | array\<string\> | ≥1 项,每项长度 5-200 | — | 创始人 · `goal_upsert` |
| `status` | ✓ | string | `active` \| `paused` \| `archived` | — | ⛔ **只有创始人手改** |

顶层:`version`(必填,当前恒 `1`)· `goals`(必填,array,≥1 项)。

### 2.3 `goal/core/goals.schema.json`

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://one-creator/goal/goals.schema.json",
  "title": "One-Creator goal declarations",
  "description": "注意力配额的真相源(ADR 0073)。budget/status 任何工具不可写。",
  "type": "object",
  "additionalProperties": false,
  "required": ["version", "goals"],
  "properties": {
    "version": { "type": "integer", "const": 1 },
    "goals": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["slug", "title", "why", "budget", "horizon", "success", "status"],
        "properties": {
          "slug":    { "type": "string", "pattern": "^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$" },
          "title":   { "type": "string", "minLength": 1, "maxLength": 30 },
          "why":     { "type": "string", "minLength": 10, "maxLength": 500 },
          "budget":  { "type": "integer", "minimum": 0, "maximum": 100 },
          "horizon": { "type": "string", "pattern": "^(\\d{4}-Q[1-4]|\\d{4}-\\d{2}-\\d{2})$" },
          "success": {
            "type": "array", "minItems": 1,
            "items": { "type": "string", "minLength": 5, "maxLength": 200 }
          },
          "status":  { "type": "string", "enum": ["active", "paused", "archived"] }
        }
      }
    }
  }
}
```

### 2.4 `project/core/<slug>.yaml` 新增字段

| 字段 | 必填 | 类型 | 值域 | 默认 |
|---|---|---|---|---|
| `goals` | ✓(对 active 项目) | array\<string\> | 每项 ∈ goals.yaml 的 slug 闭集 | — |

`project/core/project.schema.json` 加:

```json
"goals": {
  "type": "array",
  "minItems": 1,
  "items": { "type": "string", "pattern": "^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$" },
  "description": "该项目服务哪些目标(多对多)。闭集来自 goal/core/goals.yaml。ADR 0073。"
}
```

> ⚠️ **不加进 `required`** —— schema 只做形校验,"至少挂 1 个 active goal"是跨文件不变式,
> 归 `validate_projects.py`(否则 schema 校验时拿不到 goals.yaml 的闭集,会误报)。

### 2.4.1 ⚠️ 实施期发现的规格缺口:`_apply_project` 也必须收 `goals`

> **本节是 2026-07-27 实施 B1 时由 `declare_api.selftest()` 抓出来的,原规格漏了。**

不变式 9 一旦生效,`_apply_project`(公网意图 / `project_upsert` 工具)建出来的项目
**没有 `goals`,会当场违反 E9** —— 也就是 ADR-0071 的「公网能建项目」在 ADR-0073 之后
会把下一次 `validate_projects.py` 弄红,而红的时候人已经不知道那个项目是谁建的、该挂哪。

**正确结论不是放宽 E9,而是新建项目必须说明它服务哪个目标** —— 这正是"不许无主项目存在"
的直接推论。**在入口挡,比在 CI 里挡便宜。**

故本 brief 追加要求:

| 位置 | 改动 |
|---|---|
| `dumper/intents.py::validate()` | project 分支接受 `goals`(数组,每项过 `SLUG_RE`,≤10),构造式白名单 pick 它 |
| `dumper/apply.py::_apply_project()` | 新增 `_valid_goals()`(active 闭集,照 `_valid_categories()` 的形状)。**新建缺 `goals` → `Rejected`;`goals` 不在 active 闭集 → `Rejected`;已有项目不给则保留原值**(与 `exposure` 同待遇:不主动清空) |
| `declare_api.project_upsert()` | 签名加 `goals=None`,透到 applier |
| `goal/` 层不存在时 | `_valid_goals()` 返回 `None` → 整段跳过,不阻断(裸 checkout 仍可建项目) |

### 2.5 四条种子项目的迁移

| 项目 | `goals` 取值 | 理由 |
|---|---|---|
| `one-creator` | `[venture, learning]` | OS 本体 = 创业基础设施;同时是学习场(**多对多的活例**) |
| `idea-factory` | `[venture]` | 机会发现服务于创业 |
| `monge-ai` | `[venture]` | 独立 venture |
| `notebook-manager` | `[learning]` | 知识摄入与整理 |

> 这是**建议值**。创始人若不同意,改的是 yaml 不是代码 —— 但**必须有值**,否则不变式 1 会拦。

---

## 3. 校验:4 条不变式接进 `validate_projects.py`

**不新建校验器。** 加进
[`project/materialize/model/validate_projects.py`](../../project/materialize/model/validate_projects.py)
现有的 8 条之后,编号 9-12。

### 3.1 逐条伪代码 + 错误文案

```python
# ── 载入 goal 闭集(新增,放在现有 labels 载入旁边)────────────────────────
GOALS_YAML = os.path.join(REPO, "goal", "core", "goals.yaml")

def _load_goals():
    """返回 (all_slugs:set, active_slugs:set, archived_slugs:set, budget_sum:int)。
    文件不存在 → 返回四个空/0,并让 9-12 全部跳过(允许 goal 层尚未落地时 CI 仍绿)。"""
    if not os.path.isfile(GOALS_YAML):
        return set(), set(), set(), 0
    doc = yaml.safe_load(open(GOALS_YAML, encoding="utf-8"))
    gs = doc.get("goals", []) or []
    alls = {g["slug"] for g in gs}
    act  = {g["slug"] for g in gs if g.get("status") == "active"}
    arch = {g["slug"] for g in gs if g.get("status") == "archived"}
    bsum = sum(g.get("budget", 0) for g in gs if g.get("status") == "active")
    return alls, act, arch, bsum
```

| # | 不变式 | 级别 | 伪代码 | 错误文案 |
|---|---|---|---|---|
| **9** | 每个项目至少挂 1 个 **active** goal | ❌ 阻断 | `if not (set(p.get("goals") or []) & active): fail(...)` | `E9 <slug>: 未挂任何 active 目标 —— 无主项目 = 注意力黑洞。在 project/core/<slug>.yaml 加 goals: [<active-slug>]` |
| **10** | `goals[]` 引用在闭集内 | ❌ 阻断 | `for g in p.get("goals") or []: if g not in allslugs: fail(...)` | `E10 <slug>: goals 引用了不存在的目标 '<g>' —— 闭集见 goal/core/goals.yaml` |
| **11** | active `budget` 之和 ∈ [95,105] | ⚠️ 警告 | `if not (95 <= bsum <= 105): warn(...)` | `W11: active 目标的 budget 之和 = <n>(应 ≈100)—— 注意力配额没配平` |
| **12** | `archived` 目标下不许有 running 项目 | ❌ 阻断 | `if set(p.get("goals") or []) & archived and p 非 archived: fail(...)` | `E12 <slug>: 挂在已归档目标 '<g>' 上 —— 归档了还在跑 = 声明与现实脱节` |

> **不变式 12 的"running 项目"判据**:声明层拿不到运行态,故 v1 简化为
> "项目声明存在且未被标记归档" —— 即只要项目还在 `project/core/` 里,就算 running。
> 项目本身的归档语义(project 侧没有 `status` 字段)留待 B2 的 D1 处理,**本 brief 不引入**。

### 3.2 `goal/goal-ops/validate_goals.py`(薄)

只做三件事,**不做跨文件校验**(那归 validate_projects):

```
① jsonschema 过 goals.schema.json
② slug 全局唯一
③ 至少 1 条 status: active
退出码:0 = 全绿;1 = 有 ❌
```

CLI:`python3 goal/goal-ops/validate_goals.py [goals.yaml]`

---

## 4. 派生视图

改
[`project/materialize/compile/views/gen-projects-view.py`](../../project/materialize/compile/views/gen-projects-view.py),
在输出里**新增一个顶层键**(不改动 `projects` 数组的既有结构,只给每项加 `goals`):

```json
{
  "schema_version": 1,
  "source": "project/core/<slug>.yaml",
  "projects": [
    { "slug": "one-creator", "...": "...", "goals": ["venture", "learning"] }
  ],
  "goals": [
    { "slug": "venture", "title": "创业", "budget": 50, "horizon": "2026-Q4",
      "status": "active", "why": "...", "success": ["..."] }
  ]
}
```

**纪律**:
- goals 的 loader 放进
  [`project_resolver.py`](../../project/materialize/model/project_resolver.py) 作**唯一读点**
  (`load_goals()` / `goal_sets()`)—— 两个下游(`validate_projects` 第 9-12 条 ·
  `gen-projects-view` 的 goals 键)共用一份,比各解析一遍少一处漂移
- ✅ **零依赖顾虑已澄清**(实施期核实):`gen-projects-view.py` 经 `project_resolver`
  **本来就在用 pyyaml**,所谓"零依赖纪律"在
  [`projects_registry.py`](../../brain-mcp/registry/projects_registry.py)(读 `.gen` 的 JSON),
  不在本脚本。故直接用 yaml,无需停下来回问
- `goal/` 不存在 → **不出 `goals` 键**(不是 `[]`):缺席 = 该层尚未落地,空数组 = 声明了零个目标
- `goals` 数组按 `budget` 降序、同 budget 按 slug 升序(稳定排序,防 diff 抖动)
- `why` 与 `success` 在 loader 里做 `strip()` —— 与 `project_view` 对 `description` 的处理同规矩
  (yaml 的 `>` 折叠标量会留尾换行,不 strip 会把它带进派生视图与快照)

---

## 5. 写通道(私域)

### 5.1 `dumper/apply.py::_apply_goal(it)`

照 `_apply_project` 的形状。要点:

| 要点 | 规则 |
|---|---|
| 定位条目 | 按 `it["slug"]` 在 `goals` 数组里找;找不到 = 新建条目追加到末尾 |
| **可写字段** | 仅 `title` / `why` / `horizon` / `success`。`it` 里出现 `budget` 或 `status` → **抛 `Rejected`** |
| 新建时的 budget/status | 新建条目必须给默认:`budget: 0` · `status: paused` —— **新目标默认零配额且暂停**,创始人手动激活 |
| 文本手术 | 保留注释与原格式(照 `_apply_project` 的既有做法,不整文件重写) |
| 校验 | 写完跑 `validate_goals.py` + `validate_projects.py`;**任一红则整文件回滚**并抛 `Rejected` |
| 派生视图 | 校验绿之后跑 `gen-projects-view.py` |

> **新建默认 `budget: 0, status: paused` 是刻意的**:它让"公网建一个目标"这件事
> 不能影响任何配额计算,创始人不点头它就是个空壳。这是 Goodhart 防御的延伸。

### 5.2 `dumper/intents.py` 加 `goal`

```python
TARGETS = {"memory", "team", "project", "goal"}   # ← 加 goal;与公网 contract 同步
```

`validate()` 的构造式白名单对 `target == "goal"` 只 pick:
`{id, target, op, slug, content}` + 可选 `{title, horizon, success}`。
**显式不 pick `budget` / `status`** —— 构造式白名单的意义就是"没被 pick 的字段不存在"。

`content` 语义:对 goal 而言 = `why`(与 project 的 `content` = `description` 对称)。

### 5.3 `brain-mcp/intent/control/declare_api.py` 加 `goal_upsert`

```python
def goal_upsert(slug, why, title=None, horizon=None, success=None, intent_id=None):
    """建/改一个目标声明 → goal/core/goals.yaml(ADR 0073 注意力配额的真相源)。

    幂等 upsert。**budget 与 status 不可由本工具设** —— 它们是被测者不能修改的指标控制器
    (Goodhart,ADR 0073 裁决 D);新建条目默认 budget=0 / status=paused,只能创始人在私域手改。
    """
    A, I = _appliers()
    it = I.validate({
        "id": intent_id or "mcp-goal", "target": "goal", "op": "upsert",
        "slug": slug, "title": title, "horizon": horizon, "success": success,
        "content": why,
    })
    return A._apply_goal(it)
```

MCP 工具注册同 `project_upsert_tool` 的形状。

### 5.4 `brain-mcp/gate/persona.py`

```python
DECLARE = frozenset({"project_upsert", "team_upsert", "goal_upsert"})   # ← 加一个
```

⚠️ 加完必须同步核对 `server.py` 的条件注册与 `tests/selftest_layering.py` 的
「orchestrator 注册集 == COCKPIT_SURFACE」相等断言(persona.py 注释里记着 `SQUAD` 曾因此漂移)。

---

## 6. 跨仓待办(本 brief **不做**,但必须记账)

| 项 | 落点 | 归哪个 brief |
|---|---|---|
| `intents.ts` 的 target 闭集加 `goal` | `oc-cockpit/panel/src/intents.ts` | **B6** |
| `snapshot.ts` 加 `GoalRecord` | `oc-cockpit/contract/snapshot.ts` | **B6** |
| `dumper/adapters/projects.py` 输出 `goals` | `one-creator/dumper/` | **B6**(与契约同步改) |

> ⚠️ **在 B6 落地之前,公网发 `target: goal` 的意图会被 `intents.ts` 早失败拦掉(400)。**
> 这是**期望行为**,不是 bug —— 私域先就绪、公网后跟上,方向是对的
> (反过来才会造成静默失败,见 design §8.3)。

---

## 7. 实施顺序

| 步 | 做什么 | 验收 |
|---|---|---|
| 1 | `goal/core/goals.yaml` + `goals.schema.json` | §8 A 组 |
| 2 | `goal/goal-ops/validate_goals.py` | §8 A 组 |
| 3 | `project.schema.json` 加 `goals` + 4 条种子项目填值 | §8 B 组 |
| 4 | `validate_projects.py` 加 9-12 条 | §8 B 组(**反例必须全被拦**) |
| 5 | `gen-projects-view.py` 输出 goals | §8 C 组 |
| 6 | `dumper/apply.py::_apply_goal` + `_apply_project` 收 goals + `intents.py` 加 target | §8 D 组 |
| 7 | `declare_api.py::goal_upsert` + `persona.py::DECLARE` | §8 E 组 |
| 8 | **反例固化进仓库自带 selftest** | §8 F 组 |

### 7.1 ⚠️ 反例必须固化,不能只在临时脚本里跑过

验收用的一次性脚本跑完就删,**下次改动没人守**。所有关键反例必须进仓库既有的三个 selftest:

| selftest | 加什么 |
|---|---|
| `dumper/intents.py::selftest()` | goal target 获准 · `budget`/`status` 构造不出来 · 缺 slug/content 拒 · success 非数组拒 · slug 路径穿越拒 |
| `dumper/apply.py::selftest_appliers()` | goal 新建落地且为空壳 · `budget`/`status` 任何工具不可写 · 校验红则**字节级**回滚 · 新建项目缺 goals 拒 · goals 不在 active 闭集拒 |
| `brain-mcp/intent/control/declare_api.py::selftest()` | **`goal_upsert` 签名里没有 budget/status**(签名检查最便宜也最硬 —— 哪天被加进签名,Goodhart 防线当场破) |

---

## 8. 验收(每组的命令可直接复制粘贴)

> 全部在 `one-creator` 仓根目录下跑。

### A 组 · goal 声明层自身

```bash
python3 goal/goal-ops/validate_goals.py
# 期望:退出码 0,输出 "✅ goals: 3 条(active 3),budget 合计 100"
```

**反例**(每条造一次、确认被拦,然后改回):

| 反例 | 怎么造 | 期望 |
|---|---|---|
| slug 非法 | 把 `venture` 改成 `Venture` | ❌ schema pattern 不过 |
| budget 越界 | `budget: 150` | ❌ maximum |
| status 非法 | `status: done` | ❌ enum |
| success 空 | `success: []` | ❌ minItems |
| slug 重复 | 复制一条 venture | ❌ `slug 重复: venture` |
| 全部 paused | 三条都改 paused | ❌ `至少需要 1 条 active 目标` |
| 多余字段 | 加 `owner: me` | ❌ additionalProperties |

### B 组 · 跨文件不变式

```bash
python3 project/materialize/model/validate_projects.py
# 期望:退出码 0;⚠️ 部分保留既有的 W6/W7/W8,不应新增 W11
```

**反例**(每条造一次、确认被拦):

| # | 反例 | 怎么造 | 期望错误 |
|---|---|---|---|
| 9 | 无主项目 | 删掉 `monge-ai.yaml` 的 `goals` 整行 | `E9 monge-ai: 未挂任何 active 目标` |
| 9 | 只挂 paused | goals.yaml 把 `venture` 改 `paused`,monge-ai 只挂它 | `E9 monge-ai: 未挂任何 active 目标` |
| 10 | 引用不存在 | `goals: [nonexistent]` | `E10 ...: goals 引用了不存在的目标 'nonexistent'` |
| 11 | 配额不平 | 把 venture 的 budget 改 20 | `W11: ... budget 之和 = 70` |
| 12 | 挂归档目标 | goals.yaml 把 `learning` 改 `archived` | `E12 notebook-manager: 挂在已归档目标 'learning' 上` |

**跳过路径也要验**:

```bash
mv goal/core/goals.yaml /tmp/ && python3 project/materialize/model/validate_projects.py; mv /tmp/goals.yaml goal/core/
# 期望:退出码 0,9-12 条全部跳过(不因 goal 层缺失而红)
```

### C 组 · 派生视图

```bash
python3 project/materialize/compile/views/gen-projects-view.py
python3 -c "
import json; d=json.load(open('project/.gen/projects.v1.json'))
assert 'goals' in d, 'goals 顶层键缺失'
assert [g['slug'] for g in d['goals']] == sorted(d['goals'], key=lambda g:(-g['budget'],g['slug'])) and True
assert all('goals' in p for p in d['projects']), '项目条目缺 goals'
print('OK:', len(d['goals']), '个目标,', len(d['projects']), '个项目')
"
# 期望:OK: 3 个目标, 4 个项目
```

**幂等验证**(防 diff 抖动):

```bash
python3 project/materialize/compile/views/gen-projects-view.py && git diff --exit-code project/.gen/
# 期望:退出码 0(第二次生成无 diff)
```

### D 组 · applier

```bash
python3 -c "
import sys; sys.path.insert(0,'dumper')
import _bootstrap, apply as A, intents as I
# ① 改已有目标的 why
it = I.validate({'id':'t1','target':'goal','op':'upsert','slug':'venture','content':'新的理由,至少十个字'})
print(A._apply_goal(it))
"
# 期望:{'ok': True, ...};goals.yaml 里 venture 的 why 变了,budget/status/注释全部原样
```

**反例**:

| 反例 | 怎么造 | 期望 |
|---|---|---|
| 试图改 budget | intent 里加 `'budget': 99` | `validate()` 构造式白名单**直接丢弃该字段**;若显式检测则抛 `Rejected` |
| 试图改 status | intent 里加 `'status': 'active'` | 同上 |
| slug 路径穿越 | `'slug': '../../etc/passwd'` | `Rejected`(SLUG_RE) |
| 新建目标 | `'slug': 'brand-new'` | 成功,且新条目 `budget: 0` / `status: paused` |
| 校验红回滚 | 手动把 goals.yaml 改坏再 apply | 抛 `Rejected`,**文件内容与操作前逐字节相同** |

回滚验证:

```bash
cp goal/core/goals.yaml /tmp/before.yaml
# ... 造一次会失败的 apply ...
diff /tmp/before.yaml goal/core/goals.yaml && echo "回滚干净"
```

### E 组 · MCP 工具面

```bash
python3 -c "
import sys; sys.path.insert(0,'brain-mcp/gate')
import persona as P
assert 'goal_upsert' in P.DECLARE
assert 'goal_upsert' in P.COCKPIT_SURFACE
assert 'goal_upsert' not in P.HAND_SURFACE, '手面不该看见声明层写工具'
print('OK')
"
python3 brain-mcp/tests/selftest_layering.py
# 期望:两条都绿。selftest_layering 的相等断言必须过 —— 它是 persona 漂移的唯一守门人
```

---

## 9. 明确不做

- ❌ 不建 `goal/.gen/` 与 `goal/materialize/`(goal 什么都不物化 —— 只有 `core/` + `goal-ops/`)
- ❌ 不给 goal 加 `exposure` —— 出境只看 project
- ❌ 不实现"加权归属 share" —— 多对多按均分,除非拿到失真证据
- ❌ 不改 `project/core/labels.yaml` 的 `category` 闭集
- ❌ 不碰 `oc-cockpit` 任何文件(§6 记账,归 B6)
- ❌ 不给 `goal_upsert` 加 `budget` / `status` 参数(**签名里就不许有**)
- ❌ 不实现 project 侧的 `status` 字段(不变式 12 的 v1 简化,见 §3.1 注)
