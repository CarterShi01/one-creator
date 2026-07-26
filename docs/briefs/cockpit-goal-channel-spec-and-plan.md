# B6 · 座舱第五频道「目标」—— 详细规格 + 实施计划

> **这份文档给谁**:一个**逐步照做、不做设计判断**的实现者。按 §8 顺序做,
> **只实现本文写死的东西**;遇到本文没规定的设计选择,**停下来回问,不要自己发明**。
>
> **权威源**:[ADR 0073](../adr/0073-goal-layer-fifth-channel-attention-budget-truth-source.md) ·
> [`design/goal-attention-layer.md`](../design/goal-attention-layer.md) ·
> ADR 0065(四频道 IA,本 brief 是它的增量修订)
>
> **实现落点**:`one-creator/dumper/`(出境侧)+ `oc-cockpit`(契约与前端)。
>
> **前置**:B1(goals.yaml 与派生视图)+ B5(错配度要真数字)。
> B5 未完成时**照样可以做**,只是 `actual_share` / `mismatch` 全是 `null` —— 那是正确显示。

---

## 0. 四条不可破的法则

1. **前端只投影,不持真相。** 目标频道读 `CockpitSnapshot.goals`,不写任何真相源。
   `budget` / `status` 在前端是**只读展示**,连编辑控件都不许有(ADR 0073 裁决 D)。
2. **注意力压缩不破。** 频道徽标只回答"有几条需要你" ——
   `budget` / `actual_share` 是**库存**,绝不进导航徽标;只有 `attention` 进。
3. **拿不到就是 `null`,显示 `—`。** 与 B5 同一条纪律。`mismatch: 0` 的意思是"配得刚好",
   `mismatch: null` 的意思是"算不出来"。
4. **契约改动的权威在本文。** [`contract/cockpit.ts`](../../../oc-cockpit/contract/cockpit.ts)
   头部写着"不许在本仓擅改字段 —— 要改先回私域对齐"。本 brief 就是那次对齐。

---

## 1. 私域 · 出境侧

### 1.1 `dumper/adapters/projects.py` 输出 goals

从 `project/.gen/projects.v1.json` 读 `goals` 键(B1 已生产),原样带出:

```python
{
  "projects": [...],                  # 既有
  "goals": [                          # ★新增
    {"slug":"venture","title":"创业","budget":50,"horizon":"2026-Q4",
     "status":"active","why":"...","success":["..."]}
  ]
}
```

### 1.2 `dumper/whitelist.py` 放行

新增 `GOAL_KEYS` 构造式白名单:

| 字段 | 出境? | 理由 |
|---|---|---|
| `slug` · `title` · `budget` · `horizon` · `status` | ✅ | 面板要显示 |
| `why` | ⚠️ **不出境** | 创始人手写的动机,常含战略判断/私人理由 —— 与 `project.description` 仅 public 出境同一条纪律的**更严版本** |
| `success` | ⚠️ **不出境** | 同上,且成功判据常含具体数字目标 |

> **`why` / `success` 不出境是刻意的。** ADR 0066「默认不出去,出去要显式」+
> 放宽容易收回不能。面板不显示它们不影响核心用途(看配额与错配);
> 而 `project-learner` 在**私域**跑,它读的是原文件,不受影响。
>
> 后果:目标卡上没有"为什么"。创始人若要在面板上看到,改 `whitelist.py` 一行 —— **这是他的风险取舍**。

### 1.3 `dumper/snapshot.py` 加源

`sources` 加 `goals: {ok, fetched_at, error}`;顶层加 `goals: GoalRecord[]`。

**降级**:`.gen` 里没有 `goals` 键(B1 未落地)→ `sources.goals.ok = false`,
顶层 `goals` 键**不出现**(不是 `[]`)。

### 1.4 `dumper/intents.py` —— 已在 B1 完成

`TARGETS` 加 `goal`。**本 brief 只需确认它已生效**,不重复做。

---

## 2. 公网 · 契约

### 2.1 `contract/snapshot.ts`

```ts
export interface BrainSnapshot {
  // ... 既有
  goals?: GoalRecord[];               // 缺省 = 私域未升级(不是"没有目标")
}

export interface GoalRecord {
  slug: string;
  title: string;
  budget: number;                     // 0-100
  horizon: string;                    // YYYY-Qn | YYYY-MM-DD
  status: "active" | "paused" | "archived";
  // ★ why / success 不出境(dumper/whitelist.py 的 GOAL_KEYS)—— 契约里也不许有
}
```

`ProjectRecord` 加:

```ts
goals?: string[];                     // 该项目服务哪些目标(多对多)
```

### 2.2 `contract/cockpit.ts`

```ts
export interface CockpitSnapshot {
  // ... 既有
  goals: GoalCard[];                  // 私域未升级时 = []
}

export interface GoalCard {
  slug: string;
  title: string;
  /** 注意力配额 %。**只读展示** —— 任何工具不可写(Goodhart,ADR 0073 裁决 D)。 */
  budget: number;
  /**
   * 实际份额 %。**null = 算不出来**(cost 未按项目聚合 / 看板不可达),不是 0。
   * 与 B5 同一条纪律:把"不知道"编码成 0 会误导决策。
   */
  actual_share: number | null;
  /** |actual_share − budget|。actual_share 为 null 时同为 null。 */
  mismatch: number | null;
  /** mismatch 的分档:null(不可知)| ok | warn | high。阈值来自私域 thresholds.yaml。 */
  level: null | "ok" | "warn" | "high";
  horizon: string;
  horizon_expired: boolean;
  status: "active" | "paused" | "archived";
  /** 挂在该目标下的项目 slug(投影时反查 ProjectRecord.goals)。 */
  projects: string[];
  /** 有才需你 → 驱动频道徽标;无则默认不显示。同 ProjectCard.attention。 */
  attention?: { severity: Severity; note: string };
}
```

`ProjectCard` 加:

```ts
goals?: string[];                     // 该项目服务哪些目标
```

### 2.3 `FocusFrame` 改派生(ADR 0073 裁决 C)

**契约字段不变**(`mainline` / `weekly` / `notdoing` 三个 string 字段照旧),
改的是**谁来填**。

| 字段 | 派生规则 |
|---|---|
| `mainline` | `budget` 最高的 `active` 目标的 `title`;并列取 `horizon` 最近的;无 active → `""` |
| `weekly` | 该目标下**本周有动静**的项目 title,按权重降序取 ≤3。无数据 → `[]` |
| `notdoing` | `status: paused` 的目标 title |

**迁移纪律**:先并排显示一周(派生值 + 现有人工值),确认派生结果可读之后再切。
切换开关用环境变量 `OC_FOCUS_DERIVED=1`,**默认关**,验证后翻默认值并删开关。

---

## 3. 公网 · 投影

### 3.1 `panel/src/project.ts::buildGoals()`(新)

```ts
export function buildGoals(snap: BrainSnapshot, messages: MessageItem[]): GoalCard[] {
  const recs = snap.goals ?? [];
  const share = computeShares(snap);              // 见 §3.2,拿不到返回 null 的 Map
  return recs.map((g) => {
    const actual = share.get(g.slug) ?? null;
    const mismatch = actual == null ? null : Math.abs(actual - g.budget);
    return {
      slug: g.slug, title: g.title, budget: g.budget,
      actual_share: actual,
      mismatch,
      level: mismatch == null ? null : mismatch > 30 ? "high" : mismatch > 15 ? "warn" : "ok",
      horizon: g.horizon,
      horizon_expired: isExpired(g.horizon),
      status: g.status,
      projects: (snap.projects ?? []).filter((p) => (p.goals ?? []).includes(g.slug))
                                     .map((p) => p.slug),
      attention: pickAttention(g, mismatch, messages),
    };
  });
}
```

⚠️ **阈值 15/30 在这里出现是一次重复。** 正确做法是私域 checkup 把 `level` 直接算好放进快照。
**若 B2 已落地 → 用快照里的 `level`,不要在前端重算。**
本 brief 给的前端算法只是 B2 未落地时的临时路径,落地后**必须删掉**。
(实现时若发现 B2 已提供 `level`,直接用它并在此处留一行注释说明。)

### 3.2 `computeShares()`

```ts
// 数据源:snap.cost?.by_project(B5 产)。拿不到 → 返回空 Map,所有目标 actual_share = null
```

多对多**均分**(design/goal-attention-layer §5.2):项目权重在它挂的 active 目标间均分。

### 3.3 `attention` 从哪来

两个来源合并,取 severity 最高的一条:

1. **messages 反推**(与 `ProjectCard.attention` 同款):`evidence_ref.href` 含 `/goal/<slug>/`
2. **本地推导**:`horizon_expired` → `{severity: "high", note: "horizon 已过期 —— 续期/改配额/归档"}`;
   `level === "high"` → `{severity: "high", note: "注意力错配 <n>pt"}`

> 第 2 条是刻意加的:即使 messages 通路还没接上,过期目标也能浮出来。

---

## 4. 公网 · 导航

### 4.1 `web/src/nav.ts`

```ts
export type DomainKey = "goals" | "projects" | "team" | "infra";
export const NAV_KEYS = ["home", "goals", "projects", "team", "infra", "onboarding"] as const;

export const DOMAINS: { key: DomainKey; label: string; Icon: LucideIcon }[] = [
  { key: "goals",    label: "目标",     Icon: Target },      // ← 新增,排在项目之前
  { key: "projects", label: "项目",     Icon: FolderKanban },
  { key: "team",     label: "团队",     Icon: Users },
  { key: "infra",    label: "基础设施", Icon: Server },
];
```

⚠️ **图标必须先确认存在**。参照 `web/` 里既有的做法:

```bash
cd oc-cockpit/web
grep -c "declare const Target\b" node_modules/lucide-react/dist/lucide-react.d.ts
# 期望 ≥1。若为 0,换 Crosshair / Flag / Compass 并同样确认
```

`nav.ts` 的注释里写着"三个真相域,顺序固定,不随数据变" —— **改成四个,并更新那句注释**。

### 4.2 `web/src/attention.ts`

```ts
export function deriveDomainAttention(snapshot): Record<DomainKey, DomainAttention | null> {
  const goalAttentions = (snapshot.goals ?? []).map(g => g.attention).filter(Boolean);
  return {
    goals: goalAttentions.length
      ? { count: goalAttentions.length, severity: maxSeverity(goalAttentions.map(a => a.severity)) }
      : null,
    projects: /* 既有 */,
    team: /* 既有 */,
    infra: /* 既有 */,
  };
}
```

**注释里那句纪律要照抄进 goals 这一支**:

```
· 目标:`attention != null` 的卡(budget / actual_share 是库存,绝不进这里)
```

### 4.3 URL 校验

`NAV_KEYS` 是 `?v=` 的运行时校验源(地址栏是外部输入,不能信)。加 `goals` 后自动生效,
但要确认没有第二处硬编码的频道列表(`grep -rn '"projects".*"team".*"infra"' web/src`)。

---

## 5. 公网 · 目标频道视图

### 5.1 布局

```
目标频道
┌──────────────────────────────────────────────────────────┐
│  配额分布(一条横向堆叠条)                                │
│  ████████████████ 创业 50   ██████████ 成长 30   ████ 学习 20 │
│  ░░░░░░ 实际 18            ░░░░░░░░░░░░░░ 实际 37   ░░░░░░░░ 实际 45 │
├──────────────────────────────────────────────────────────┤
│  ⚠ 创业      budget 50 · 实际 18 · 错配 32pt(欠投)        │
│    horizon 2026-Q4 · 3 个项目 · [下钻]                    │
│  ─────────────────────────────────────────────────────    │
│    成长      budget 30 · 实际 37 · 错配 7pt                │
│    ...                                                    │
└──────────────────────────────────────────────────────────┘
```

### 5.2 显示规则

| 情况 | 显示 |
|---|---|
| `actual_share === null` | `实际 —` · 堆叠条的实际那一层不渲染 |
| `mismatch === null` | `错配 —` |
| `level === "high"` | 卡左侧红色色条 + `⚠` |
| `horizon_expired` | 日期标红 + 一句 `续期 / 改配额 / 归档` |
| `status === "paused"` | 整卡 muted,排在 active 之后 |
| `status === "archived"` | **默认折叠**,"还有 N 个已归档 →" |

### 5.3 下钻

点一个目标 → 显示 `projects[]` 里的项目卡(**复用现有 ProjectCard 组件**,不新写)。

### 5.4 不许有的东西

- ❌ `budget` 的编辑控件(输入框 / 滑块 / +- 按钮)—— 法则 1
- ❌ `status` 的切换控件
- ❌ 任何"新建目标"按钮 —— 新建走意图队列,不在本频道
- ❌ 把 `budget` / `actual_share` 放进导航徽标 —— 法则 2

> 若创始人要在面板上改 budget,那是**一次设计变更**(要回 ADR 0073 裁决 D),不许就地加。

---

## 6. 意图通道 · `panel/src/intents.ts` 加 `goal`

```ts
const TARGETS = new Set(["memory", "team", "project", "goal"]);   // ← 加 goal
```

`goal` 的字段映射(与 B1 的 `dumper/intents.py` 严格一致):

| 字段 | 语义 |
|---|---|
| `slug` | goal slug,走既有 `SLUG_RE` |
| `content` | = `why`(与 project 的 `content` = `description` 对称) |
| `title` / `horizon` / `success` | 可选 |
| `budget` / `status` | ⛔ **早失败拒绝**:出现即返回 400 `field_not_writable` |

> ⚠️ **`budget`/`status` 要显式拒绝,不是静默忽略。** 静默忽略会让用户以为改成功了。
> 这与 `dumper/intents.py` 的构造式白名单(不 pick = 不存在)**不同**,是刻意的:
> 公网这一层要给人看得见的反馈。

---

## 7. 影响面清单

| 位置 | 影响 |
|---|---|
| `web/src/fixture.ts` | 加 goals 样例(至少一个 `actual_share: null` 的) |
| `web/src/fixture.team.ts` | 确认不受影响 |
| `web/src/onboarding.ts` | 注释里提到 attention 语义,确认无需改 |
| `panel/src/ask.ts::contextFor()` | 把 goals 喂给 bot(`null` 渲染成"未知") |
| `panel/src/smoke.ts` | 加 goals 断言 |
| `oc-cockpit/FIELD-MAP.md` | 补 goal 字段的真相源映射 |
| `oc-cockpit/DESIGN.md` | 四频道 → 五频道 |
| `oc-cockpit/PLAN.md` | §7 未决 5 标记为由 B5 解决 |

---

## 8. 实施顺序

| 步 | 做什么 | 仓 | 验收 |
|---|---|---|---|
| 1 | dumper 出境(adapter + whitelist + snapshot 源) | one-creator | §9 A |
| 2 | `contract/snapshot.ts` + `contract/cockpit.ts` | oc-cockpit | §9 B |
| 3 | `buildGoals()` + `computeShares()` | oc-cockpit | §9 C |
| 4 | `nav.ts` + `attention.ts` | oc-cockpit | §9 D |
| 5 | 目标频道视图 | oc-cockpit | §9 E |
| 6 | `intents.ts` 加 goal | oc-cockpit | §9 F |
| 7 | `FocusFrame` 派生(开关默认关) | oc-cockpit | §9 G |

---

## 9. 验收

### A · 出境与白名单

```bash
cd one-creator
python3 -c "
import sys; sys.path.insert(0,'dumper'); import _bootstrap
from snapshot import build
s = build()
gs = s.get('goals')
assert gs, 'goals 未出境'
for g in gs:
    assert set(g) == {'slug','title','budget','horizon','status'}, f'出境字段不对: {set(g)}'
    assert 'why' not in g, '★ why 不该出境'
    assert 'success' not in g, '★ success 不该出境'
print('OK:', [g['slug'] for g in gs])
"
```

**降级反例**:

```bash
mv goal/core/goals.yaml /tmp/ && python3 project/materialize/compile/views/gen-projects-view.py 2>/dev/null
python3 -c "
import sys; sys.path.insert(0,'dumper'); import _bootstrap
from snapshot import build; s=build()
assert 'goals' not in s or s['goals'] is None, 'B1 未落地时 goals 键不该出现(不是 [])'
assert s['sources']['goals']['ok'] is False
print('降级 OK')"
mv /tmp/goals.yaml goal/core/
```

### B · 契约

```bash
cd oc-cockpit && npx tsc -b --force --pretty false 2>&1 | head -40
# 期望 0 错
```

```bash
grep -n "why\|success" contract/snapshot.ts | grep -i goal
# 期望:0 行 —— 契约里不许出现不出境的字段
```

### C · 投影

```bash
node -e "
const {buildGoals} = require('./dist/panel/src/project.js');
// 场景 1:有 cost.by_project
// 场景 2:无 cost.by_project → actual_share/mismatch/level 全 null
"
```

| 场景 | `actual_share` | `mismatch` | `level` |
|---|---|---|---|
| `cost.by_project` 存在 | 数字 | 数字 | ok/warn/high |
| `cost.by_project` 缺省(B5 未落地) | **`null`** | **`null`** | **`null`** |
| 配得刚好 | 数字 | **`0`** | `ok` |

**关键**:第 2 行与第 3 行必须能区分 —— `null` ≠ `0`。

### D · 导航与徽标

```bash
cd oc-cockpit/web
grep -c "declare const Target\b" node_modules/lucide-react/dist/lucide-react.d.ts
# 期望 ≥1
npx tsc -b --force --pretty false && npx oxlint src
```

```bash
grep -rn '"projects"' src/ | grep -v nav.ts
# 人工确认:没有第二处硬编码的频道列表
```

浏览器:`?v=goals` 能进;`?v=bogus` 回落 home。

**徽标纪律**:

```bash
grep -n "budget\|actual_share" src/attention.ts
# 期望:0 行 —— 库存绝不进徽标
```

### E · 视图

浏览器逐条核对:

| # | 检查 | 期望 |
|---|---|---|
| 1 | `actual_share: null` 的目标 | 显示 `实际 —`,不是 `实际 0` |
| 2 | `mismatch: 0` 的目标 | 显示 `错配 0`,不是 `—` |
| 3 | `horizon_expired` 的目标 | 日期标红 + "续期 / 改配额 / 归档" |
| 4 | `status: archived` | 默认折叠 |
| 5 | **页面上有无 budget 输入框 / 滑块 / +- 按钮** | **必须一个都没有** |
| 6 | 下钻 | 复用 ProjectCard,不是新组件 |

### F · 意图

```bash
curl -s -X POST "$OC_PANEL/api/intent" -H "content-type: application/json" \
  -H "authorization: Bearer $OC_TOKEN" \
  -d '{"target":"goal","op":"upsert","slug":"venture","content":"新的理由至少十个字"}' | python3 -m json.tool
# 期望:200,返回 intent id
```

**反例**(★ 必须实测):

```bash
curl -s -X POST "$OC_PANEL/api/intent" ... \
  -d '{"target":"goal","op":"upsert","slug":"venture","budget":5}' 
# 期望:400 field_not_writable —— **不是** 200 然后静默忽略
```

```bash
curl -s -X POST "$OC_PANEL/api/intent" ... -d '{"target":"goal","slug":"../../etc/passwd",...}'
# 期望:400 bad slug
```

**两份闭集同步验证**:

```bash
# 公网收下之后,私域必须也能落盘 —— 若私域 TARGETS 没加 goal,这里会静默失败
python3 -c "
import sys; sys.path.insert(0,'one-creator/dumper')
import intents as I
assert 'goal' in I.TARGETS, '★ 私域 TARGETS 缺 goal —— 会造成静默失败'
print('两份闭集同步 OK')"
```

### G · FocusFrame 派生

```bash
OC_FOCUS_DERIVED=0 curl -s "$OC_PANEL/api/cockpit" ... | python3 -c "import json,sys;print(json.load(sys.stdin)['focus'])"
OC_FOCUS_DERIVED=1 curl -s "$OC_PANEL/api/cockpit" ... | python3 -c "import json,sys;print(json.load(sys.stdin)['focus'])"
# 期望:开关关时 = 现状人工值;开关开时 mainline == budget 最高的 active 目标 title
```

**并排一周后**才翻默认值 —— 不许在本 brief 里直接翻。

---

## 10. 明确不做

- ❌ 不在前端提供 `budget` / `status` 的任何编辑入口
- ❌ 不让 `why` / `success` 出境
- ❌ 不把 `budget` / `actual_share` 放进导航徽标
- ❌ 不在本 brief 里翻 `OC_FOCUS_DERIVED` 默认值(并排一周后另行处理)
- ❌ 不为目标下钻新写卡片组件(复用 ProjectCard)
- ❌ 不在前端重算 `level`(B2 落地后用快照里的)
- ❌ 不加"新建目标"按钮
